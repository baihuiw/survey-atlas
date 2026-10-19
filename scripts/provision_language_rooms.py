"""Provision missing fixed-condition rooms; never replace an existing session.

Uses Heroku's configured oTree REST key without writing it to disk. Output is an
idempotency journal with public links and session IDs, not credentials. This is
an explicit deployment operation, not part of the web application's startup.
"""
import argparse
import json
import subprocess
from pathlib import Path
import sys
import time
import requests
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from survey_languages import LANGUAGES


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', required=True)
    parser.add_argument('--base-url', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--slots', type=int, default=2000)
    # Provision a subset without touching the rooms already serving
    # participants. Omit to walk every registered language.
    parser.add_argument('--only', nargs='*', metavar='LANG',
                        help='language codes to provision (default: all)')
    args = parser.parse_args()
    selected = list(LANGUAGES) if not args.only else args.only
    unknown = [lang for lang in selected if lang not in LANGUAGES]
    if unknown: raise SystemExit('Not in survey_languages.LANGUAGES: ' + ', '.join(unknown))
    base = args.base_url.rstrip('/')
    assert base.startswith('https://')
    key = subprocess.run(['heroku', 'config:get', 'OTREE_REST_KEY', '-a', args.app], check=True, capture_output=True, text=True).stdout.strip()
    client = requests.Session(); client.headers['otree-rest-key'] = key
    args.output.parent.mkdir(parents=True, exist_ok=True)
    journal = json.loads(args.output.read_text()) if args.output.exists() else {'rooms': {}}

    def call(method, path, **kwargs):
        response = client.request(method, base + path, timeout=180, **kwargs)
        response.raise_for_status()
        return response.json()

    def rooms():
        return {r['name']: r for r in call('GET', '/api/rooms')}

    def save():
        temp = args.output.with_suffix('.tmp')
        temp.write_text(json.dumps(journal, ensure_ascii=False, indent=2) + '\n')
        temp.replace(args.output)

    expected = {'survey_' + kind + '_' + lang.replace('-', '_') for lang in LANGUAGES for kind in ['voice', 'written', 'likert']}
    for attempt in range(18):
        current = rooms()
        if expected <= current.keys(): break
        print('Waiting for the new release to serve all language rooms…', flush=True)
        time.sleep(20)
    else: raise RuntimeError('New room configuration is not serving yet')
    if 'preserved_rooms' not in journal:
        journal['preserved_rooms'] = {name: r['session_code'] for name, r in current.items() if r['session_code']}
        save()
    for lang in selected:
        language_label = LANGUAGES[lang]
        for kind in ['voice', 'written', 'likert']:
            config = kind + '_' + lang.replace('-', '_')
            name = 'survey_' + config
            row = journal['rooms'].setdefault(name, {'language': lang, 'kind': kind, 'url': base + '/room/' + name})
            current = rooms()[name]
            code = current['session_code']
            if not code:
                # Never blindly retry a failed/ambiguous POST. On the next run,
                # GET /api/rooms discovers any session that committed successfully.
                created = call('POST', '/api/sessions', json={
                    'session_config_name': config, 'num_participants': args.slots,
                    'room_name': name, 'label': language_label + ' — ' + kind + ' (' + str(args.slots) + ' participants)',
                })
                code = created['code']
            detail = call('POST', '/api/get_session/' + code, json={'participant_labels': []})
            assert detail['config']['name'] == config
            assert detail['config']['survey_language'] == lang
            assert detail['num_participants'] == args.slots, (name, 'Existing capacity differs; no replacement performed')
            assert detail['config']['app_sequence'] == ['voice_i18n' if kind == 'voice' else 'survey_i18n']
            if kind != 'voice': assert detail['config']['survey_condition'] == kind
            row.update(session_code=code, slots=detail['num_participants'])
            save()
            if not row.get('preview_session'):
                label = 'PREVIEW ONLY — ' + LANGUAGES[lang] + ' — ' + kind
                # Recover a preview if its creation succeeded but the response
                # or local journal write was interrupted.
                all_sessions = call('GET', '/api/sessions')
                matching = [s for s in all_sessions if s.get('label') == label]
                if matching:
                    preview = matching[0]
                else:
                    preview = call('POST', '/api/sessions', json={'session_config_name': config, 'num_participants': 10, 'label': label, 'is_demo': False})
                row.update(preview_session=preview['code'], preview_url=preview['session_wide_url'])
                save()
            # GET the recruitment welcome only: never allocate a real slot for QA.
            welcome = requests.get(row['url'], timeout=30); welcome.raise_for_status()
            assert BeautifulSoup(welcome.text, 'html.parser').html['lang'] == lang
            if not row.get('preview_verified'):
                browser = requests.Session()
                page = browser.get(row['preview_url'], timeout=30); page.raise_for_status()
                assert '/BotCheck/' in page.url
                page = browser.post(page.url, data={'botcheck_answer': 'Blue line'}, timeout=30); page.raise_for_status()
                assert '/Consent/' in page.url
                page = browser.post(page.url, data={'consent': 'Yes'}, timeout=30); page.raise_for_status()
                if kind != 'likert':
                    assert '/DilemmaInstructions/' in page.url
                    page = browser.post(page.url, data={}, timeout=30); page.raise_for_status()
                expected_page = {'voice': 'DilemmaVocal', 'written': 'DilemmaWritten', 'likert': 'DilemmaLikert'}[kind]
                assert '/' + expected_page + '/' in page.url
                soup = BeautifulSoup(page.text, 'html.parser'); assert soup.html['lang'] == lang
                if kind == 'voice': assert soup.find(id='btn-start') and soup.find(id='btn-resume')
                elif kind == 'written': assert soup.find(id='id_dilemma_text')
                else: assert len(soup.select('input[type=radio]')) == 77
                row.update(preview_verified=True, verified_preview_participant_url=page.url)
                save()
            print(name + ': verified ' + str(args.slots) + ' slots and ' + kind + ' preview', flush=True)
            # A one-second gap keeps session provisioning from forming a burst.
            time.sleep(1)
    after = rooms()
    for name, code in journal['preserved_rooms'].items():
        assert after[name]['session_code'] == code, (name, 'Existing room was changed')
    provisioned = {'survey_' + kind + '_' + lang.replace('-', '_')
                   for lang in selected for kind in ['voice', 'written', 'likert']}
    missing = provisioned - journal['rooms'].keys()
    assert not missing, ('Not provisioned', sorted(missing))
    journal['verified'] = True; save()
    print('PASS: ' + str(len(provisioned)) + ' recruitment rooms for ' + ', '.join(selected)
          + '; existing room sessions preserved; previews tested separately', flush=True)


if __name__ == '__main__':
    main()
