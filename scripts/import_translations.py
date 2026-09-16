from pathlib import Path
import json,hashlib,shutil,unicodedata,argparse
R=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description='Import and align supplied translations; preserve original bytes and hashes.')
parser.add_argument('source_folder',type=Path)
S=parser.parse_args().source_folder
langs={'es':'spanish','ar':'Arabic','ru':'Russian','kk':'Kazakh','pt-br':'Brazil','cs':'Czech','fr':'French','id':'Indo','ja':'Japanese','tr':'Turkish','uk':'Ukra'}
types={'c':'common_all-conditions','v':'condition_voice-recording','w':'condition_written','l':'condition_moral-dilemma'}
def read(path):
 raw=path.read_bytes()
 try:text=raw.decode('utf-8-sig');encoding='utf-8-sig'
 except UnicodeError:text=raw.decode('cp1252');encoding='cp1252'
 return [s.strip() for s in text.splitlines() if s.strip()],encoding
english={p:read(next((R/'translation_sources/en').glob('*'+typ+'*.txt')))[0] for p,typ in types.items()}
manifest=[]; notes=[]
for lang,folder in [('en',None),*langs.items()]:
 cat={}
 for prefix,typ in types.items():
  if lang=='en': dest=next((R/'translation_sources/en').glob('*'+typ+'*.txt'))
  else:
   candidates=list((S/folder).glob('*'+typ+'*.txt'));assert len(candidates)==1,candidates
   original=candidates[0];dest=R/'translation_sources'/lang/original.name
   dest.parent.mkdir(exist_ok=True);shutil.copyfile(original,dest)
  lines,encoding=read(dest);rawcount=len(lines)
  if lang=='fr' and prefix=='c':
   assert lines[13]=='Procédures/tâches' and lines[14]=='Procédures et tâches'
   lines.pop(13);notes.append({'language':lang,'type':prefix,'note':'Two alternative procedure headings supplied; used “Procédures et tâches” once.'})
  if lang=='ja':
   translated=[];j=0
   def norm(s):return unicodedata.normalize('NFKC',s).replace('recognise','recognize').replace('’',"'")
   for i,en in enumerate(english[prefix]):
    assert norm(lines[j])==norm(en),(prefix,i,en,j,lines[j])
    j+=1
    if i+1<len(english[prefix]) and norm(lines[j])==norm(english[prefix][i+1]):
     translated.append('');notes.append({'language':lang,'key':f'{prefix}{i:03}','note':'No Japanese line directly follows this English line. Inspect adjacent translations and corrections.json before deciding which item is missing.'})
    else:translated.append(lines[j]);j+=1
   assert j==len(lines)
   lines=translated
  assert len(lines)==len(english[prefix]),(lang,prefix,len(lines),len(english[prefix]))
  cat.update({f'{prefix}{i:03}':s for i,s in enumerate(lines)})
  manifest.append({'language':lang,'file':str(dest.relative_to(R)),'sha256':hashlib.sha256(dest.read_bytes()).hexdigest(),'segments':len(lines),'source_nonempty_lines':rawcount,'encoding':encoding})
 out=R/'voice_i18n/locales'/f'{lang}.json'
 if out.exists():
  prev=json.loads(out.read_text());assert all(cat[k]==v for k,v in prev.items()),lang
 out.write_text(json.dumps(cat,ensure_ascii=False,indent=2)+'\n')
 print(lang,len(cat),'segments')
(R/'translation_sources/manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
(R/'translation_sources/import-notes.json').write_text(json.dumps(notes,ensure_ascii=False,indent=2)+'\n')
