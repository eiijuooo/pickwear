// Manual-entry preview flows. Automated input is never counted as human feedback.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const root=path.resolve(__dirname,'..'),origin='http://127.0.0.1:19681';
const out=path.join(root,'tmp/v1-choice-followup-20261125/browser-'+Date.now());fs.mkdirSync(out,{recursive:true});
const evidence={scope:'Replay browser flow, not live API or human evaluation',checks:[],requests:[],screens:[],errors:[],provider_calls:0};
async function context(browser,width){
 const c=await browser.newContext({viewport:{width,height:width===390?844:1000},serviceWorkers:'block'});
 await c.addInitScript(()=>localStorage.setItem('choice-automation','1'));
 await c.route('**/*',r=>{const u=new URL(r.request().url());if(u.origin===origin){evidence.requests.push({path:u.pathname,method:r.request().method()});return r.continue();}return r.abort();});return c;
}
async function open(page,variant){await page.goto(origin+(variant==='current'?'/current.html':'/?variant='+variant),{waitUntil:'networkidle'});await page.getByRole('button',{name:'제공된 사진 선택'}).waitFor();}
async function chooseSearch(page,variant){
 await page.getByRole('button',{name:'제공된 사진 선택'}).click();
 if(variant==='current')await page.waitForFunction(()=>Object.keys(localStorage).some(k=>k.startsWith('choice-flow-events:')&&JSON.parse(localStorage[k]).some(e=>e.action==='search_waiting_for_submit')));
 else await page.getByRole('button',{name:'선택한 사진 검색'}).waitFor();
 const grid=variant==='current'?'.product-grid .card':'.choice-grid .choice-card';assert.equal(await page.locator(grid).count(),0);
 await page.getByRole('button',{name:'검색',exact:true}).click();await page.locator(grid).first().waitFor();return grid;
}
(async()=>{
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 try{
  let reference;
  for(const width of [1440,390])for(const variant of ['current','a','b']){
   const c=await context(browser,width),page=await c.newPage();page.on('pageerror',e=>evidence.errors.push({variant,width,message:e.message}));
   await open(page,variant);const grid=variant==='current'?'.product-grid .card':'.choice-grid .choice-card';
   assert.equal(await page.locator(grid).count(),0);
   await page.screenshot({path:path.join(out,variant+'-'+width+'-before.png')});
   await chooseSearch(page,variant);
   if(variant==='current')await page.getByRole('button',{name:'유사도순',pressed:true}).waitFor();
   const ids=await page.locator(grid+' img').evaluateAll(es=>es.map(e=>e.src.match(/images\/([^/?]+)/)[1].replace('.image','')));
   if(!reference)reference=ids;assert.deepEqual(ids,reference);assert.equal(ids.length,12);
   const firstClick=await page.evaluate(v=>{const s=JSON.parse(localStorage.getItem('choice-first-use-v2'));return JSON.parse(localStorage.getItem('choice-flow-events:'+s.id+':'+v)).find(e=>e.action==='click');},variant);
   assert.equal(firstClick.detail.label,'제공된 사진 선택');
   await page.screenshot({path:path.join(out,variant+'-'+width+'-results.png')});
   if(variant==='a'){
    await page.locator(grid).nth(0).getByRole('button',{name:'비교 담기'}).click();await page.locator(grid).nth(1).getByRole('button',{name:'비교 담기'}).click();assert.equal(await page.locator('.choice-comparison article').count(),2);
   }
   if(variant==='current'){
    await page.locator(grid).first().getByRole('button',{name:/이 옷으로 코디/}).click();await page.locator('.outfit-grid .card').first().waitFor();
    const old=await page.locator('.budget-summary').allTextContents();
    await page.locator('.outfit-grid .card').first().getByRole('button',{name:'다른 옷으로',exact:true}).click();
    await page.getByRole('button',{name:'이 옷으로 교체',exact:true}).first().click();
    await page.locator('.outfit-grid img[src*="5339819"]').waitFor();assert((await page.locator('.outfit-grid').innerText()).includes('88,200'));
    evidence.screens.push({variant,width,ids,oldBudgetDisplay:old,newBudgetDisplay:await page.locator('.budget-summary').allTextContents(),scope:'Existing UI shows current totals; no added change summary'});
   }else{
    await page.locator('[data-item-id="5339819"]').getByRole('button',{name:'이 바지로 코디 만들기'}).click();
    const old=await page.locator('[data-testid="board-total"]').innerText();
    await page.getByRole('button',{name:'상의 바꾸기',exact:true}).click();await page.getByRole('button',{name:'이 상의로 교체',exact:true}).first().click();
    assert.equal(await page.locator('.choice-board [data-item-id="5339819"]').count(),1);
    const change=await page.locator('.choice-change').innerText();assert(change.includes(old)&&change.includes('합계')&&change.includes('남은 금액'));
    await page.waitForFunction(()=>{const e=document.querySelector('.choice-change');if(!e)return false;const r=e.getBoundingClientRect();return r.top>=-1&&r.top<innerHeight;});
    evidence.screens.push({variant,width,ids,change});
   }
   await page.screenshot({path:path.join(out,variant+'-'+width+'-swapped.png')});
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth),0);
   await page.locator('.review-tools summary').click();
   await page.getByLabel('도움 전 완료').selectOption('일부 완료');await page.getByLabel('막힌 단계·헷갈린 문구').fill('자동 검수 표본: 교체 버튼');
   await page.getByRole('button',{name:'막혔어요 · 안내 요청'}).click();await page.getByLabel('도움 후 완료').selectOption('완료');
   await page.getByLabel('취향 조절 위치 발견').selectOption('혼자 알아챔');await page.getByLabel('저장 완료 인지').selectOption('도움 뒤 알아챔');
   const next=variant==='b'?'a':'b';await page.goto(origin+'/?variant='+next,{waitUntil:'networkidle'});
   const study=await page.evaluate(()=>JSON.parse(localStorage.getItem('choice-first-use-v2')));
   assert.equal(study.firstVariant,variant);assert(study.automation);assert(study.visits.some(x=>x.variant===next));
   evidence.checks.push({variant,width,pass:true,paths:['pre-search empty','photo selection then explicit search','same 12 candidates','fixed pants then top swap','first click and later-view distinction']});
   await c.close();
  }
  // A/B error recovery, missing-top path, and new preference persistence.
  for(const variant of ['a','b']){
   const c=await context(browser,390),p=await c.newPage();await open(p,variant);await chooseSearch(p,variant);
   await p.getByRole('button',{name:'취향 바꾸기',exact:true}).click();await p.locator('.taste-option').nth(1).click();await p.getByRole('button',{name:'저장하고 결과 갱신'}).click();
   await p.locator('.choice-drawer').getByRole('status').filter({hasText:'저장 완료'}).waitFor();await p.getByRole('button',{name:'닫기 ×'}).click();
   await p.getByRole('button',{name:'개인화순',exact:true}).click();await p.getByRole('button',{name:'유사도순',exact:true}).click();assert.equal(await p.evaluate(v=>localStorage.getItem('choice-taste:'+v),variant),'quality');
   await p.getByRole('textbox',{name:'찾고 싶은 옷'}).fill('카키 바지');await p.locator('.choice-sim summary').click();await p.getByRole('button',{name:'사진 한도 오류 표본'}).click();
   assert.equal(await p.locator('.choice-grid .choice-card').count(),0);await p.getByRole('button',{name:'사진 빼고 검색어 입력'}).click();
   assert.equal(await p.getByRole('textbox',{name:'찾고 싶은 옷'}).inputValue(),'카키 바지');assert(await p.getByRole('textbox',{name:'찾고 싶은 옷'}).evaluate(e=>e===document.activeElement));
   await p.getByRole('button',{name:'검색',exact:true}).click();await p.locator('[data-item-id="1734014"]').getByRole('button',{name:'이 바지로 코디 만들기'}).click();
   await p.getByText('지금 바꿀 수 있는 옷은 아우터입니다.',{exact:false}).waitFor();assert.equal(await p.getByRole('button',{name:'상의 바꾸기',exact:true}).count(),0);
   await p.getByRole('button',{name:'아우터 바꾸기',exact:true}).click();await p.getByRole('button',{name:'이 아우터로 교체',exact:true}).first().click();assert((await p.locator('.choice-change').innerText()).includes('아우터 교체 완료'));
   await p.getByRole('button',{name:'원래 세트로 돌아가 다시 비교'}).click();
   await p.getByRole('button',{name:'상의가 있는 조합 보기 · 아우터 제외'}).click();await p.getByRole('button',{name:'상의 바꾸기',exact:true}).click();await p.getByRole('button',{name:'이 상의로 교체',exact:true}).first().click();
   assert.equal(await p.locator('.choice-board [data-item-id="1734014"]').count(),1);await p.screenshot({path:path.join(out,variant+'-390-missing-top-recovered.png')});
   await p.reload({waitUntil:'networkidle'});await p.getByRole('button',{name:'취향 바꾸기',exact:true}).click();assert((await p.locator('.choice-drawer button[aria-pressed=true]').innerText()).includes('품질 중시형'));
   evidence.checks.push({variant,width:390,pass:true,paths:['preference save/restore and sorting preservation','photo failure remove/focus/keyword','missing top outer swap','existing no-outer option gives top swap']});await c.close();
  }
  const c=await context(browser,1440),p=await c.newPage();await p.goto(origin+'/review.html#photo',{waitUntil:'networkidle'});
  assert.equal(await p.locator('.review-outfit').count(),13);assert.equal(await p.locator('.review-top5 article').count(),5);assert.equal(await p.locator('.photo-revealed').count(),0);
  const photos=await p.locator('.review-top5 img').evaluateAll(es=>es.map(e=>e.src.match(/images\/([^/?]+)/)[1].replace('.image','')));assert.notDeepEqual(photos,reference.slice(0,5));
  await p.screenshot({path:path.join(out,'photo-without-rank.png')});
  await p.getByLabel('이 원본과 검색 결과를 이전에 본 적이 있나요?').selectOption('이전에 봄');
  await p.getByLabel('후보 A 색',{exact:true}).fill('자동 검수 입력: 실제 사람 평가 아님');await p.getByLabel('사고 싶은 대체 상품').selectOption('후보 A');await p.getByLabel('사진 선택 이유').fill('자동 검수 입력: 실제 선택 아님');
  await p.getByRole('button',{name:'내 선택 기록 완료'}).click();await p.getByRole('button',{name:'기록 후 실제 순위·기존 관찰 보기'}).click();assert.equal(await p.locator('.photo-revealed').count(),5);
  await p.reload({waitUntil:'networkidle'});assert.equal(await p.getByLabel('사고 싶은 대체 상품').inputValue(),'후보 A');assert.equal(await p.locator('.photo-revealed').count(),5);
  await p.locator('#missing-top').screenshot({path:path.join(out,'missing-top-season-comparison.png')});
  evidence.checks.push({pass:true,paths:['13 preserved wear forms','5 shuffled photo choices before rank','rank revealed only after answer','choice restore tracks prior exposure']});
  assert(evidence.requests.every(r=>r.method==='GET'));assert.equal(evidence.errors.length,0);evidence.pass=true;
 }finally{fs.writeFileSync(path.join(out,'verification.json'),JSON.stringify(evidence,null,2));await browser.close();}
 console.log(JSON.stringify({out,pass:evidence.pass,checks:evidence.checks.length}));
})().catch(e=>{console.error(e);process.exitCode=1;});
