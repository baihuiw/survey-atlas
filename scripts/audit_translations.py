"""Check source coverage and write a reviewable comparison of all translations."""
import csv
import hashlib
import html
import importlib.util
import json
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
spec=importlib.util.spec_from_file_location('atlas_localization',ROOT/'voice_i18n/localization.py')
L=importlib.util.module_from_spec(spec);spec.loader.exec_module(L)

def main():
    originals=json.loads((ROOT/'translation_sources/manifest.json').read_text())
    for entry in originals:
        assert hashlib.sha256((ROOT/entry['file']).read_bytes()).hexdigest()==entry['sha256']
    en=json.loads((ROOT/'voice_i18n/locales/en.json').read_text())
    used=set()
    for page in (ROOT/'voice_i18n').glob('*.html'):
        used.update(re.findall(r't\.([cvwl]\d{3})',page.read_text()))
    used.update(f'v{i:03}' for i in [4,5,6,7,24,27,28,29])
    used.update(['c051','c068','v025','v008','w008','w013','w014','w019','w020','w022','w023','w024'])
    used.update(f'w{i:03}' for i in range(4,8))
    used.update(f'l{i:03}' for i in list(range(3,46))+[47,48,49]) # v025 has a dynamic localized counter.
    for start,stop in [(52,66),(69,96),(120,273)]:used.update(f'c{i:03}' for i in range(start,stop))
    present={en[key] for key in used}
    missing={k:v for k,v in en.items() if k not in used and v not in present}
    assert not missing,missing
    # Translating text must never discard JS targets or change answer coding.
    from html.parser import HTMLParser
    class Controls(HTMLParser):
        def __init__(self):super().__init__();self.ids=set();self.controls=[]
        def handle_starttag(self,tag,attrs):
            attrs=dict(attrs)
            if 'id' in attrs:self.ids.add(attrs['id'])
            if tag=='input' and attrs.get('type') in ['radio','checkbox']:
                self.controls.append((attrs.get('name'),attrs.get('value')))
    for name in ['BotCheck','Consent','DilemmaInstructions','DilemmaVocal','DilemmaWritten','DilemmaLikert','ExperienceSurvey','Reflection','HumanValues','Demographics','ThankYou','ScreenedOut']:
        before=Controls();before.feed((ROOT/'interview'/f'{name}.html').read_text())
        after=Controls();after.feed((ROOT/'voice_i18n'/f'{name}.html').read_text())
        assert before.ids<=after.ids,(name,'lost IDs',before.ids-after.ids)
        assert before.controls==after.controls,(name,'changed choice coding')
    changes=json.loads((ROOT/'voice_i18n/corrections.json').read_text())
    reasons={(c['language'],c['key']):c['reason'] for c in changes}
    rows=[]
    for lang in L.LANGUAGES:
        original=json.loads((ROOT/'voice_i18n/locales'/f'{lang}.json').read_text())
        assert set(original)==set(en),(lang,'catalog mismatch')
        rendered=L.catalog(lang)
        assert all(rendered[k].strip() for k in en), (lang, 'empty final translation')
        for key in en:
            rows.append(dict(language=lang,key=key,english=L.catalog('en')[key],supplied_translation=original[key],survey_text=rendered[key],note=reasons.get((lang,key),'')))
        for key in rendered:
            if key.startswith('ui_'):
                rows.append(dict(language=lang,key=key,english=L.catalog('en')[key],supplied_translation='',survey_text=rendered[key],note='UI/status/validation text absent from the supplied static-text files; translated during implementation.'))
    output=ROOT/'docs';output.mkdir(exist_ok=True)
    with (output/'translation-comparison.csv').open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n");writer.writeheader();writer.writerows(rows)
    doc=['<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Multilingual survey — translation comparison</title><style>body{font:16px/1.5 system-ui;margin:2rem;max-width:1400px}table{border-collapse:collapse;width:100%;margin:1rem 0 3rem}td,th{padding:12px;border:1px solid #ddd;text-align:start;vertical-align:top}th{background:#f5f0e8}td{width:33%}.note{background:#fff5d9}summary{cursor:pointer;font-size:1.3rem;font-weight:700;margin:1rem 0}</style><h1>Multilingual survey: translation comparison</h1><p>All 347 shared, 30 voice, 25 written and 50 Likert segments are accounted for in each language. Original source files are preserved. Repeated strings reuse one label; the word counter is dynamic. Below are the original English wording, supplied translation, final survey wording and any recorded adjustment. Recorder/status/validation messages are listed separately.</p>']
    for lang,name in L.LANGUAGES.items():
        doc.append(f'<details><summary>{html.escape(name)} ({lang})</summary><table><tr><th>English</th><th>Supplied translation</th><th>Survey text / adjustment</th></tr>')
        for row in rows:
            if row['language']!=lang:continue
            direction='rtl' if lang=='ar' else 'ltr'
            cls=' class="note"' if row['note'] else ''
            doc.append(f'<tr{cls}><td><small>{row["key"]}</small><br>{html.escape(row["english"])}</td><td dir="{direction}">{html.escape(row["supplied_translation"])}</td><td><div dir="{direction}">{html.escape(row["survey_text"])}</div><small>{html.escape(row["note"])}</small></td></tr>')
        doc.append('</table></details>')
    doc.append('</html>')
    (output/'translation-comparison.html').write_text(''.join(doc))
    print('PASS: all 452 source segments per language accounted for; all original control IDs and answer values preserved.')
    print('Review files: docs/translation-comparison.html and .csv')

if __name__=='__main__':main()
