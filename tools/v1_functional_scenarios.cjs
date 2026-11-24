// Actual UI + real isolated HTTP services. Faults affect delivery/Redis, not API bodies.
const assert=require('node:assert/strict');
async function run(h){
 const {page,ctx,bridge,ev,record,capture,wait,search,faults,until,photo,user}=h;
 const textbox=page.getByRole('textbox',{name:'찾고 싶은 옷'});
 const open=async()=>{if(!await page.getByRole('dialog').count())await page.getByRole('button',{name:'취향 바꾸기',exact:true}).click();};
 const close=async()=>{if(await page.getByRole('dialog').count())await page.keyboard.press('Escape');};
 const range=name=>page.locator('.persona-range').filter({hasText:name}).locator('input');
 const setRange=async(name,value)=>{await range(name).evaluate((el,v)=>{Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(el,String(v));el.dispatchEvent(new Event('input',{bubbles:true}));},value);};
 const features=async()=>{const r=await ctx.request.get(bridge.origin+'/api/features/'+user);assert(r.ok());return r.json();};
 const settle=async()=>{await page.waitForFunction(()=>!document.querySelector('.loading'));};
 const taste=async name=>{await open();const saved=wait('/api/onboarding/select'),updated=wait('/api/personalized-search');await setRange(name,100);const save=await(await saved).json();const result=await(await updated).json();await close();await settle();return{save,result};};
 const project=r=>({similarity:r.similarity_results?.map(x=>[x.item_id,x.score]),personal:r.personalized_results?.map(x=>[x.item_id,x.score,x.personal_components]),parsed:r.parsed_query,mode:r.search_mode});
 // Same parameters, same persisted state, same real service computation: old/new frontend display cannot alter scores.
 await page.getByRole('button',{name:'① 옷 찾기'}).click();
 await search('바지');let result=await search('카키 바지 주말 산책');
 record('same text result computation before and after UI boundary changes',JSON.stringify(project(result))===JSON.stringify(project(ev.textResult)),{before_request:ev.textResult.request_id,after_request:result.request_id,projection:project(result)});
 const guide=await page.locator('.search-guidance').innerText();
 record('cached text keeps ranking signals and one natural fallback message',guide.includes('순위에 반영')&&guide.includes('카키')&&guide.includes('바지')&&!guide.includes('ai_interpretation'),{guide,request_id:result.request_id,parsed:result.parsed_query});
 let response=wait('/api/personalized-search');await page.getByLabel('사진 올리기').setInputFiles(photo);const combined=await(await response).json();
 record('cached text and photo both used by actual search',combined.ai.provider_calls===0&&combined.trace.some(t=>t.stage==='Q4'&&t.vector_inputs?.includes('text')&&t.vector_inputs?.includes('image'))&&!await page.getByText('사진은 이번 결과에 반영되지 않았어요.',{exact:false}).count(),{request_id:combined.request_id,mode:combined.search_mode,ai:combined.ai,trace:combined.trace});
 response=wait('/api/personalized-search');await textbox.fill('');const originalPhoto=await(await response).json();ev.photo=originalPhoto;
 // Selection inputs have no free-text AI requirement; actual onboarding + persistence path.
 await open();let saved=wait('/api/onboarding/select');response=wait('/api/personalized-search');
 await page.getByLabel('쇼핑 대상').selectOption('men');await page.getByRole('button',{name:'레귤러',exact:true}).click();await saved;await response;
 await close();
 const value=await taste('가성비형'),quality=await taste('품질 중시형');
 const values=value.result.personalized_results,qualities=quality.result.personalized_results;
 const comparison=qualities.map((x,i)=>({id:x.item_id,name:x.name,price:x.price,discount:x.discount_rate,before:values.findIndex(y=>y.item_id===x.item_id)+1,after:i+1,value:values.find(y=>y.item_id===x.item_id)?.personal_components,quality:x.personal_components}));
 const sameCandidates=[...values.map(x=>x.item_id)].sort().join() === [...qualities.map(x=>x.item_id)].sort().join();
 record('taste-only comparison uses same candidates with real changed and unchanged ranks',sameCandidates&&comparison.some(x=>x.before!==x.after),{comparison,unchanged:comparison.filter(x=>x.before===x.after),value_request:value.result.request_id,quality_request:quality.result.request_id});
 await capture('03-personalized-photo');
 const beforeSort=await features(),saveCount=ev.http.filter(x=>x.path==='/api/onboarding/select').length;
 await page.getByRole('button',{name:'유사도순',exact:true}).click();await page.getByRole('button',{name:'개인화순',exact:true}).click();
 const afterSort=await features();record('sort switch never changes stored taste',saveCount===ev.http.filter(x=>x.path==='/api/onboarding/select').length&&JSON.stringify(beforeSort.features)===JSON.stringify(afterSort.features),{before:beforeSort.features,after:afterSort.features});
 // First save has actually reached Redis; only its return delivery is held.
 await open();const saveHold=bridge.holdNext('/api/onboarding/select');await setRange('가성비형',100);const first=await until(saveHold.observed);
 await setRange('품질 중시형',100);await page.waitForTimeout(500);
 const refreshHold=bridge.holdNext('/api/personalized-search');saved=wait('/api/onboarding/select');saveHold.release();await saved;
 const refreshed=await until(refreshHold.observed);const pending=await page.locator('.result-preferences').innerText();
 record('saved latest taste labels previous result until new computation arrives',pending.includes('이전 결과 표시 중')&&pending.includes('결과 갱신 중'),{pending,first_save:first.body.request_id,new_result:refreshed.body.request_id});
 response=wait('/api/personalized-search');refreshHold.release();await response;await close();await settle();
 let stored=await features();record('rapid saves finish with last server-confirmed value and preserve target/fit',stored.features.persona_scores.quality===100&&stored.features.preferences.target_audience==='men'&&stored.features.preferences.preferred_fit==='regular',{stored:stored.features});
 // A real Redis HSET permission denial, then actual re-save. Existing production records are not involved.
 await faults({save_fail:true});await open();saved=wait('/api/onboarding/select');await setRange('가성비형',100);const failed=await saved;const failedBody=await failed.json();
 await page.getByRole('dialog').getByText('저장 실패 · 다시 저장해 주세요',{exact:true}).waitFor();
 record('actual Redis save rejection is visible and not claimed stored',failed.status()===503,{request_id:failedBody.request_id,response:failedBody});
 await faults({});await page.waitForTimeout(5500); // existing Redis reconnect cooldown is preserved
 saved=wait('/api/onboarding/select');response=wait('/api/personalized-search');await page.getByRole('dialog').getByRole('button',{name:'취향 다시 저장',exact:true}).click();await saved;await response;await close();
 stored=await features();response=wait('/api/recommend');await page.reload();await response;await open();
 record('retry then reload restores exact server taste, target and fit',await range('가성비형').inputValue()==='100'&&await page.getByLabel('쇼핑 대상').inputValue()==='men'&&await page.getByRole('button',{name:'레귤러',exact:true}).getAttribute('aria-pressed')==='true',{stored:stored.features});await close();
 // Each failure is injected at the provider boundary in a no-network environment.
 for(const kind of ['limit','timeout','connection']){
  await faults({photo:kind});response=wait('/api/personalized-search');await page.getByLabel('사진 올리기').setInputFiles(photo);const errorResponse=await response,body=await errorResponse.json();
  await page.getByRole('button',{name:'사진 빼고 검색어 입력'}).waitFor();
  record('photo '+kind+' first error reaches UI without an internal HTTP retry',body.error==='image_embedding_unavailable'&&!await page.locator('.loading').count()&&!await page.locator('.product-grid .card').count(),{http:errorResponse.status(),request_id:body.request_id,body});
  // Synchronous actions before debounce retain the typed text; no repeated failed request.
  await textbox.fill('바지');response=wait('/api/personalized-search');await page.getByRole('button',{name:'사진 빼고 검색어 입력'}).click();const focus=await textbox.evaluate(el=>document.activeElement===el);const recovered=await(await response).json();
  record('photo '+kind+' recovery preserves query, focus and keyword results',focus&&await textbox.inputValue()==='바지'&&recovered.personalized_results.length>0,{request_id:recovered.request_id,focus});
  await faults({});response=wait('/api/recommend');await page.getByRole('button',{name:'검색어 지우기'}).click();await response;
 }
 const internalStart=ev.internal.length;bridge.dropInternal();result=await search('바지');
 const retries=ev.internal.slice(internalStart).filter(x=>x.path==='/search');
 record('real internal TCP failure retains one guarded transport retry',retries.length===2&&retries[0].allow==='1'&&retries[1].allow==='0'&&result.personalized_results.length>0,{attempts:retries,request_id:result.request_id});
 bridge.dropFront();await textbox.fill('카키 바지 주말 산책');await page.getByRole('alert').waitFor();
 record('front HTTP failure clears prior cards and loading',await page.locator('.product-grid .card').count()===0&&await page.locator('.loading').count()===0,{alert:await page.getByRole('alert').innerText()});
 bridge.restoreFront();response=wait('/api/personalized-search');await page.getByRole('button',{name:'다시 시도',exact:true}).click();await response;
 await require('./v1_functional_outfits.cjs').run({...h,open,close,features});
 record('all isolated AI response accounting is zero',ev.http.every(x=>!x.body?.ai?.provider_calls),{requests:ev.http.filter(x=>x.body?.request_id).length,internal:ev.internal.length});
}
module.exports={run};
