// Focused review-link/input/export checks after the flow suite. Local snapshots only.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const root=path.resolve(__dirname,'..'),origin='http://127.0.0.1:19681';
const out=path.join(root,'tmp/v1-choice-followup-20261125/final-'+Date.now());fs.mkdirSync(out,{recursive:true});
const result={scope:'Automated preview checks, not human feedback or real API',checks:[],provider_calls:0};
const currentOnly=process.argv.includes('--current-only');
(async()=>{
 const b=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 try{
  for(const width of currentOnly?[]:[1440,390]){
   const c=await b.newContext({viewport:{width,height:width===390?844:1000},acceptDownloads:true});
   await c.addInitScript(()=>localStorage.setItem('choice-automation','1'));
   await c.route('**/*',r=>new URL(r.request().url()).origin===origin?r.continue():r.abort());
   const p=await c.newPage();await p.goto(origin+'/review.html#photo',{waitUntil:'networkidle'});
   await p.waitForFunction(()=>{const e=document.getElementById('photo');return e&&e.getBoundingClientRect().top>=-1&&e.getBoundingClientRect().top<innerHeight;});
   assert.equal(await p.locator('.photo-revealed').count(),0);assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0);
   await p.waitForFunction(()=>[...document.querySelectorAll('#photo img')].every(e=>e.complete&&e.naturalWidth>0));
   await p.screenshot({path:path.join(out,'photo-blind-'+width+'.png')});
   await p.goto(origin+'/review.html#outfits',{waitUntil:'networkidle'});
   const card=p.locator('.review-outfit').first();await card.getByLabel('이 목적이라면').selectOption('한 벌 바꾸면 입겠다');
   await card.getByLabel('이유·바꾸고 싶은 상품').fill('자동 조작: 사람 착용 의견 아님');await card.locator('summary').click();
   await card.getByLabel('고를 만한 상의').selectOption({index:2});await card.getByLabel('이 교체 대안을 고른 이유 / 대안이 없는 이유').fill('자동 저장 확인');
   await p.reload({waitUntil:'networkidle'});assert.equal(await p.locator('.review-outfit').first().getByLabel('이 목적이라면').inputValue(),'한 벌 바꾸면 입겠다');
   const wait=p.waitForEvent('download');await p.getByRole('button',{name:'작성한 코디 선택표 내려받기'}).click();const download=await wait;const location=await download.path();const body=JSON.parse(fs.readFileSync(location,'utf8'));
   assert.equal(body.answers['walk-X-1'].swapReason,'자동 저장 확인');assert.equal(body.automation,true);
   const photoWait=p.waitForEvent('download');await p.getByRole('button',{name:'사진 선택표 내려받기'}).click();
   const photoDownload=await photoWait;assert.equal(JSON.parse(fs.readFileSync(await photoDownload.path(),'utf8')).automation,true);
   await p.getByLabel('다음에 할 선택').selectOption('아우터 제외하고 상의 포함');await p.getByLabel('이유·막힌 점',{exact:true}).fill('자동 확인: 실제 의견 아님');
   await p.reload({waitUntil:'networkidle'});assert.equal(await p.getByLabel('다음에 할 선택').inputValue(),'아우터 제외하고 상의 포함');
   const missingWait=p.waitForEvent('download');await p.getByRole('button',{name:'이 과제 기록 내려받기'}).click();
   const missingDownload=await missingWait;const missingBody=JSON.parse(fs.readFileSync(await missingDownload.path(),'utf8'));assert.equal(missingBody.automation,true);assert.equal(missingBody.reason,'자동 확인: 실제 의견 아님');
   result.checks.push({width,pass:true,paths:['direct #photo opens photo section','no initial rank','no horizontal overflow','wear/alternative reason survives refresh and export']});
   await c.close();
  }
  for(const variant of currentOnly?['current']:['current','a','b']){
   const c=await b.newContext({viewport:{width:390,height:844}});await c.addInitScript(()=>localStorage.setItem('choice-automation','1'));
   await c.route('**/*',r=>new URL(r.request().url()).origin===origin?r.continue():r.abort());const p=await c.newPage();
   await p.goto(origin+(variant==='current'?'/current.html':'/?variant='+variant),{waitUntil:'networkidle'});
   await p.getByLabel('비교할 사진 선택',{exact:true}).setInputFiles(path.join(root,'output/v1-choice-preview-20261125/original.png'));
   const grid=variant==='current'?'.product-grid .card':'.choice-grid .choice-card';assert.equal(await p.locator(grid).count(),0);
   await p.getByRole('button',{name:'검색',exact:true}).click();await p.locator(grid).first().waitFor();
   const data=JSON.parse(fs.readFileSync(path.join(root,'output/v1-choice-preview-20261125/data.json'),'utf8'));
   const texts=await p.locator(grid).allTextContents();for(let i=0;i<12;i++)assert(texts[i].includes(data.tastes.value.similarity_results[i].price.toLocaleString('ko-KR')+'원'));
   if(variant==='current'){
    await p.locator('.site-header .taste').click();
    const qualityName=data.personas.find(r=>r.key==='quality').name;
    await p.locator('.persona-range').filter({hasText:qualityName}).getByRole('slider').press('End');
    await p.getByRole('dialog').getByRole('status').filter({hasText:'저장 완료'}).waitFor();
    await p.getByRole('button',{name:'저장됨 · 닫기'}).click();
    await p.getByRole('button',{name:'개인화순',exact:true}).click();await p.getByRole('button',{name:'유사도순',exact:true}).click();
    assert.equal(await p.evaluate(()=>localStorage.getItem('choice-taste:current')),'quality');
    await p.getByRole('button',{name:'사진 제거',exact:true}).click();await p.getByLabel('찾고 싶은 옷',{exact:true}).fill('카키 바지');
    await p.getByRole('button',{name:'검색',exact:true}).click();
    const anchor=p.locator('.product-grid .card').filter({has:p.locator('img[src*="1734014"]')});await anchor.getByRole('button',{name:/이 옷으로 코디/}).click();
    await p.locator('.outfit-grid img[src*="1734014"]').waitFor();assert.equal(await p.locator('.outfit-grid .card').count(),2);assert.equal(await p.locator('.set-tabs button').count(),3);
    await p.locator('.outfit-grid').getByRole('button',{name:'다른 옷으로',exact:true}).click();await p.getByRole('button',{name:'이 옷으로 교체',exact:true}).first().click();
    await p.locator('.board-controls label').filter({hasText:'아우터'}).locator('select').selectOption('no');await p.locator('.outfit-grid h3').filter({hasText:'상의'}).waitFor();
    await p.locator('.outfit-grid').getByRole('button',{name:'다른 옷으로',exact:true}).click();await p.getByRole('button',{name:'이 옷으로 교체',exact:true}).first().click();
    await p.locator('.outfit-grid img[src*="1734014"]').waitFor();await p.screenshot({path:path.join(out,'current-missing-top-recovered-390.png')});
    result.checks.push({variant,pass:true,paths:['current preference save','sorting preserves preference','missing-top current outer swap','existing outer select then top swap'],budgetDisplay:await p.locator('.budget-summary').innerText()});
   }
   // A fresh navigation starts before search and never reuses cards for a different file.
   await p.reload({waitUntil:'networkidle'});assert.equal(await p.locator(grid).count(),0);
   if(variant==='current')assert.equal(await p.evaluate(()=>localStorage.getItem('choice-taste:current')),'quality');
   await p.getByLabel('비교할 사진 선택',{exact:true}).setInputFiles({name:'different.jpg',mimeType:'image/jpeg',buffer:fs.readFileSync(path.join(root,'output/v1-choice-preview-20261125/images/2383020.image'))});
   await p.getByRole('button',{name:'검색',exact:true}).click();await p.getByRole('alert').waitFor();assert.equal(await p.locator(grid).count(),0);
   result.checks.push({variant,pass:true,paths:['actual file chooser known bytes','same 12 prices','fresh page before search','unknown photo rejected, not fake success']});
   await c.close();
  }
  result.pass=true;
 }finally{fs.writeFileSync(path.join(out,'verification.json'),JSON.stringify(result,null,2));await b.close();}
 console.log(JSON.stringify({out,...result}));
})().catch(e=>{result.error=e.message;fs.writeFileSync(path.join(out,'verification.json'),JSON.stringify(result,null,2));console.error(e);process.exitCode=1;});
