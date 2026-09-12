"""Integration checks against an isolated localhost oTree server, never production."""
import base64, csv, hashlib, io, json, re, sys, wave, os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import requests
from bs4 import BeautifulSoup
from voice_i18n.localization import catalog
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'.qa';OUT.mkdir(exist_ok=True)
BASE=os.environ.get('ATLAS_TEST_URL','http://127.0.0.1:8123')
assert BASE.startswith('http://127.0.0.1:'), 'Use only an isolated local server'
HEADERS={'otree-rest-key':'local-translation-test'}
csv.field_size_limit(200_000_000)

# Harmless generated WAV used only in this local test database.
stream=io.BytesIO()
with wave.open(stream,'wb') as audio:
    audio.setnchannels(1);audio.setsampwidth(2);audio.setframerate(8000)
    audio.writeframes(b'\0\0'*8000*41)
AUDIO=stream.getvalue();B64=base64.b64encode(AUDIO).decode()


def checked(response):
    assert response.status_code==200,(response.status_code,response.url,response.text[:100])
    return response


def soup(response):return BeautifulSoup(response.text,'html.parser')
def visible(response):return ' '.join(soup(response).select_one('.otree-content').stripped_strings)


def snapshot(response,lang,page):
    checked(response)
    (OUT/f'{lang}-{page}.html').write_text(response.text)
    doc=soup(response)
    assert doc.html.get('lang')==lang,(lang,page,'lang')
    assert doc.html.get('dir')==('rtl' if lang=='ar' else 'ltr'),(lang,page,'dir')
    assert '{{' not in doc.select_one('.otree-content').get_text(),(lang,page,'unrendered')


def post(client,response,values,expected):
    result=checked(client.post(response.url,data=values,timeout=30))
    assert f'/{expected}/' in result.url,(expected,result.url,soup(result).get_text(' ',strip=True)[-1000:])
    return result


def entry(lang):
    client=requests.Session()
    response=checked(client.get(BASE+f'/room/survey_voice_{lang}?welcome_page_ok=1',timeout=20))
    assert '/BotCheck/' in response.url
    return client,response


def full(lang):
    t=catalog(lang)
    client,r=entry(lang);pcode=r.url.split('/')[4]
    snapshot(r,lang,'BotCheck')
    assert [i['value'] for i in soup(r).select('input[type=radio]')]==['Blue line','Red line','None (they are the same size)']
    # Missing choice is rejected with a localized summary.
    invalid=post(client,r,{},'BotCheck');assert t['ui_form_errors'] in invalid.text
    r=post(client,r,{'botcheck_answer':'Blue line'},'Consent');snapshot(r,lang,'Consent')
    assert t['c033'] in visible(r)
    assert t['c029'] in visible(r)
    assert '3.48' not in visible(r) and '3,48' not in visible(r)
    r=post(client,r,{'consent':'Yes'},'DilemmaInstructions');snapshot(r,lang,'DilemmaInstructions')
    for i in range(4,8):assert t[f'v{i:03}'] in visible(r)
    r=post(client,r,{},'DilemmaVocal');snapshot(r,lang,'DilemmaVocal')
    assert t['v017'] in visible(r)
    for duration in ['0','39','301','nan']:
        bad=post(client,r,{'voice_answer':B64,'voice_duration_seconds':duration,'voice_mime':'audio/wav'},'DilemmaVocal')
        assert soup(bad).select_one('.otree-form-errors')
    r=post(client,r,{'voice_answer':B64,'voice_duration_seconds':'41','voice_mime':'audio/wav'},'ExperienceSurvey');snapshot(r,lang,'ExperienceSurvey')
    items=soup(r).select('.likert-item')
    assert len(items)==5
    for i,key in enumerate(['v027','c051','v028','v029']):
        assert t[key] in items[i].get_text()
        assert [e['value'] for e in items[i].select('input[type=radio]')]==list(map(str,range(1,8)))
        assert [e.get_text(strip=True) for e in items[i].select('.pvq-mini')]==[t[f'c{j:03}'] for j in range(59 if i==3 else 52,66 if i==3 else 59)]
    r=post(client,r,dict(exp_1=1,exp_2=4,exp_3=7,exp_4=3,exp_open=t['c066']),'Reflection');snapshot(r,lang,'Reflection')
    assert t['v024'] in visible(r)
    for answer in ['', 'word '*2001]:
        bad=post(client,r,{'reflection_text':answer},'Reflection');assert soup(bad).select_one('.otree-form-errors')
    r=post(client,r,{'reflection_text':t['v024']},'HumanValues');snapshot(r,lang,'HumanValues')
    hv=soup(r).select('.likert-item');assert len(hv)==21
    for i,item in enumerate(hv):
        assert t[f'c{75+i:03}'] in item.get_text()
        assert [e['value'] for e in item.select('input[type=radio]')]==list(map(str,range(1,7)))
        assert [e.get_text(strip=True) for e in item.select('.pvq-mini')]==[t[f'c{j:03}'] for j in range(69,75)]
    r=post(client,r,{f'hv_{i}':(i%6)+1 for i in range(1,22)},'Demographics');snapshot(r,lang,'Demographics')
    countries=soup(r).select('select[name=country] option')
    assert len(countries)==154,(lang,len(countries))
    for index,option in enumerate(countries[1:]):
        assert option.get_text(strip=True)==t[f'c{120+index:03}']
        assert option['value']==catalog('en')[f'c{120+index:03}']
    assert all(img.get('alt')=='' for img in soup(r).select('.botcheck-img'))
    values=dict(gender='Man',gender_other='',age='34',race='["Asian"]',race_other_text='',ethnic_cultural_background=t['c117'],country='Kazakhstan',pop_size='100,000 to 249,999',which_rel='Eastern Orthodox',which_rel_other='',religiosity_1='1',religiosity_2='7',degree="Bachelor's degree",degree_other='',politics='5',income='7',social_class='2',botcatch_cafewall='Straight / horizontal',recs=t['c339'])
    bad=post(client,r,{**values,'age':'17'},'Demographics');assert t['ui_form_errors'] in bad.text
    r=post(client,r,values,'ThankYou');snapshot(r,lang,'ThankYou')
    assert 'completion-box' not in r.text
    assert t['c345'] in visible(r)
    return pcode


def main():
    results={}
    for lang in ['es','ar','ru','kk']:
        created=checked(requests.post(BASE+'/api/sessions',headers=HEADERS,json={'session_config_name':'voice_'+lang,'num_participants':12,'room_name':'survey_voice_'+lang},timeout=30)).json()
        welcome=checked(requests.get(BASE+f'/room/survey_voice_{lang}'));assert catalog(lang)['ui_start'] in welcome.text
        pcode=full(lang)
        for failure in ['bot','consent']:
            client,r=entry(lang)
            if failure=='bot':r=post(client,r,{'botcheck_answer':'Red line'},'ScreenedOut')
            else:
                r=post(client,r,{'botcheck_answer':'Blue line'},'Consent')
                r=post(client,r,{'consent':'No'},'ScreenedOut')
            snapshot(r,lang,'ScreenedOut-'+failure)
            assert catalog(lang)['ui_screen_'+failure] in visible(r)
            assert 'completion-box' not in r.text
        results[lang]={'session':created['code'],'participant':pcode}
        print(lang,'PASS: full flow, required fields, duration bounds, reflection limit, screening, 21 values, demographics',flush=True)
    exported=checked(requests.get(BASE+'/api/export_app_custom?app=voice_i18n',headers=HEADERS,timeout=30))
    (OUT/'audio-export.csv').write_bytes(exported.content)
    rows=list(csv.DictReader(io.StringIO(exported.content.decode('utf-8-sig'))))
    for lang,result in results.items():
        row=next(r for r in rows if r['participant_code']==result['participant'])
        assert row['survey_language']==lang and row['condition']=='vocal'
        assert base64.b64decode(row['base64_data'])==AUDIO
    # English remains a separate config/app, with the original completion URL.
    original=checked(requests.post(BASE+'/api/sessions',headers=HEADERS,json={'session_config_name':'moral_survey','num_participants':2},timeout=30)).json()
    client=requests.Session();r=checked(client.get(original['session_wide_url']));assert '/interview/BotCheck/' in r.url
    assert 'Before we begin' in visible(r)
    (OUT/'flows.json').write_text(json.dumps(results,indent=2))
    print('PASS: multilingual audio export round-trip; original English app and entry page')

if __name__=='__main__':main()
