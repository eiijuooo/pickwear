// Real isolated API traffic. No response fixtures and no external provider access.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const root=path.resolve(__dirname,'..'),base=path.join(root,'tmp/v1-demo-candidate-20261126');
const out=path.join(base,'browser-'+Date.now());fs.mkdirSync(out);
const origin='http://127.0.0.1:19682',photo=path.join(root,'output/railway-demo-20261204/테스트 바지.png');
const ev={scope:'real isolated frontend/gateway/search/rec/Redis/MinIO',human_evaluators:0,responses:[],checks:[],views:{}};
const save=()=>fs.writeFileSync(path.join(out,'verification.json'),JSON.stringify(ev,null,2));
function normalize(body){return ['similarity_results','personalized_results'].map(k=>body[k].map(r=>({id:r.item_id,price:r.price,score:r.score,combined:r.combined_score,personal:r.personal_score})));}
async function screen(page,name){
 await page.locator('img').evaluateAll(imgs=>imgs.forEach(i=>i.loading='eager'));
 await page.waitForFunction(()=>Array.from(document.images).every(i=>i.complete),{timeout:10000});
 await page.screenshot({path:path.join(out,name+'.png'),fullPage:true});
 await page.screenshot({path:path.join(out,name+'-viewport.png')});
 ev.imageChecks??=[];ev.imageChecks.push({name,placeholders:await page.locator('.placeholder').count(),broken:await page.locator('img').evaluateAll(imgs=>imgs.filter(i=>!i.naturalWidth).map(i=>i.getAttribute('src')))});
}
async function run(browser,view){
 const ctx=await browser.newContext({viewport:{width:1440,height:1000},serviceWorkers:'block'}),page=await ctx.newPage();
 await ctx.route('**/*',r=>new URL(r.request().url()).origin===origin?r.continue():r.abort());
 page.on('response',r=>{const endpoint=new URL(r.url()).pathname;if(endpoint.startsWith('/api/')&&!endpoint.includes('/images/'))r.json().then(body=>{ev.responses.push({view,endpoint,status:r.status(),body});save();}).catch(()=>{});});
 const wait=(endpoint)=>page.waitForResponse(r=>new URL(r.url()).pathname===endpoint,{timeout:30000});
 const cardSelector=view==='current'?'.product-grid .card':'.demo-grid .demo-item';
 try{
  await page.goto(origin+(view==='current'?'/?view=current':'/'));await page.locator(cardSelector).first().waitFor();
  const user=await page.evaluate(()=>localStorage.getItem('customer_user_id'));
  await screen(page,view+'-start-1440');await page.setViewportSize({width:390,height:844});await screen(page,view+'-start-390');
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));await page.setViewportSize({width:1440,height:1000});
  let pending=wait('/api/personalized-search');await page.getByLabel('사진 올리기',{exact:true}).setInputFiles(photo);const search=await(await pending).json();
  await page.locator(cardSelector).first().waitFor();assert.equal(search.search_mode,'vector');assert.equal(search.ai.provider_calls,0);
  assert(search.ai.records.some(t=>t.point==='A3'&&t.status==='cache'));assert.equal(search.similarity_results.length,12);
  await page.getByRole('button',{name:'유사도순',exact:true}).click();
  ev.views[view]={user,photo:search,normalized:normalize(search),firstCard:await page.locator(cardSelector).first().boundingBox()};
  await screen(page,view+'-photo-1440');await page.setViewportSize({width:390,height:844});await page.evaluate(()=>scrollTo(0,0));
  ev.views[view].firstCard390=await page.locator(cardSelector).first().boundingBox();await screen(page,view+'-photo-390');
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));await page.setViewportSize({width:1440,height:1000});
  if(view==='current'){ev.checks.push({name:'current actual photo result and 390 layout',pass:true});return;}
  assert.equal(await page.locator('.compare-panel').count(),0);await page.getByRole('button',{name:'두 상품 비교',exact:true}).click();
  await page.getByRole('button',{name:'비교에 담기',exact:true}).nth(0).click();await page.getByRole('button',{name:'비교에 담기',exact:true}).nth(0).click();
  assert.equal(await page.locator('.compare-grid article').count(),2);await screen(page,'candidate-compare');await page.getByRole('button',{name:'비교 닫기',exact:true}).click();
  await page.getByRole('button',{name:'취향 바꾸기',exact:true}).click();
  const registry=ev.responses.filter(r=>r.view===view&&r.endpoint==='/api/personas').at(-1).body;
  const value=registry.personas.find(p=>p.key==='value');assert(value);
  const range=page.locator('.persona-range').filter({hasText:value.name}).locator('input');
  pending=wait('/api/onboarding/select');await range.focus();await range.press('End');const stored=await(await pending).json();assert(stored.stored);
  await page.locator('.save-status').filter({hasText:'저장 완료'}).first().waitFor();await page.getByRole('button',{name:'취향 서랍 닫기',exact:true}).click();
  await page.waitForTimeout(750);await page.locator(cardSelector).first().waitFor();
  const personalized=ev.responses.filter(r=>r.view===view&&r.endpoint==='/api/personalized-search').at(-1).body;
  assert.deepEqual(personalized.similarity_results.map(r=>r.item_id),search.similarity_results.map(r=>r.item_id));
  await page.getByRole('button',{name:'개인화순',exact:true}).click();ev.views[view].saved=stored;ev.views[view].personalized=personalized;
  const before=await page.request.get(origin+'/api/features/'+encodeURIComponent(user));const confirmed=await before.json();
  await page.getByRole('button',{name:'유사도순',exact:true}).click();const after=await(await page.request.get(origin+'/api/features/'+encodeURIComponent(user))).json();assert.deepEqual(after.features,confirmed.features);
  await page.reload();await page.locator(cardSelector).first().waitFor();const restored=await(await page.request.get(origin+'/api/features/'+encodeURIComponent(user))).json();assert.deepEqual(restored.features,confirmed.features);
  await page.getByRole('button',{name:'취향 바꾸기',exact:true}).click();assert.equal(await page.locator('.persona-range').filter({hasText:value.name}).locator('input').inputValue(),'100');await page.getByRole('button',{name:'취향 서랍 닫기',exact:true}).click();
  pending=wait('/api/personalized-search');await page.getByLabel('사진 올리기',{exact:true}).setInputFiles(photo);await pending;await page.locator('[data-item-id="5339819"]').first().waitFor();
  pending=wait('/api/budget-set');await page.locator('.demo-grid>[data-item-id="5339819"]').getByRole('button',{name:'이 옷으로 코디 →',exact:true}).click();const board=await(await pending).json();
  await page.locator('.demo-outfit-grid .demo-item').first().waitFor();assert(board.sets.length);const rows=board.sets[0];assert(rows.some(r=>r.item_id==='5339819'&&r.locked));assert.equal(rows.reduce((n,r)=>n+r.price,0),rows[0].set_total_price);
  await screen(page,'candidate-board-1440');await page.setViewportSize({width:390,height:844});await screen(page,'candidate-board-390');assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  pending=wait('/api/outfit/swap');await page.getByRole('button',{name:'상의 바꾸기',exact:true}).click();const swap=await(await pending).json();assert(swap.alternatives.length);
  const selected=swap.alternatives[0],total=rows.filter(r=>r.slot!=='top').reduce((n,r)=>n+r.price,0)+selected.price;assert.equal(total,selected.set_total_price);
  await page.locator('.swap-alternatives [data-item-id="'+selected.item_id+'"]').getByRole('button',{name:'이 옷으로 교체',exact:true}).click();
  await page.locator('.swap-feedback').waitFor();assert((await page.locator('.swap-feedback').innerText()).includes(total.toLocaleString('ko-KR')+'원'));assert.equal(await page.locator('.demo-outfit-grid [data-item-id="5339819"]').count(),1);
  await screen(page,'candidate-swap-390');await page.setViewportSize({width:1440,height:1000});await screen(page,'candidate-swap-1440');
  ev.views[view].board=board;ev.views[view].swap=swap;ev.views[view].applied=selected;
  ev.checks.push({name:'fresh actual photo → compare → taste save → reload → fixed outfit → top swap',pass:true,anchor:'5339819',old_total:rows[0].set_total_price,new_total:total,delta:selected.delta_price});
 }catch(e){await screen(page,view+'-failure').catch(()=>{});throw e;}finally{await ctx.close();}
}
(async()=>{const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});try{await run(browser,'current');await run(browser,'candidate');assert.deepEqual(ev.views.current.normalized,ev.views.candidate.normalized);ev.checks.push({name:'same input/default preferences/catalog: current and candidate exact IDs/prices/scores',pass:true});assert(ev.responses.every(r=>!r.body.ai?.provider_calls));}finally{await browser.close();}})().catch(e=>{ev.error=String(e.stack);process.exitCode=1;}).finally(()=>{save();console.log(JSON.stringify({out,checks:ev.checks,error:ev.error}));});
