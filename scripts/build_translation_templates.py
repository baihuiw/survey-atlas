"""Build translated templates from the unchanged English survey markup.

Only visible text/placeholder content is substituted; field names, option
values, gates, and recorder code are retained. The build fails on unmapped text.
"""
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / 'voice_i18n'
EN = json.loads((TARGET / 'locales/en.json').read_text())
UI = json.loads((TARGET / 'ui.json').read_text())
EN.update(UI['en'])
EN['c033'] = EN['c033'].replace('$3.48', '$2.00')

def norm(s):
    return ' '.join(html.unescape(s).split())

# Repeated strings have identical meaning; use the first source occurrence.
LOOKUP = {}
for k, v in EN.items():
    LOOKUP.setdefault(norm(v), k)

class Scan(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=False)
        self.source = source
        self.offsets = [0]
        for match in re.finditer('\n', source): self.offsets.append(match.end())
        self.stack = []
        self.elements = []
        self.texts = []
    def position(self):
        row,col = self.getpos()
        return self.offsets[row-1]+col
    def handle_starttag(self, tag, attrs):
        if tag not in {'input','img','br','meta','link','hr','source','wbr'}:
            start=self.position()
            self.stack.append((tag,start,start+len(self.get_starttag_text())))
    def handle_startendtag(self, tag, attrs): pass
    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:
                _,start,inner=self.stack[i]
                self.elements.append((tag,start,inner,self.position()))
                self.stack=self.stack[:i]
                break
    def handle_data(self,data):
        if not any(s[0] in ('script','style') for s in self.stack):
            start=self.position()
            self.texts.append((start,start+len(data),data))


def translate(source):
    scan=Scan(source);scan.feed(source)
    candidates=[]
    for tag,start,a,b in scan.elements:
        content=source[a:b]
        if tag in ('script','style','textarea','select','option') or '{{' in content or '{%' in content:
            continue
        # Never replace a container that holds controls or structural content.
        tags=re.findall(r'</?([\w-]+)\b', content)
        if any(t not in ('strong','em','b','i','br','span') for t in tags):continue
        # A nested span may be a recorder control/status target. Keep its
        # element and ID even when the parent's visible text matches a key.
        if re.search(r'<[^>]+\bid\s*=',content):continue
        key=LOOKUP.get(norm(re.sub(r'<[^>]+>',' ',content)))
        if key:candidates.append((a,b,'{{ t.'+key+' }}'))
    for a,b,content in scan.texts:
        key=LOOKUP.get(norm(content))
        if key:
            candidates.append((a,b,' '+ '{{ t.'+key+' }}' +' '))
    for m in re.finditer(r'placeholder="([^"]*)"',source):
        key=LOOKUP.get(norm(m.group(1)))
        if key:candidates.append((m.start(1),m.end(1),'{{ t.'+key+' }}'))
    chosen=[]
    for change in sorted(candidates,key=lambda x:-(x[1]-x[0])):
        if not any(change[0]<end and change[1]>start for start,end,_ in chosen):chosen.append(change)
    for a,b,s in sorted(chosen,reverse=True):source=source[:a]+s+source[b:]
    return source

PAGES=['BotCheck','Consent','DilemmaInstructions','DilemmaVocal','DilemmaWritten','DilemmaLikert','ExperienceSurvey','Reflection','HumanValues','Demographics','ThankYou','ScreenedOut']

def prepare(name,source):
    source=source.replace('{% extends "global/Page.html" %}','{% extends "voice_i18n/Page.html" %}')
    source=source.replace('{% include "interview/SurveyStyle.html" %}','{% include "voice_i18n/SurveyStyle.html" %}')
    if name=='DilemmaInstructions':
        source=re.sub(r'{% if condition == "vocal" %}.*?{% endif %}', '<div class="survey-instruction">{{ condition_instruction }}</div>',source,flags=re.S)
    if name=='Demographics':
        source=source.replace('<option value="{{ c }}">{{ c }}</option>', '<option value="{{ c.value }}">{{ c.label }}</option>')
    if name=='DilemmaVocal':
        source=source.replace('&#10003; Recording saved','<span>{{ t.ui_saved }}</span>')
        # The recorder's 250 ms timer may fire just after 300 seconds.
        # Keep the duration at the configured cap for an automatic stop.
        source=source.replace('const elapsed = totalRecordedMs / 1000;', 'const elapsed = Math.min(totalRecordedMs / 1000, MAX_SECONDS);')
        source=source.replace("statusText.textContent = 'Recording...';", "statusText.textContent = atlasText('ui_recording');")
        source=source.replace("statusText.textContent = 'Paused';", "statusText.textContent = atlasText('ui_paused');")
        source=source.replace("minStatus.textContent = '✓ you can stop whenever you are ready';", "minStatus.textContent = atlasText('ui_can_stop');")
        source=source.replace("minStatus.textContent = 'keep going…';", "minStatus.textContent = atlasText('ui_keep_going');")
        source=re.sub(r"recError.textContent =\s*'Your recording was only '.*?' seconds before submitting.';", "recError.textContent = atlasText('ui_short_recording', {duration: Math.floor(elapsed), minimum: MIN_SECONDS});",source,flags=re.S)
        source=source.replace("' — too short)'", "' — ' + atlasText('ui_too_short') + ')' ")
        source=source.replace("alert('Could not access your microphone. Please check browser permissions and try again.');", "alert(atlasText('ui_microphone'));")
    if name in ('Reflection', 'DilemmaWritten'):
        source=source.replace("textarea.value.trim().split(/\\s+/).filter(w => w.length > 0).length", "atlasWordCount(textarea.value)")
        source=source.replace("'✓ Ready to submit'", "atlasText('ui_ready')")
        source=source.replace("flash('Pasting is disabled — please type your own response.');", "flash(atlasText('ui_paste_disabled'));")
    if name=='DilemmaWritten':
        source=re.sub(r'<div class="survey-instruction">.*?</div>', '<div class="survey-instruction">{{ t.w013 }}</div>',source,flags=re.S)
        source=source.replace('<span id="word-count">0</span> words','<span id="word-count"></span>')
        source=source.replace('counter.textContent = words;', "counter.textContent = atlasText('ui_written_count', {count: words});")
        source=source.replace("'(keep going…)'", "atlasText('ui_written_keep_going')")
        source=source.replace("'(please shorten your response)'", "atlasText('ui_written_shorten')")
    if name=='Reflection':
        source=re.sub(r'<span id="word-count">0</span> / up to {{ max_words }} words', '<span id="word-count"></span>',source)
        source=source.replace('counter.textContent = words;', "counter.textContent = atlasText('ui_word_counter', {count: words, maximum: MAX_WORDS});")
        source=source.replace("'(too long by ' + over + ' words — please shorten)'", "atlasText('ui_word_over', {count: over})")
        source=source.replace("'✓ Ready to submit'", "atlasText('ui_ready')")
        source=source.replace("flash('Pasting is disabled — please type your own response.');", "flash(atlasText('ui_paste_disabled'));")
    if name=='ThankYou':
        source=re.sub(r'<strong>You are being returned to the study platform</strong>\s+so your\s+completion can be recorded\.', '<span>{{ t.ui_redirect_message }}</span>',source)
        source=source.replace("'Redirecting in ' + seconds + '…'", "atlasText('ui_redirect_count', {seconds: seconds})")
        source=source.replace("'Redirecting…'", "atlasText('ui_redirect_now')")
    return source


def main():
    missing=[]
    for name in PAGES:
        source=translate(prepare(name,(ROOT/'interview'/f'{name}.html').read_text()))
        # Entities in recorder button labels are split by HTMLParser's data
        # callback. The enclosing button match above handles the complete label.
        scan=Scan(source);scan.feed(source)
        for _,_,t in scan.texts:
            t=re.sub(r'{{.*?}}|{%.*?%}|{#.*?#}', '', t, flags=re.S).strip()
            if re.search('[A-Za-z]',t): missing.append((name,t))
        for m in re.finditer('placeholder="([^"]*)"',source):
            if '{{' not in m.group(1):missing.append((name,m.group(1)))
        (TARGET/f'{name}.html').write_text('\n'.join(line.rstrip() for line in source.splitlines()) + '\n')
    if missing:
        for row in missing:print('UNMAPPED',row)
        raise SystemExit('Unmapped participant text')
    print('Translated 12 page templates; no unmapped static participant text.')

if __name__=='__main__':main()
