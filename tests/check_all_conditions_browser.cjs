// Local-only end-to-end browser checks; synthetic microphone only.
const {chromium}=require(process.env.ATLAS_PLAYWRIGHT_PATH || 'playwright');
const fs=require('fs'),path=require('path'),assert=require('assert');
const root=path.resolve(__dirname,'..'),base='http://127.0.0.1:8125';
const languages=['es','ar','ru','kk','pt-br','cs','fr','id','ja','tr','uk'];
const out=path.join(root,'.qa','screenshots-all');fs.mkdirSync(out,{recursive:true});
const ui=JSON.parse(fs.readFileSync(path.join(root,'voice_i18n/ui.json'))),errors=[];
async function next(page,name){await Promise.all([page.waitForURL('**/'+name+'/**'),page.locator('button.otree-btn-next').click()]);}
async function width(page,label){const d=await page.evaluate(()=>({width:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth}));assert(d.scroll<=d.width+1,label+JSON.stringify(d));}
async function begin(browser,lang,kind){
 const context=await browser.newContext({viewport:{width:390,height:844},permissions:['microphone']});
 const page=await context.newPage();page.on('pageerror',e=>errors.push(lang+' '+kind+': '+e.message));
 await page.goto(base+'/room/survey_'+kind+'_'+lang.replace('-','_'));
 await page.locator('form button').click();await page.waitForURL('**/BotCheck/**');
 assert.equal(await page.locator('html').getAttribute('lang'),lang);
 await page.check('input[value="Blue line"]');await next(page,'Consent');
 await page.check('input[name=consent][value="Yes"]');
 await next(page,kind==='likert'?'DilemmaLikert':'DilemmaInstructions');
 if(kind!=='likert')await next(page,kind==='voice'?'DilemmaVocal':'DilemmaWritten');
 await width(page,lang+' '+kind);return {lang,kind,context,page};
}
async function experience(state){
 const {page,lang,kind}=state;
 await width(page,lang+' experience');
 assert.equal(await page.locator('input[name^=exp_][type=radio]').count(),28);
 for(let i=1;i<=4;i++)await page.check('input[name=exp_'+i+'][value="4"]');
 await next(page,kind==='likert'?'HumanValues':'Reflection');
 if(kind!=='likert'){
   const answer=lang==='ja'?'友人への配慮と公平さの両方が大切だと思います。':'Local browser test response only.';
   await page.locator('#id_reflection_text').fill(answer);await next(page,'HumanValues');
 }
 assert.equal(await page.locator('.likert-item').count(),21);await width(page,lang+' values');
}
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',args:['--use-fake-ui-for-media-stream','--use-fake-device-for-media-stream','--autoplay-policy=no-user-gesture-required']});
 const recordings=[];
 try{
  for(const lang of languages){
   const state=await begin(browser,lang,'voice');recordings.push(state);
   assert(await state.page.locator('#btn-submit').isDisabled());
   await state.page.screenshot({path:path.join(out,lang+'-voice-mobile.png'),fullPage:true});
   await state.page.click('#btn-start');await state.page.locator('#state-recording').waitFor({state:'visible'});
  }
  const paused=recordings[0].page;await paused.click('#btn-pause');
  const before=await paused.locator('#timer').innerText();await new Promise(r=>setTimeout(r,1200));
  assert.equal(await paused.locator('#timer').innerText(),before);await paused.click('#btn-resume');
  console.log('11 recording browsers started; pause/resume timer PASS');
  for(const lang of languages){
   for(const kind of ['written','likert']){
    const state=await begin(browser,lang,kind),page=state.page;
    await page.screenshot({path:path.join(out,lang+'-'+kind+'-mobile.png'),fullPage:true});
    if(kind==='written'){
      const box=page.locator('#id_dilemma_text'),submit=page.locator('#btn-submit');
      await box.fill('word '.repeat(99));assert(await submit.isDisabled());
      await box.fill('word '.repeat(3001));assert(await submit.isDisabled());
      const answer=lang==='ja'?'困った時には友人のことを考えて、公平な判断をすることが大切だと思いました。'.repeat(12):'Local test answer only. '.repeat(40);
      await box.fill(answer);assert(!(await submit.isDisabled()));
      if(lang==='ja'){
        const actual=await page.evaluate(()=>atlasWordCount(document.getElementById('id_dilemma_text').value));assert(actual>=100 && actual<3000);
        const fixtures=JSON.parse(fs.readFileSync(path.join(root,'.qa/wordcount-fixtures.json')));
        const mismatches=await page.evaluate(rows=>rows.filter(x=>atlasWordCount(x.text)!==x.count),fixtures);assert.deepEqual(mismatches,[],'Japanese client/server word counts differ');
      }
      const prevented=await box.evaluate(el=>!el.dispatchEvent(new Event('paste',{bubbles:true,cancelable:true})));assert(prevented);
      await box.fill(answer+' ');await next(page,'ExperienceSurvey');
    }else{
      assert.equal(await page.locator('.likert-item').count(),11);
      assert.equal(await page.locator('.pole-label').count(),22);
      assert.equal(await page.locator('.likert-options .pvq-mini').count(),0);
      assert.equal(await page.locator('.likert-options').first().evaluate(el=>getComputedStyle(el).flexDirection),'column');
      if(lang==='ar'){
       await page.setViewportSize({width:1440,height:1000});await width(page,'Arabic Likert desktop');
       await page.screenshot({path:path.join(out,'ar-likert-desktop.png'),fullPage:true});await page.setViewportSize({width:390,height:844});
      }
      for(let i=1;i<=11;i++)await page.check('input[name=likert_c_'+i+'][value="4"]');
      await next(page,'ExperienceSurvey');
    }
    await experience(state);await state.context.close();console.log(lang+' '+kind+': mobile layout, controls, submit, experience and values PASS');
   }
  }
  for(const state of recordings){
    const {page,lang}=state;
    // A long test run may have hit the 300-second automatic stop already.
    if(await page.locator('#state-recording').isVisible()){
      await page.waitForFunction(()=>document.getElementById('rec-min-status').classList.contains('rec-min-ok'),null,{timeout:55000});
      await page.click('#btn-stop');
    }
    await page.waitForFunction(()=>!document.getElementById('btn-submit').disabled);
    const audio=await page.evaluate(async()=>{const el=document.getElementById('playback');await el.play();await new Promise(r=>setTimeout(r,200));const result={error:el.error&&el.error.message,paused:el.paused,bytes:document.getElementById('id_voice_answer').value.length,seconds:Number(document.getElementById('id_voice_duration_seconds').value)};el.pause();return result;});
    assert(!audio.error&&!audio.paused&&audio.bytes>1000&&audio.seconds>=40&&audio.seconds<=300,JSON.stringify(audio));
    await next(page,'ExperienceSurvey');await experience(state);await state.context.close();
    console.log(lang+' voice: recording, playback, duration gate, submit and later pages PASS');
  }
  assert.deepEqual(errors,[]);
  fs.writeFileSync(path.join(root,'.qa/browser-all-results.json'),JSON.stringify({languages,conditions:['vocal','written','likert'],screenshots:out,microphone:'synthetic',widths:[390,1440],pauseResume:true,japaneseCountsMatch:true,javascriptErrors:errors},null,2));
  console.log('PASS: 33 browser flows; no JavaScript errors or horizontal overflow');
 }finally{await browser.close();}
})().catch(e=>{console.error(e,errors);process.exit(1)});
