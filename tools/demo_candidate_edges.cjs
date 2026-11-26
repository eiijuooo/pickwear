// Real isolated errors: uncached upload with zero allowance, Redis pause, search stop.
const fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process'),assert=require('node:assert/strict');
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const root=path.resolve(__dirname,'..'),base=path.join(root,'tmp/v1-demo-candidate-20261126'),out=path.join(base,'edge-'+Date.now());fs.mkdirSync(out);
const origin='http://127.0.0.1:19682',stack=JSON.parse(fs.readFileSync(path.join(base,'stack.json'),'utf8'));
const ev={scope:'real isolated HTTP and test-container faults; no manufactured API payloads',responses:[],checks:[]};
const save=()=>fs.writeFileSync(path.join(out,'verification.json'),JSON.stringify(ev,null,2));
function docker(action,role){const row=stack[role];assert(row.name.startsWith('pw-demo-candidate-20261126-'));assert.equal(cp.execFileSync('docker',['inspect',row.name,'--format','{{.Id}}'],{encoding:'utf8'}).trim(),row.id);cp.execFileSync('docker',[action,row.name],{stdio:'pipe',timeout:40000});}
async function shot(page,name){await page.screenshot({path:path.join(out,name+'.png'),fullPage:true});}
(async()=>{
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 const ctx=await browser.newContext({viewport:{width:390,height:844},serviceWorkers:'block'}),page=await ctx.newPage();let paused=false,stopped=false;
 await ctx.route('**/*',r=>new URL(r.request().url()).origin===origin?r.continue():r.abort());
 page.on('response',r=>{const endpoint=new URL(r.url()).pathname;if(endpoint.startsWith('/api/')&&!endpoint.includes('/images'))r.json().then(body=>{ev.responses.push({endpoint,status:r.status(),body});save();}).catch(()=>{});});
 const wait=(endpoint)=>page.waitForResponse(r=>new URL(r.url()).pathname===endpoint,{timeout:25000});
 const query=page.getByLabel('찾고 싶은 옷',{exact:true});
 try{
  await page.goto(origin);await page.locator('.demo-grid .demo-item').first().waitFor();
  let pending=wait('/api/personalized-search');await query.fill('바지 1원 이하');const empty=await(await pending).json();assert.equal(empty.similarity_results.length,0);await page.getByRole('button',{name:'검색어 바꾸기',exact:true}).click();assert(await query.evaluate(el=>document.activeElement===el));await shot(page,'empty');
  pending=wait('/api/personalized-search');await query.fill('카키 바지 주말 산책');const text=await(await pending).json();assert.equal(text.search_mode,'hybrid');assert.equal(text.ai.provider_calls,0);await page.locator('.demo-grid .demo-item').first().waitFor();
  assert((await page.locator('.fallback-line').innerText()).includes('추가 해석 없이'));await page.locator('.conditions summary').click();const conditions=await page.locator('.compact-conditions').innerText();assert(conditions.includes('순위에 반영'));assert(conditions.includes('카키'));await shot(page,'cached-text-conditions');
  ev.checks.push({name:'empty recovery + cached text hybrid and real fallback conditions',pass:true,request_ids:[empty.request_id,text.request_id]});
  await query.fill('');await page.waitForTimeout(650);
  const unknown=path.join(base,'browser-1795690330248/candidate-start-390.png');
  pending=wait('/api/personalized-search');await page.getByLabel('사진 올리기',{exact:true}).setInputFiles(unknown);const fail=await pending;assert.equal(fail.status(),503);const error=await fail.json();assert.equal(error.error,'image_embedding_unavailable');assert.equal(error.ai.provider_calls,0);
  await page.getByRole('button',{name:'사진 빼고 검색어 입력',exact:true}).waitFor();assert((await page.getByRole('alert').innerText()).includes('한도'));assert.equal(await page.locator('.demo-grid .demo-item').count(),0);await shot(page,'photo-limit');
  await query.fill('바지');pending=wait('/api/personalized-search');await page.getByRole('button',{name:'사진 빼고 검색어 입력',exact:true}).click();assert.equal(await query.inputValue(),'바지');assert(await query.evaluate(el=>document.activeElement===el));const keyword=await(await pending).json();assert.equal(keyword.search_mode,'keyword');await page.locator('.demo-grid .demo-item').first().waitFor();
  pending=wait('/api/personalized-search');await page.getByLabel('사진 올리기',{exact:true}).setInputFiles(unknown);const combined=await(await pending).json();assert.equal(combined.search_mode,'keyword');await page.getByText('사진은 이번 결과에 반영되지 않았어요. 검색어로만 찾았어요.',{exact:true}).waitFor();await shot(page,'omitted-photo-keyword');
  pending=wait('/api/personalized-search');await page.getByRole('button',{name:'사진 제거',exact:true}).click();await pending;
  ev.checks.push({name:'uncached photo allowance error → retain keyword/focus → real keyword; omitted image notice visible',pass:true,request_ids:[error.request_id,keyword.request_id,combined.request_id]});
  await page.getByRole('button',{name:'취향 바꾸기',exact:true}).click();const slider=page.locator('.persona-range input').first();docker('pause','redis');paused=true;
  pending=wait('/api/onboarding/select');await slider.focus();await slider.press('End');const failedSave=await pending;assert.equal(failedSave.status(),503);await page.getByText('저장 실패 · 다시 저장해 주세요',{exact:true}).waitFor();await shot(page,'save-failure');docker('unpause','redis');paused=false;
  await page.getByRole('button',{name:'취향 서랍 닫기',exact:true}).click();
  // Existing backend has a five-second reconnect cooldown after a failed batch.
  // Keep the immediate rejected retry as evidence, then wait for actual readiness.
  pending=wait('/api/onboarding/select');await page.getByRole('button',{name:'취향 다시 저장',exact:true}).click();const immediate=await pending;
  ev.immediateRetry={status:immediate.status(),body:await immediate.json()};
  for(let n=0;n<25;n++){const h=await(await page.request.get(origin+'/health')).json();if(h.dependencies?.redis)break;await page.waitForTimeout(300);}
  pending=wait('/api/onboarding/select');await page.getByRole('button',{name:'취향 다시 저장',exact:true}).click();const retry=await(await pending).json();assert(retry.stored);await page.waitForTimeout(800);
  const user=await page.evaluate(()=>localStorage.getItem('customer_user_id')),stored=await(await page.request.get(origin+'/api/features/'+user)).json();await page.reload();await page.locator('.demo-grid .demo-item').first().waitFor();const restored=await(await page.request.get(origin+'/api/features/'+user)).json();assert.deepEqual(restored.features,stored.features);
  ev.checks.push({name:'real Redis pause save 503 → retry → refresh restores confirmed value',pass:true,request_id:retry.request_id});
  docker('stop','search-engine');stopped=true;pending=wait('/api/personalized-search');await query.fill('바지');const searchError=await pending;assert.equal(searchError.status(),503);await page.getByRole('alert').waitFor();assert.equal(await page.locator('.demo-grid .demo-item').count(),0);assert.equal(await page.locator('.loading').count(),0);await shot(page,'search-failure');docker('start','search-engine');stopped=false;
  for(let n=0;n<30;n++){const res=await page.request.get('http://127.0.0.1:20002/health').catch(()=>null);if(res?.ok())break;await page.waitForTimeout(300);}
  pending=wait('/api/personalized-search');await page.getByRole('button',{name:'다시 시도',exact:true}).click();const recovery=await(await pending).json();assert(recovery.similarity_results.length);await page.locator('.demo-grid .demo-item').first().waitFor();await shot(page,'search-recovered');
  ev.checks.push({name:'isolated search offline → no stale cards/loading → retry recovers',pass:true,request_id:recovery.request_id});assert(ev.responses.every(r=>!r.body.ai?.provider_calls));
 }catch(e){ev.error=String(e.stack);await shot(page,'failure').catch(()=>{});process.exitCode=1;}finally{if(paused)docker('unpause','redis');if(stopped)docker('start','search-engine');await browser.close();save();console.log(JSON.stringify({out,checks:ev.checks,error:ev.error}));}
})();
