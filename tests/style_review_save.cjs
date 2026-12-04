// Actual review API in qa=1 only. Never writes human judgments.
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const fs=require('fs'),path=require('path'),assert=require('assert/strict'),crypto=require('crypto');
const ROOT=path.resolve(__dirname,'..'),OUT=path.join(ROOT,'output/style-review-save-20261201');
const BASE='http://127.0.0.1:19700',BEFORE=process.argv.includes('--before');
const IDS=['6064496','865862','5933939','1149329','3487594'];
const humanPath=path.join(ROOT,'output/style-integration-20261130/human-reviews.json');
const sha=p=>crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
fs.mkdirSync(OUT,{recursive:true});
(async()=>{const original=sha(humanPath),b=await chromium.launch({channel:'msedge',headless:true}),checks=[],requests=[];
try{const p=await b.newPage({viewport:{width:390,height:844}});p.on('request',r=>{if(r.method()==='POST'&&r.url().includes('/api/reviews'))requests.push({url:r.url(),body:r.postDataJSON()});});
await p.goto(BASE+'/?qa=1');await p.locator('.card').last().waitFor();await p.locator('#reviewer').fill('automation-save-test');
for(const id of IDS)await p.locator(`[data-card="${id}"] [data-bulk]`).check();
const response=p.waitForResponse(r=>r.url().includes('/api/reviews')&&r.request().method()==='POST');await p.locator('#save').click();const r=await response,v=await r.json();
if(BEFORE){assert.equal(r.status(),400);assert.equal(v.error,'explicit_decisions_required');checks.push({name:'checked-five-ignored-by-save',passed:true,reproduced:true,status:r.status(),body:v});}
else{assert.equal(r.status(),200);assert.equal(v.saved,5);assert.deepEqual(requests[0].body.decisions.map(x=>x.card_id).sort(),[...IDS].sort());
 await p.getByText('5개 판단 저장 완료', {exact:false}).first().waitFor();
 checks.push({name:'checked-five-save-once',passed:true});
 for(const id of IDS)assert((await p.locator(`[data-card="${id}"] .card-save-state`).innerText()).includes('저장 완료'));
 assert.equal(await p.locator('[data-bulk]:checked').count(),0);
 checks.push({name:'per-card-confirmation-no-unselected',passed:true});
}
await p.screenshot({path:path.join(OUT,BEFORE?'before.png':'after.png')});
if(!BEFORE){
 const q=await b.newPage({viewport:{width:1440,height:960}});q.on('dialog',d=>d.accept());
 const sent=[];q.on('request',r=>{if(r.method()==='POST'&&r.url().includes('/api/reviews'))sent.push(r.postDataJSON());});
 await q.goto(BASE+'/?qa=1');await q.locator('.card').last().waitFor();
 await q.locator(`[data-card="${IDS[0]}"] [data-bulk]`).check();await q.locator('#save-bottom').click();
 await q.getByText('검수자 이름/별칭을 입력한 뒤 저장해 주세요.',{exact:true}).first().waitFor();assert.equal(sent.length,0);
 checks.push({name:'reviewer-required-before-submit',passed:true});
 await q.locator('#reviewer').fill('automation-save-test');
 await q.locator(`[data-card="${IDS[1]}"] [data-bulk]`).check();
 await q.route('**/api/reviews?qa=1',route=>route.abort('failed'));
 await q.locator('#save-bottom').click();await q.getByText('저장하지 못했어요.',{exact:false}).first().waitFor();
 assert.equal(await q.locator('[data-bulk]:checked').count(),2);assert.equal(sent.length,1);
 checks.push({name:'transport-failure-retains-two-decisions',passed:true});
 await q.reload();await q.locator('.card').last().waitFor();assert.equal(await q.locator('[data-bulk]:checked').count(),2);
 assert.equal(await q.locator('#reviewer').inputValue(),'automation-save-test');assert.equal(sent.length,1);
 checks.push({name:'unsaved-draft-restores-without-post',passed:true});
 await q.unroute('**/api/reviews?qa=1');const retry=q.waitForResponse(r=>r.url().includes('/api/reviews')&&r.request().method()==='POST');
 await q.locator('#bulk').click();const retried=await retry;assert.equal(retried.status(),200);assert.equal((await retried.json()).saved,2);
 await q.getByText('2개 판단 저장 완료',{exact:false}).first().waitFor();assert.equal(sent.length,2);
 assert.deepEqual(sent[1].decisions.map(x=>x.card_id).sort(),IDS.slice(0,2).sort());
 await q.locator('#save-bottom').click();assert.equal(sent.length,2);
 checks.push({name:'bulk-button-saves-checked-once-no-duplicate',passed:true});
 await q.locator(`[data-card="${IDS[2]}"] [data-decision="correct"]`).click();await q.locator('#save-bottom').click();
 await q.getByText('수정을 선택한 카드에 이유를 한 줄 적어 주세요.',{exact:true}).first().waitFor();assert.equal(sent.length,2);
 checks.push({name:'correction-needs-note',passed:true});
 assert(await q.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 await q.screenshot({path:path.join(OUT,'after-desktop.png')});await q.close();
}
assert.equal(sha(humanPath),original);checks.push({name:'human-record-unchanged',passed:true});
fs.writeFileSync(path.join(OUT,BEFORE?'before.json':'after.json'),JSON.stringify({checks,requests,human_sha256:original,scope:'real qa-only API; source=automation, never human approval'},null,2));
console.log(JSON.stringify(checks));
}finally{await b.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
