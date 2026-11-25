// Focused checks after the final replay input guard and swap summary changes.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const root=path.resolve(__dirname,'..'),origin='http://127.0.0.1:19681';
const out=path.join(root,'tmp/v1-choice-review-20261125/final-browser-'+Date.now());fs.mkdirSync(out);
(async()=>{
 const b=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 const evidence={scope:'preview only; no human result or external API',checks:[]};
 try{
  for(const variant of ['a','b']){
   const c=await b.newContext({viewport:{width:390,height:844},serviceWorkers:'block'});
   await c.route('**/*',r=>new URL(r.request().url()).origin===origin?r.continue():r.abort());
   await c.addInitScript(v=>localStorage.setItem('choice-taste:'+v,'quality'),variant);
   const p=await c.newPage();await p.goto(origin+'/?variant='+variant,{waitUntil:'networkidle'});
   await p.locator('[data-item-id="5339819"]').getByRole('button',{name:'이 바지로 코디 만들기'}).click();
   await p.getByRole('button',{name:'상의 바꾸기',exact:true}).click();
   await p.getByRole('button',{name:'이 상의로 교체',exact:true}).first().click();
   const change=p.locator('.choice-change');assert((await change.innerText()).includes('187,990원'));
   assert((await change.innerText()).includes('12,010원'));
   assert(await change.evaluate(e=>e.getBoundingClientRect().top>=0&&e.getBoundingClientRect().bottom<=innerHeight));
   await p.screenshot({path:path.join(out,variant+'-390-swap-summary.png')});
   assert.equal(await p.locator('.choice-board [data-item-id="5339819"]').count(),1);
   await p.getByRole('button',{name:'원래 세트로 돌아가 다시 비교'}).click();
   assert.equal(await p.locator('[data-testid="board-total"]').innerText(),'180,590원');
   await p.getByRole('button',{name:'상의 바꾸기',exact:true}).click();
   await p.locator('.choice-sets button').nth(1).click();assert.equal(await p.locator('#swap-list').count(),0);
   evidence.checks.push({variant,pass:true,paths:['visible old/new total and balance','one swap snapshot basis','old alternatives cleared by set change']});
   await c.close();
  }
  const c=await b.newContext({viewport:{width:1440,height:1000}}),p=await c.newPage();
  await c.route('**/*',r=>new URL(r.request().url()).origin===origin?r.continue():r.abort());
  await p.goto(origin+'/current.html',{waitUntil:'networkidle'});await p.locator('.product-grid .card').first().waitFor();
  assert.equal(await p.getByRole('button',{name:'유사도순',pressed:true}).count(),1);
  await p.getByLabel('사진 올리기').setInputFiles({name:'not-the-original.jpg',mimeType:'image/jpeg',buffer:fs.readFileSync(path.join(root,'output/v1-choice-preview-20261125/images/2383020.image'))});
  await p.getByRole('alert').filter({hasText:'미리보기에 없는 조건'}).waitFor();
  assert.equal(await p.locator('.product-grid .card').count(),0);
  evidence.checks.push({pass:true,paths:['current source replay accepts only original photo','unrecorded photo not represented as a successful search']});
  await p.goto(origin+'/mobile.html',{waitUntil:'networkidle'});
  for(const frame of p.frames().filter(f=>f.parentFrame()))assert.equal(await frame.evaluate(()=>innerWidth),390);
  assert.equal(p.frames().filter(f=>f.parentFrame()).length,3);
  evidence.checks.push({pass:true,paths:['three real 390px frame viewports']});
  await p.goto(origin+'/review.html',{waitUntil:'networkidle'});
  for(const index of [0,6]){
   const card=p.locator('.review-outfit').nth(index);await card.locator('summary').click();
   await card.screenshot({path:path.join(out,'choice-with-alternatives-'+index+'.png')});
  }
  evidence.pass=true;
 }finally{fs.writeFileSync(path.join(out,'verification.json'),JSON.stringify(evidence,null,2));await b.close();}
 console.log(JSON.stringify({out,...evidence}));
})().catch(e=>{console.error(e);process.exitCode=1;});
