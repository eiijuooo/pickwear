// Finite replay UI checks. Every network request must stay on the preview origin.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const root=path.resolve(__dirname,'..'),out=path.join(root,'tmp/v1-choice-review-20261125/browser-'+Date.now());fs.mkdirSync(out,{recursive:true});
const origin='http://127.0.0.1:19681',evidence={scope:'Response replay and offline calculation snapshots; not real API nor human evaluation',checks:[],screens:[],requests:[]};
(async()=>{
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 try{
  let reference;
  for(const width of [1440,390])for(const variant of ['a','b','current']){
   const context=await browser.newContext({viewport:{width,height:width===390?844:1000},serviceWorkers:'block'});
   await context.route('**/*',r=>new URL(r.request().url()).origin===origin?r.continue():r.abort());
   const page=await context.newPage();page.on('request',r=>evidence.requests.push({url:r.url(),method:r.method()}));
   page.on('pageerror',e=>evidence.checks.push({variant,width,error:e.message}));
   await page.goto(origin+(variant==='current'?'/current.html':'/?variant='+variant),{waitUntil:'networkidle'});
   const grid=variant==='current'?'.product-grid .card':'.choice-grid .choice-card';
   await page.locator(grid).first().waitFor();
   if(variant==='current')await page.getByRole('button',{name:'유사도순',exact:true,pressed:true}).waitFor();
   const ids=await page.locator(grid+' img').evaluateAll(es=>es.map(e=>e.src.match(/(?:images\/)([^/?]+)/)[1].replace('.image','')));
   if(!reference)reference=ids;assert.deepEqual(ids,reference);
   const metrics=await page.evaluate((sel)=>({width:innerWidth,overflow:document.documentElement.scrollWidth-innerWidth,
      firstProductY:document.querySelector(sel).getBoundingClientRect().top+scrollY,
      images:[...document.querySelectorAll(sel+' img')].slice(0,4).every(i=>i.complete&&i.naturalWidth>0)}),grid);
   assert.equal(metrics.overflow,0);assert(metrics.images);
   await page.screenshot({path:path.join(out,variant+'-'+width+'-search.png'),fullPage:false});
   evidence.screens.push({variant,width,metrics,ids});
   if(variant==='current'){
    await page.getByRole('button',{name:'취향 바꾸기',exact:true}).click();
    await page.getByRole('slider',{name:/품질 중시형/}).focus();
    await page.getByRole('slider',{name:/품질 중시형/}).press('End');
    await page.getByRole('dialog').getByRole('status').filter({hasText:'저장 완료'}).waitFor();
    await page.getByRole('button',{name:'취향 서랍 닫기'}).click();
    await page.locator(grid).first().waitFor();
    await page.locator(grid).first().getByRole('button',{name:/이 옷으로 코디/}).click();
    await page.locator('.outfit-grid .card').first().waitFor();
    assert(await page.locator('.outfit-grid').innerText().then(t=>t.includes('88,200')));
    await page.screenshot({path:path.join(out,variant+'-'+width+'-board.png'),fullPage:false});
    await page.locator('.outfit-grid .card').first().getByRole('button',{name:'다른 옷으로',exact:true}).click();
    await page.getByRole('button',{name:'이 옷으로 교체',exact:true}).first().click();
    assert((await page.locator('.outfit-grid').innerText()).includes('88,200'));
    evidence.checks.push({variant,width,pass:true,paths:['current App source replay','taste save','locked board','swap']});
    await context.close();continue;
   }
   if(variant==='a'){
    await page.locator(grid).nth(0).getByRole('button',{name:'비교 담기'}).click();
    await page.locator(grid).nth(1).getByRole('button',{name:'비교 담기'}).click();
    assert.equal(await page.locator('.choice-comparison article').count(),2);
    await page.locator(grid).nth(0).getByRole('button',{name:'비교 담기'}).click();
    await page.locator(grid).nth(1).getByRole('button',{name:'비교 담기'}).click();
   }
   await page.getByRole('button',{name:'취향 바꾸기',exact:true}).click();
   await page.locator('.taste-option').nth(1).click();
   await page.getByRole('button',{name:'저장하고 결과 갱신'}).click();
   await page.locator('.choice-drawer').getByRole('status').filter({hasText:'저장 완료'}).waitFor();
   await page.getByRole('button',{name:'닫기 ×',exact:true}).click();
   // Sorting alone leaves preference unchanged, even if the visible order changes.
   assert.equal(await page.evaluate(v=>localStorage.getItem('choice-taste:'+v),variant),'quality');
   await page.getByRole('button',{name:'개인화순',exact:true}).click();
   const personal=await page.locator(grid).evaluateAll(es=>es.map(e=>e.dataset.itemId));assert.notDeepEqual(personal,reference);
   await page.getByRole('button',{name:'유사도순',exact:true}).click();
   assert.equal(await page.evaluate(v=>localStorage.getItem('choice-taste:'+v),variant),'quality');
   await page.reload({waitUntil:'networkidle'});await page.locator(grid).first().waitFor();
   assert((await page.locator('.choice-context').innerText()).includes('품질 중시형'));
   await page.locator('[data-item-id="5339819"]').getByRole('button',{name:'이 바지로 코디 만들기'}).click();
   await page.locator('.choice-board').waitFor();
   const fixed=await page.locator('.choice-board [data-item-id="5339819"]').innerText();assert(fixed.includes('88,200'));
   await page.screenshot({path:path.join(out,variant+'-'+width+'-board.png'),fullPage:false});
   await page.getByRole('button',{name:'상의 바꾸기',exact:true}).click();
   await page.getByRole('button',{name:'이 상의로 교체',exact:true}).first().click();
   assert.equal(await page.locator('.choice-board [data-item-id="5339819"]').count(),1);
   assert(await page.locator('.choice-change').isVisible());
   assert(await page.locator('.choice-change').evaluate(e=>e.getBoundingClientRect().top<innerHeight));
   await page.screenshot({path:path.join(out,variant+'-'+width+'-swapped.png'),fullPage:false});
   await page.getByRole('button',{name:'옷 찾기',exact:true}).click();
   await page.getByRole('textbox',{name:'찾고 싶은 옷'}).fill('카키 바지');
   await page.locator('.choice-sim summary').click();
   await page.getByRole('button',{name:'사진 한도 오류 표본'}).click();assert.equal(await page.locator(grid).count(),0);
   await page.getByRole('button',{name:'사진 빼고 검색어 입력'}).click();
   assert.equal(await page.getByRole('textbox',{name:'찾고 싶은 옷'}).inputValue(),'카키 바지');
   assert(await page.getByRole('textbox',{name:'찾고 싶은 옷'}).evaluate(e=>e===document.activeElement));
   assert.equal(await page.locator(grid).count(),0);
   await page.getByRole('button',{name:'검색',exact:true}).click();await page.locator(grid).first().waitFor();
   await page.getByRole('checkbox',{name:'저장 실패 표본'}).check();
   await page.getByRole('button',{name:'취향 바꾸기',exact:true}).click();
   await page.locator('.taste-option').nth(0).click();
   await page.getByRole('button',{name:'저장하고 결과 갱신'}).click();
   await page.locator('.choice-drawer').getByRole('status').filter({hasText:'저장 실패'}).waitFor();
   assert.equal(await page.evaluate(v=>localStorage.getItem('choice-taste:'+v),variant),'quality');
   await page.getByRole('button',{name:'닫기 ×',exact:true}).click();
   await page.getByRole('checkbox',{name:'저장 실패 표본'}).uncheck();
   await page.getByRole('button',{name:'취향 바꾸기',exact:true}).click();
   await page.locator('.taste-option').nth(0).click();
   await page.getByRole('button',{name:'다시 저장'}).click();
   await page.locator('.choice-drawer').getByRole('status').filter({hasText:'저장 완료'}).waitFor();
   await page.getByRole('button',{name:'닫기 ×',exact:true}).click();
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0);
   evidence.checks.push({variant,width,pass:true,paths:['same 12 IDs','taste save and restore','sort preserves taste','locked board','swap','failure→remove→keyword']});
   await context.close();
  }
  const page=await browser.newPage({viewport:{width:1600,height:1000}});
  await page.goto(origin+'/review.html',{waitUntil:'networkidle'});
  assert.equal(await page.locator('.review-outfit').count(),13);
  assert.equal(await page.locator('.review-top5 article').count(),5);
  await page.locator('#photo').scrollIntoViewIfNeeded();await page.screenshot({path:path.join(out,'photo-top5.png'),fullPage:false});
  for(let i=0;i<2;i++){await page.locator('.review-pairs').nth(i).scrollIntoViewIfNeeded();await page.locator('.review-pairs').nth(i).screenshot({path:path.join(out,'outfits-'+i+'.png')});}
  assert(!await page.locator('.review-pairs').allInnerTexts().then(t=>/가성비형|품질 중시형/.test(t.join(' '))));
  for(const p of ['/../.env','/api/search','/blind-key.json'])assert.equal((await page.request.get(origin+p)).status(),404);
  assert(evidence.requests.filter(r=>new URL(r.url).origin===origin).every(r=>r.method==='GET'));
  evidence.checks.push({pass:true,paths:['13 unfilled choice forms','top5 side by side','hidden taste names','no writable API']});
  evidence.pass=!evidence.checks.some(x=>x.error);
 }finally{fs.writeFileSync(path.join(out,'verification.json'),JSON.stringify(evidence,null,2));await browser.close();}
 console.log(JSON.stringify({out,pass:evidence.pass,checks:evidence.checks.length}));
})().catch(e=>{console.error(e);process.exitCode=1;});
