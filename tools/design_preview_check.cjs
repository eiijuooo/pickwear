// Project-owned headless renderer; preview responses are replay, production untouched.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const root=path.resolve(__dirname,'..'),out=path.join(root,'output/v1-design-preview-20261124/captures');fs.mkdirSync(out,{recursive:true});
const evidence={scope:'Design-only response replay; same immutable data across variants',screens:[],checks:[],requests:[]};
(async()=>{
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 try{
  const context=await browser.newContext({deviceScaleFactor:1,serviceWorkers:'block'});
  await context.route('**/*',r=>{const u=new URL(r.request().url());if(u.origin==='http://127.0.0.1:19680'||['fonts.googleapis.com','fonts.gstatic.com'].includes(u.hostname))return r.continue();return r.abort();});
  const page=await context.newPage();page.on('request',r=>evidence.requests.push({url:r.url(),method:r.method()}));
  let reference;
  for(const width of [1600,390])for(const variant of ['a','b','c']){
   await page.setViewportSize({width,height:width===390?844:1000});
   await page.goto('http://127.0.0.1:19680/?variant='+variant,{waitUntil:'networkidle'});await page.locator('.product-grid .preview-card').first().waitFor();
   await page.evaluate(()=>document.fonts.ready);const ids=await page.locator('.product-grid .preview-card').evaluateAll(es=>es.map(e=>e.dataset.itemId));
   if(!reference)reference=ids;assert.deepEqual(ids,reference);
   let measure=await page.evaluate(()=>({viewport:innerWidth,dpr:devicePixelRatio,overflow:document.documentElement.scrollWidth-innerWidth,
      firstCardY:document.querySelector('.product-grid').getBoundingClientRect().top,font:document.fonts.check('16px "Noto Sans KR"'),mainWidth:document.querySelector('main').getBoundingClientRect().width,
      images:[...document.querySelectorAll('.product-grid img')].slice(0,4).map(i=>({loaded:i.complete&&i.naturalWidth>0,src:i.getAttribute('src')}))}));
   assert.equal(measure.overflow,0);assert(measure.images.every(x=>x.loaded));
   await page.screenshot({path:path.join(out,`${variant}-${width}-search.png`),fullPage:false});
   evidence.screens.push({variant,width,screen:'search',measure,ids});
   await page.getByRole('button',{name:'취향 바꾸기',exact:true}).click();await page.getByRole('dialog').getByRole('button',{name:/품질 중시형/}).click();await page.getByRole('button',{name:'닫기 ×',exact:true}).click();
   assert.notDeepEqual(await page.locator('.product-grid .preview-card').evaluateAll(es=>es.map(e=>e.dataset.itemId)),reference);
   evidence.checks.push({variant,width,check:'recorded taste comparison',pass:true});
   await page.getByRole('button',{name:'코디 보드',exact:true}).click();await page.locator('.board-grid .preview-card').first().waitFor();
   await page.screenshot({path:path.join(out,`${variant}-${width}-board.png`),fullPage:false});
   assert.equal(await page.locator('.board-grid [data-item-id="2383020"] .badge').count(),1);
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0);
   evidence.screens.push({variant,width,screen:'board',total:await page.locator('.budget strong').innerText()});
   await page.getByRole('button',{name:'다른 상의 보기',exact:true}).click();await page.getByRole('button',{name:'이 상의로 교체',exact:true}).first().click();
   assert.equal(await page.locator('.board-grid [data-item-id="2383020"] .badge').count(),1);
   evidence.checks.push({variant,width,check:'recorded swap retains anchor',pass:true,total:await page.locator('.budget strong').innerText()});
   await page.getByRole('button',{name:'옷 찾기',exact:true}).click();
   await page.getByRole('textbox',{name:'찾고 싶은 옷'}).fill('바지');await page.locator('.preview-settings summary').click();
   await page.getByRole('button',{name:'사진 오류 안내 보기',exact:true}).click();
   assert.equal(await page.locator('.product-grid .preview-card').count(),0);assert.equal(await page.locator('.conditions').count(),0);
   await page.getByRole('button',{name:'사진 빼고 검색어 입력',exact:true}).click();
   assert.equal(await page.getByRole('textbox',{name:'찾고 싶은 옷'}).inputValue(),'바지');
   assert(await page.getByRole('textbox',{name:'찾고 싶은 옷'}).evaluate(e=>e===document.activeElement));
   assert(await page.locator('.product-grid .preview-card').count()>0);
   evidence.checks.push({variant,width,check:'replayed photo error clears prior cards and retains query/focus on removal',pass:true});
  }
  await page.setViewportSize({width:1000,height:1000});await page.goto('http://127.0.0.1:19680/mobile.html?variant=b',{waitUntil:'networkidle'});
  const inner=page.frames().find(f=>f.url().includes('/?variant=b'));assert(inner);
  assert.equal(await inner.evaluate(()=>innerWidth),390);assert(await inner.locator('.product-grid .preview-card').count()>0);
  evidence.checks.push({check:'desktop comparison wrapper renders real 390px viewport',pass:true});
  for(const p of ['/../.env','/api/search','/.git/config','/data/raw/'])assert.equal((await context.request.get('http://127.0.0.1:19680'+p)).status(),404);
  evidence.checks.push({check:'repository and API are not served',pass:true});
  assert(evidence.requests.every(r=>r.method==='GET'));evidence.checks.push({check:'no writes or provider requests',pass:true});
 }finally{fs.writeFileSync(path.join(out,'verification.json'),JSON.stringify(evidence,null,2));await browser.close();}
 console.log(JSON.stringify({screens:evidence.screens.length,checks:evidence.checks.length}));
})().catch(e=>{console.error(e);process.exitCode=1;});
