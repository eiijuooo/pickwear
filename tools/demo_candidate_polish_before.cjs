// Baseline observations only: existing candidate and isolated API; no provider access.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const root=path.resolve(__dirname,'..'),out=path.join(root,'tmp/v1-demo-polish-20261126/before-'+Date.now());fs.mkdirSync(out,{recursive:true});
const origin='http://127.0.0.1:19682',photo=path.join(root,'output/railway-demo-20261204/테스트 바지.png');
const evidence={scope:'real isolated API, baseline candidate',responses:[],checks:[],screens:[]};
(async()=>{const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
try{const context=await browser.newContext({viewport:{width:390,height:844}});await context.route('**/*',r=>new URL(r.request().url()).origin===origin?r.continue():r.abort());const page=await context.newPage();
page.on('response',r=>{if(new URL(r.url()).pathname.startsWith('/api/')&&!r.url().includes('/images/'))r.json().then(body=>evidence.responses.push({url:new URL(r.url()).pathname,status:r.status(),body})).catch(()=>{});});
await page.goto(origin);await page.locator('.demo-grid>.demo-item').first().waitFor();await page.screenshot({path:path.join(out,'before-start-390.png'),fullPage:true});
const result=page.waitForResponse(r=>r.url().endsWith('/api/personalized-search'));
await page.getByLabel('사진 올리기',{exact:true}).setInputFiles(photo);const body=await(await result).json();assert.equal(body.ai.provider_calls,0);
await page.getByRole('button',{name:'유사도순',exact:true}).click();
for(const width of [390,1440]){await page.setViewportSize({width,height:width===390?844:1000});await page.evaluate(()=>scrollTo(0,0));await page.locator('img').evaluateAll(imgs=>imgs.forEach(i=>i.loading='eager'));await page.waitForFunction(()=>Array.from(document.images).every(i=>i.complete));await page.screenshot({path:path.join(out,'before-photo-'+width+'.png'),fullPage:true});evidence.screens.push({width,firstCard:await page.locator('.demo-grid>.demo-item').first().boundingBox(),headings:await page.locator('h1,h2').allTextContents(),preferences:await page.locator('.result-preferences').innerText()});}
await page.setViewportSize({width:390,height:844});await page.getByRole('button',{name:'두 상품 비교',exact:true}).click();
await page.getByRole('button',{name:'비교에 담기',exact:true}).nth(0).click();await page.getByRole('button',{name:'비교에 담기',exact:true}).nth(0).click();
evidence.compare={selected:await page.locator('.compare-grid h3').allTextContents(),removeInsidePanel:await page.locator('.compare-panel').getByRole('button',{name:/빼기|해제/}).count()};
await page.screenshot({path:path.join(out,'before-compare-390.png'),fullPage:true});
await page.getByRole('button',{name:'비교 닫기',exact:true}).click();await page.getByRole('button',{name:'개인화순',exact:true}).click();await page.getByRole('button',{name:/두 상품 비교/}).click();
assert.deepEqual(await page.locator('.compare-grid h3').allTextContents(),evidence.compare.selected);evidence.checks.push('close/reopen/order preserves chosen IDs');
evidence.noAnchorAction=await page.getByRole('button',{name:/옷을 고르지 않고/}).count();evidence.photo=body;
await context.close();}finally{await browser.close();fs.writeFileSync(path.join(out,'verification.json'),JSON.stringify(evidence,null,2));console.log(JSON.stringify({out,checks:evidence.checks,compare:evidence.compare,noAnchorAction:evidence.noAnchorAction}));}})().catch(e=>{console.error(e);process.exitCode=1;});
