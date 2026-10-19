"""Render shareable researcher link directories from a verified provisioning journal."""
import argparse
import html
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from survey_languages import LANGUAGES

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('journal',type=Path)
args=parser.parse_args()
data=json.loads(args.journal.read_text())
assert data.get('verified') and len(data['rooms'])==3*len(LANGUAGES),'Finish live verification first'
rows=data['rooms'];root=Path(__file__).resolve().parents[1]
labels={'en':'English','es':'Spanish (LatAm / Mexican)','ar':'Arabic (Egyptian / MSA)','ru':'Russian','kk':'Kazakh','pt-br':'Portuguese (Brazil)','cs':'Czech','fr':'French','id':'Indonesian','ja':'Japanese','tr':'Turkish','uk':'Ukrainian'}
md=['# Language and condition room links','',
    'Rooms verified on 2026-10-19 after Heroku release v51 (`13df287`), which gave English the same fixed-condition rooms as every translation. Each recruitment room has 2,000 total participant slots and a fixed condition. The original mixed-condition English room (`survey_main`, the `interview` app) and all previously attached room sessions are unchanged. Japanese PVQ items 9–10 were corrected in v50 (`c025afe`). Pre-deployment PostgreSQL backup: `b005`.','',
    '## Recruitment links','','| Language | Voice recording | Written | Likert scenarios |','| --- | --- | --- | --- |']
parts=['<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Atlas survey — language and condition links</title><style>body{font:16px/1.5 system-ui,sans-serif;color:#182d36;background:#f5f0e8;max-width:1250px;margin:40px auto;padding:0 20px}h1{font-size:2rem}section{background:#fff;border:1px solid #dcd6cc;border-radius:12px;padding:24px;margin:24px 0}.table-wrap{overflow-x:auto}table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:13px;border-bottom:1px solid #e8e5de}a{color:#215f50}small{color:#4b5b62}.notice{border-left:4px solid #b9693d;padding:12px 18px;background:#fff6ed}button{font:inherit;border:1px solid #a8b5ae;border-radius:5px;background:#fff;color:#215f50;padding:4px 8px;margin-left:8px;cursor:pointer}@media(max-width:600px){body{padding:0 12px}section{padding:16px}button{display:block;margin:6px 0}}#status{min-height:1.5em}</style></head><body><h1>Atlas survey room links</h1><p>11 languages × 3 conditions · 2,000 participant slots per recruitment room</p><p>Verified September 15, 2026. The original English link and existing voice rooms are preserved.</p><div class="notice">New translated sessions currently finish on their thank-you page. Set the matching recruitment-platform completion URL in each session before using a project that requires one.</div>']
for preview in [False,True]:
 if preview:
  md+=['','## Separate preview links','','Use these to test without consuming recruitment slots. These sessions are labelled `PREVIEW ONLY`. Exclude preview sessions from analyses of all-session exports.','', '| Language | Voice preview | Written preview | Likert preview |','| --- | --- | --- | --- |']
 parts.append('<section><h2>'+('Preview links' if preview else 'Recruitment links')+'</h2>')
 if preview:parts.append('<p>Test here without using recruitment slots. Exclude sessions labelled <strong>PREVIEW ONLY</strong> from data analyses.</p>')
 parts.append('<div class="table-wrap"><table><thead><tr><th>Language</th><th>Voice recording</th><th>Written</th><th>Likert scenarios</th></tr></thead><tbody>')
 for lang in LANGUAGES:
  cells=[];htmlcells=[]
  for kind in ['voice','written','likert']:
   r=rows['survey_'+kind+'_'+lang.replace('-','_')];url=r['preview_url' if preview else 'url']
   cells.append('['+('Try' if preview else 'Open')+']('+url+')')
   htmlcells.append('<td><a target="_blank" rel="noopener" href="'+html.escape(url,quote=True)+'">'+('Try survey' if preview else 'Open room')+'</a><button data-url="'+html.escape(url,quote=True)+'" aria-label="Copy '+html.escape(labels[lang]+' '+kind+(' preview' if preview else ' room'))+' link">Copy</button></td>')
  md.append('| '+labels[lang]+' | '+' | '.join(cells)+' |')
  parts.append('<tr><th scope="row">'+html.escape(labels[lang])+'</th>'+''.join(htmlcells)+'</tr>')
 parts.append('</tbody></table></div></section>')
md+=['','## Completion and review','','New translated sessions have no completion redirect configured. They end on the translated thank-you page. Configure each project’s completion URL before recruitment through a platform that requires it.','',
     'Japanese PVQ item 10 (having a good time / treating oneself) was missing. The supplied humility translation was misplaced and is now restored to item 9; item 10 has a supplemental translation flagged for native-speaker review. The comparison also records consent-payment and response-anchor corrections.','',
     '[Implementation and validation](MULTILINGUAL_SURVEYS.md) · [Translation comparison](translation-comparison.html) · [Copyable link directory](language-room-links.html)','',
     '## Session IDs','','| Room | Recruitment session | Preview session |','| --- | --- | --- |']
for name,r in rows.items():md.append(f'| `{name}` | `{r["session_code"]}` | `{r["preview_session"]}` |')
md+=['','The original English room remains at `/room/survey_main` attached to `kl6j72m9`. Earlier 500-slot language sessions are preserved but are not the active recruitment sessions. No historical or ongoing participant data was deleted.','']
parts.append('<p id="status" role="status"></p><p><a href="translation-comparison.html">Translation comparison and documented corrections</a></p><p><small>Japanese values item 10 (having a good time / treating oneself) needs native-speaker review of its supplemental translation. The supplied humility translation has been restored to item 9. This directory is for researchers; distribute the specific room link for the intended language and condition.</small></p><script>document.querySelectorAll("button[data-url]").forEach(button=>button.addEventListener("click",async()=>{const text=button.dataset.url;try{await navigator.clipboard.writeText(text);document.getElementById("status").textContent="Link copied.";}catch(e){document.getElementById("status").textContent=text;}}));</script></body></html>')
(root/'docs/LANGUAGE_LINKS.md').write_text('\n'.join(md))
(root/'docs/language-room-links.html').write_text(''.join(parts))
print('Wrote docs/LANGUAGE_LINKS.md and docs/language-room-links.html')
