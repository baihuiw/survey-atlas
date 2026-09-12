// Local-only browser QA. Chromium receives a synthetic microphone, never the user's.
const {chromium} = require(process.env.ATLAS_PLAYWRIGHT_PATH || 'playwright');
const fs = require('fs');
const path = require('path');
const assert = require('assert');
const root = path.resolve(__dirname, '..');
const out = path.join(root,'.qa','screenshots');fs.mkdirSync(out,{recursive:true});
const base='http://127.0.0.1:8123';
const headers={'otree-rest-key':'local-translation-test','Content-Type':'application/json'};
const errors=[];
function localCheck(url){assert(url.startsWith(base),'QA only runs on localhost');}
async function next(page){await Promise.all([page.waitForURL(url=>url.href!==page.url()),page.locator('button.otree-btn-next').click()]);}
async function submitTo(page,expected){await Promise.all([page.waitForURL('**/'+expected+'/**'),page.locator('button.otree-btn-next').click()]);}
async function checkWidth(page,label){
  const dimensions=await page.evaluate(()=>({width:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth}));
  assert(dimensions.scroll<=dimensions.width+1,label+' overflows: '+JSON.stringify(dimensions));
}
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true,args:['--use-fake-ui-for-media-stream','--use-fake-device-for-media-stream']});
 const states=[];
 try {
  for(const lang of ['es','ar','ru','kk']) {
    const response=await fetch(base+'/api/sessions',{method:'POST',headers,body:JSON.stringify({session_config_name:'voice_'+lang,num_participants:3,room_name:'survey_voice_'+lang})});
    assert(response.ok,await response.text());
    const context=await browser.newContext({permissions:['microphone'],viewport:{width:390,height:844}});
    const page=await context.newPage();
    page.on('pageerror',error=>errors.push(lang+': '+error.message));
    await page.goto(base+'/room/survey_voice_'+lang);
    await Promise.all([page.waitForURL('**/BotCheck/**'),page.locator('button[type=submit]').click()]);
    await checkWidth(page,lang+' bot');
    await page.check('input[value="Blue line"]');
    await submitTo(page,'Consent');
    await page.screenshot({path:path.join(out,lang+'-consent-mobile.png'),fullPage:true});
    await page.check('input[name=consent][value=Yes]');
    await submitTo(page,'DilemmaInstructions');
    await checkWidth(page,lang+' instructions');
    await page.screenshot({path:path.join(out,lang+'-instructions-mobile.png'),fullPage:true});
    await submitTo(page,'DilemmaVocal');
    await checkWidth(page,lang+' recorder');
    await page.screenshot({path:path.join(out,lang+'-recording-mobile.png'),fullPage:true});
    assert(await page.locator('#btn-submit').isDisabled());
    await page.click('#btn-start');
    await page.locator('#state-recording').waitFor({state:'visible'});
    states.push({lang,page,context});
    console.log(lang+' browser entry, consent, voice instructions, microphone: PASS');
  }
  // Actual 40-second audio gates in all four language contexts, concurrently.
  const first=states[0].page;
  await first.click('#btn-pause');
  const before=await first.locator('#timer').innerText();
  await new Promise(resolve=>setTimeout(resolve,1400));
  assert.equal(await first.locator('#timer').innerText(),before,'paused timer changed');
  await first.click('#btn-resume');
  console.log('Pause/resume timing: PASS; waiting for minimum recording duration');
  await Promise.all(states.map(async({page})=>page.waitForFunction(()=>document.getElementById('rec-min-status').classList.contains('rec-min-ok'),null,{timeout:55000})));
  for(const {lang,page} of states){
    await page.click('#btn-stop');
    await page.waitForFunction(()=>!document.getElementById('btn-submit').disabled);
    const audio=await page.evaluate(async()=>{
      const el=document.getElementById('playback');
      await el.play();
      await new Promise(resolve=>setTimeout(resolve,250));
      const result={error:el.error && el.error.message,paused:el.paused,bytes:document.getElementById('id_voice_answer').value.length,duration:Number(document.getElementById('id_voice_duration_seconds').value)};
      el.pause();return result;
    });
    assert(!audio.error && !audio.paused && audio.bytes>1000 && audio.duration>=40,JSON.stringify(audio));
    await submitTo(page,'ExperienceSurvey');
    await checkWidth(page,lang+' experience');
    await page.screenshot({path:path.join(out,lang+'-experience-mobile.png'),fullPage:true});
    for(let i=1;i<=4;i++)await page.check('input[name=exp_'+i+'][value="4"]');
    await submitTo(page,'Reflection');
    await page.locator('#id_reflection_text').fill('Local browser validation only.');
    await submitTo(page,'HumanValues');
    await checkWidth(page,lang+' values');
    await page.screenshot({path:path.join(out,lang+'-values-mobile.png'),fullPage:true});
    for(let i=1;i<=21;i++)await page.check('input[name=hv_'+i+'][value="3"]');
    await submitTo(page,'Demographics');
    await checkWidth(page,lang+' demographics');
    await page.screenshot({path:path.join(out,lang+'-demographics-mobile.png'),fullPage:true});
    console.log(lang+' real synthetic recording, playback, submission, experience, reflection, values: PASS');
  }
  // Desktop Arabic verifies RTL at the original desktop scale widths.
  const arabic=states[1].page;
  await arabic.setViewportSize({width:1440,height:1000});
  await checkWidth(arabic,'Arabic desktop');
  await arabic.screenshot({path:path.join(out,'ar-demographics-desktop.png'),fullPage:true});
  assert.deepEqual(errors,[],'JavaScript errors');
  fs.writeFileSync(path.join(root,'.qa','browser-results.json'),JSON.stringify({languages:states.map(s=>s.lang),microphone:'synthetic',recordingMinimumSeconds:40,pauseResume:true,playback:true,mobileWidth:390,desktopWidth:1440,javascriptErrors:errors},null,2));
  console.log('PASS: no JavaScript errors or horizontal page overflow');
 } finally {await browser.close();}
})().catch(error=>{console.error(error, errors);process.exit(1);});
