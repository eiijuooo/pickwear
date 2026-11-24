// Only the remaining general-outfit boundary and exact old/new UI comparison.
const path=require('node:path');
async function run({page,ctx,bridge,ev,record,capture,wait,search,user}){
 let response;
 if(ev.mode!=='general-only'){
 const fresh=await search('카키 바지 주말 산책');
 const beforeState=await(await ctx.request.get(bridge.origin+'/api/features/'+user)).json();
 bridge.setDist(path.resolve(__dirname,'../tmp/railway-guidance-release-20261124/dist'));
 response=wait('/api/recommend');await page.reload();await response;const old=await search('카키 바지 주말 산책');
 const afterState=await(await ctx.request.get(bridge.origin+'/api/features/'+user)).json();
 const signature=r=>JSON.stringify({similar:r.similarity_results,personal:r.personalized_results,parsed:r.parsed_query,mode:r.search_mode});
 record('exact same user and cached text has identical old/new frontend candidate order and all score fields',signature(fresh)===signature(old)&&JSON.stringify(beforeState.features)===JSON.stringify(afterState.features),{user,new_request:fresh.request_id,old_request:old.request_id,features:beforeState.features,inputs:ev.http.filter(r=>r.path==='/api/personalized-search').map(r=>r.input),note:'Same corrected backend; original deployed bundle vs candidate UI. Backend score semantics also covered by Redis snapshot regression.'});
 bridge.setDist(path.resolve(__dirname,'../tmp/v1-functional-review-20261124/dist'));
 response=wait('/api/recommend');await page.reload();await response;
 }
 response=wait('/api/budget-set');await page.getByRole('button',{name:'옷을 고르지 않고 코디 추천받기 →'}).click();let board=await(await response).json();
 response=wait('/api/budget-set');await page.getByLabel('예산 원').fill('1');const emptyResponse=await response,empty=await emptyResponse.json();
 await page.getByRole('alert').waitFor();
 record('general outfit handles insufficient budget without stale sets',emptyResponse.status()===400&&empty.error==='예산 내 추천 가능한 상품이 부족합니다'&&await page.locator('.outfit-grid .card').count()===0,{request_id:empty.request_id,status:emptyResponse.status(),copy:await page.getByRole('alert').innerText()});
 response=wait('/api/budget-set');await page.getByLabel('예산 원').fill('200000');board=await(await response).json();
 record('general outfit restores budget and server totals',board.sets.length>1&&board.sets.every(rows=>rows.reduce((sum,x)=>sum+x.price,0)===rows[0].set_total_price),{request_id:board.request_id,totals:board.sets.map(rows=>rows[0].set_total_price)});
 response=wait('/api/outfit/swap');await page.locator('.outfit-grid').getByRole('button',{name:'다른 옷으로',exact:true}).first().click();await response;
 await page.locator('.set-tabs button').nth(1).click();record('general set switch drops previous alternatives',await page.locator('.alternative-grid .card').count()===0,{selected:2});
 response=wait('/api/outfit/swap');await page.locator('.outfit-grid').getByRole('button',{name:'다른 옷으로',exact:true}).first().click();const swap=await(await response).json();
 const replacement=swap.alternatives[0];await page.locator('.alternative-grid').getByRole('button',{name:'이 옷으로 교체',exact:true}).first().click();
 const total=board.sets[1].reduce((sum,x)=>sum+(x.slot===swap.swap_slot?replacement.price:x.price),0);
 record('general selected set replacement uses its own total',replacement.set_total_price===total&&(await page.locator('.budget-summary').innerText()).includes(total.toLocaleString('ko-KR')+'원'),{request_id:swap.request_id,total});await capture('general-outfit');
}
module.exports={run};
