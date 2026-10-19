"""Integration checks against an isolated localhost oTree server, never production."""
import base64, csv, hashlib, io, json, re, sys, wave, os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import requests
from bs4 import BeautifulSoup
from voice_i18n.localization import catalog
from survey_languages import LANGUAGES
from voice_i18n.word_count import word_count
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
    condition = 'voice' if '/voice_i18n/' in response.url else 'survey'
    (OUT/f'{lang}-{condition}-{page}.html').write_text(response.text)
    doc=soup(response)
    assert doc.html.get('lang')==lang,(lang,page,'lang')
    assert doc.html.get('dir')==('rtl' if lang=='ar' else 'ltr'),(lang,page,'dir')
    assert '{{' not in doc.select_one('.otree-content').get_text(),(lang,page,'unrendered')


def post(client,response,values,expected):
    result=checked(client.post(response.url,data=values,timeout=30))
    assert f'/{expected}/' in result.url,(expected,result.url,soup(result).get_text(' ',strip=True)[-1000:])
    return result


def entry(lang,kind="voice"):
    client=requests.Session()
    response=checked(client.get(BASE+f'/room/survey_{kind}_{lang.replace(chr(45),chr(95))}?welcome_page_ok=1',timeout=20))
    assert '/BotCheck/' in response.url
    return client,response


def full(lang,kind="voice"):
    tag=lang+"-"+kind
    t=catalog(lang)
    client,r=entry(lang,kind);pcode=r.url.split('/')[4]
    snapshot(r,lang,'BotCheck')
    assert [i['value'] for i in soup(r).select('input[type=radio]')]==['Blue line','Red line','None (they are the same size)']
    # Missing choice is rejected with a localized summary.
    invalid=post(client,r,{},'BotCheck');assert t['ui_form_errors'] in invalid.text
    r=post(client,r,{'botcheck_answer':'Blue line'},'Consent');snapshot(r,lang,'Consent')
    assert t['c033'] in visible(r)
    assert t['c029'] in visible(r)
    assert '3.48' not in visible(r) and '3,48' not in visible(r)
    if kind == 'likert':
        r=post(client,r,{'consent':'Yes'},'DilemmaLikert');snapshot(r,lang,'DilemmaLikert')
        scenarios=soup(r).select('.likert-item');assert len(scenarios)==11
        assert t['l002'] in visible(r)
        for i,item in enumerate(scenarios):
            assert [e['value'] for e in item.select('input[type=radio]')]==list(map(str,range(1,8)))
            assert all(e.has_attr('required') for e in item.select('input[type=radio]'))
        for i in range(3,46):assert t[f'l{i:03}'] in visible(r),(lang,i)
        r=post(client,r,{f'likert_c_{i}':(i%7)+1 for i in range(1,12)},'ExperienceSurvey')
    else:
        r=post(client,r,{'consent':'Yes'},'DilemmaInstructions');snapshot(r,lang,'DilemmaInstructions')
        prefix='v' if kind=='voice' else 'w'
        for i in range(4,8):assert t[f'{prefix}{i:03}'] in visible(r)
        assert t[prefix+'008'] in visible(r)
        if kind=='voice':
            r=post(client,r,{},'DilemmaVocal');snapshot(r,lang,'DilemmaVocal')
            assert t['v017'] in visible(r)
            for duration in ['0','39','301','nan']:
                bad=post(client,r,{'voice_answer':B64,'voice_duration_seconds':duration,'voice_mime':'audio/wav'},'DilemmaVocal')
                assert soup(bad).select_one('.otree-form-errors')
            r=post(client,r,{'voice_answer':B64,'voice_duration_seconds':'41','voice_mime':'audio/wav'},'ExperienceSurvey')
        else:
            r=post(client,r,{},'DilemmaWritten');snapshot(r,lang,'DilemmaWritten')
            assert t['w013'] in visible(r)
            for answer in ['', 'word '*99, 'word '*3001]:
                bad=post(client,r,{'dilemma_text':answer},'DilemmaWritten')
                assert soup(bad).select_one('.otree-form-errors')
            answer=('困った時には友人のことを考えて、公平な判断をすることが大切だと思いました。'*12 if lang=='ja' else 'Local test answer only. '*40)
            r=post(client,r,{'dilemma_text':answer},'ExperienceSurvey')
    snapshot(r,lang,'ExperienceSurvey')
    items=soup(r).select('.likert-item')
    assert len(items)==5
    for i,key in enumerate({'voice':['v027','c051','v028','v029'],'written':['w022','c051','w023','w024'],'likert':['l047','c051','l048','l049']}[kind]):
        assert t[key] in items[i].get_text()
        assert [e['value'] for e in items[i].select('input[type=radio]')]==list(map(str,range(1,8)))
        assert [e.get_text(strip=True) for e in items[i].select('.pvq-mini')]==[t[f'c{j:03}'] for j in range(59 if i==3 else 52,66 if i==3 else 59)]
    r=post(client,r,dict(exp_1=1,exp_2=4,exp_3=7,exp_4=3,exp_open=t['c066']),'HumanValues' if kind=='likert' else 'Reflection')
    if kind != 'likert':
        snapshot(r,lang,'Reflection')
        prompt=t['w019' if kind=='written' else 'v024']
        assert prompt in visible(r)
        for answer in ['', 'word '*2001]:
            bad=post(client,r,{'reflection_text':answer},'Reflection');assert soup(bad).select_one('.otree-form-errors')
        r=post(client,r,{'reflection_text':prompt},'HumanValues')
    snapshot(r,lang,'HumanValues')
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
    texts=list(json.loads((ROOT/'voice_i18n/locales/ja.json').read_text()).values())+['日本語の文章です。ひとつずつ確認します。','hello world','日本語🌍English🍀試験','私 は 学生 です','   ','123']
    (OUT/'wordcount-fixtures.json').write_text(json.dumps([{'text':s,'count':word_count(s,'ja')} for s in texts],ensure_ascii=False))
    results={}
    # ATLAS_TEST_LANGS limits the walk to specific languages; unset walks all.
    only=[c for c in os.environ.get('ATLAS_TEST_LANGS','').replace(',',' ').split() if c]
    unknown=[c for c in only if c not in LANGUAGES]
    assert not unknown,('Not in LANGUAGES',unknown)
    for lang in (only or list(LANGUAGES)):
        for kind in ['voice','written','likert']:
            slug=lang.replace('-','_')
            created=checked(requests.post(BASE+'/api/sessions',headers=HEADERS,json={'session_config_name':kind+'_'+slug,'num_participants':12,'room_name':'survey_'+kind+'_'+slug},timeout=30)).json()
            welcome=checked(requests.get(BASE+f'/room/survey_{kind}_{slug}'));assert catalog(lang)['ui_start'] in welcome.text
            pcode=full(lang,kind)
            for failure in ['bot','consent']:
                client,r=entry(lang,kind)
                if failure=='bot':r=post(client,r,{'botcheck_answer':'Red line'},'ScreenedOut')
                else:
                    r=post(client,r,{'botcheck_answer':'Blue line'},'Consent')
                    r=post(client,r,{'consent':'No'},'ScreenedOut')
                snapshot(r,lang,'ScreenedOut-'+failure)
                assert catalog(lang)['ui_screen_'+failure] in visible(r)
                assert 'completion-box' not in r.text
            results[lang+'-'+kind]={'language':lang,'kind':kind,'session':created['code'],'participant':pcode}
            print(lang,kind,'PASS: complete flow, condition wording, scale coding, bounds, screening, demographics',flush=True)
    exported=checked(requests.get(BASE+'/api/export_app_custom?app=voice_i18n',headers=HEADERS,timeout=30))
    (OUT/'audio-export.csv').write_bytes(exported.content)
    rows=list(csv.DictReader(io.StringIO(exported.content.decode('utf-8-sig'))))
    for result in results.values():
        if result['kind']!='voice':continue
        row=next(r for r in rows if r['participant_code']==result['participant'])
        assert row['survey_language']==result['language'] and row['condition']=='vocal'
        assert base64.b64decode(row['base64_data'])==AUDIO
    wide=checked(requests.get(BASE+'/api/export_wide',headers=HEADERS,timeout=30))
    (OUT/'all-conditions-wide.csv').write_bytes(wide.content)
    rows=list(csv.DictReader(io.StringIO(wide.content.decode('utf-8-sig'))))
    for result in results.values():
        row=next(r for r in rows if r['participant.code']==result['participant'])
        kind=result['kind'];prefix=('voice_i18n' if kind=='voice' else 'survey_i18n')+'.1.player.'
        assert row[prefix+'survey_language']==result['language']
        assert row[prefix+'condition']==('vocal' if kind=='voice' else kind)
        assert len(json.loads(row[prefix+'human_values_json']))==21
        assert len(json.loads(row[prefix+'experience_json']))==4
        if kind=='voice':assert row[prefix+'voice_answer']==''
        elif kind=='written':assert row[prefix+'dilemma_text'] and row[prefix+'reflection_text']
        else:assert len(json.loads(row[prefix+'likert_condition_json']))==11 and not row[prefix+'reflection_text']
    original=checked(requests.post(BASE+'/api/sessions',headers=HEADERS,json={'session_config_name':'moral_survey','num_participants':2},timeout=30)).json()
    client=requests.Session();r=checked(client.get(original['session_wide_url']));assert '/interview/BotCheck/' in r.url
    assert 'Before we begin' in visible(r)
    (OUT/'flows-all.json').write_text(json.dumps(results,indent=2))
    print('PASS: all '+str(len(results))+' flows; exported answers, language/condition codes, audio bytes; original English app unchanged')

if __name__=='__main__':main()
