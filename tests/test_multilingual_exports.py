import base64
import csv
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import pandas as pd
ROOT = Path(__file__).resolve().parents[1]
def module(name):
    spec=importlib.util.spec_from_file_location(name, ROOT/'scripts'/(name+'.py'))
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result);return result
D=module('download_audio');T=module('transcribe')
class MultilingualExportTests(unittest.TestCase):
    def test_english_and_translated_audio_in_mixed_wide_export(self):
        audio=b'original audio bytes';b64=base64.b64encode(audio).decode()
        rows=[]
        for prefix,language in [('interview.1.player.','en'),('voice_i18n.1.player.','es'),('voice_i18n.1.player.','ar'),('voice_i18n.1.player.','ru'),('voice_i18n.1.player.','kk')]:
            row={key:'' for key in ['participant.code','interview.1.player.condition','interview.1.player.audio_json','interview.1.player.voice_answer','interview.1.player.voice_duration_seconds','voice_i18n.1.player.condition','voice_i18n.1.player.audio_json','voice_i18n.1.player.voice_answer','voice_i18n.1.player.voice_duration_seconds','voice_i18n.1.player.survey_language']}
            row.update({'participant.code':'test_'+language,prefix+'condition':'vocal',prefix+'audio_json':json.dumps([{'base64_data':b64,'mime_type':'audio/webm'}]),prefix+'voice_duration_seconds':'47'})
            if language!='en':row[prefix+'survey_language']=language
            self.assertEqual(D.clips_from_row(row),[(b64,'audio/webm')])
            self.assertEqual(T._extract_audio(row,T.ALL_APPS_FMT),(audio,'audio/webm'))
            self.assertEqual(T._row_duration(row,T.ALL_APPS_FMT),47)
            rows.append(row)
        self.assertEqual(T._detect_format(pd.DataFrame(rows)),T.ALL_APPS_FMT)
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp);source=tmp/'wide.csv';clean=tmp/'clean.csv';aud=tmp/'audio'
            with source.open('w',newline='',encoding='utf-8-sig') as f:
                writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
            result=subprocess.run([sys.executable,str(ROOT/'scripts/download_audio.py'),str(source),'-o',str(aud),'--data-csv',str(clean)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertEqual(len(list(aud.glob('*.webm'))),5)
            for p in aud.glob('*.webm'):self.assertEqual(p.read_bytes(),audio)
            with clean.open(encoding='utf-8-sig') as f:
                reader=csv.DictReader(f);clean_rows=list(reader)
                self.assertEqual(len(clean_rows),5)
                self.assertFalse(any(k.endswith(('.audio_json','.voice_answer')) for k in reader.fieldnames))
                self.assertEqual(clean_rows[-1]['voice_i18n.1.player.survey_language'],'kk')
            result=subprocess.run([sys.executable,str(ROOT/'scripts/transcribe.py'),str(source),'-o',str(tmp/'transcribed.csv'),'--dry-run'],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertIn('from 5 clips',result.stdout)
            self.assertFalse((tmp/'transcribed.csv').exists())
    def test_custom_duration_and_language_columns(self):
        audio=b'synthetic';b64=base64.b64encode(audio).decode()
        row=dict(participant_code='test',condition='vocal',base64_data=b64,mime_type='audio/mp4',survey_language='ar',voice_duration_seconds='60')
        self.assertEqual(T._detect_format(pd.DataFrame([row])),T.CUSTOM_FMT)
        self.assertEqual(D.clips_from_row(row),[(b64,'audio/mp4')])
        self.assertEqual(T._row_duration(row,T.CUSTOM_FMT),60)
        self.assertEqual(T._extract_audio(row,T.CUSTOM_FMT),(audio,'audio/mp4'))
if __name__=='__main__':unittest.main()
