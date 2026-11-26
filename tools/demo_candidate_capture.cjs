const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('../tmp/v1-browser-deps/node_modules/playwright');
const root=path.resolve(__dirname,'..'),out=path.join(root,'tmp/v1-demo-candidate-20261126/capture-'+Date.now());fs.mkdirSync(out);
const origin='http://127.0.0.1:19682';
(async()=>{const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});const checks=[];
 try{for(const width of [1440,390]){
  const context=await browser.newContext({viewport:{width,height:width===390?844:1000},serviceWorkers:'block'});
  await context.route('**/*',r=>new URL(r.request().url()).origin===origin?r.continue():r.abort());
  const page=await context.newPage();await page.goto(origin+'/current-board.html');await page.locator('.outfit-grid .card').first().waitFor();
  await page.locator('img').evaluateAll(imgs=>imgs.forEach(i=>i.loading='eager'));await page.waitForFunction(()=>Array.from(document.images).every(i=>i.complete));
  assert.equal(await page.locator('.placeholder').count(),0);assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await page.screenshot({path:path.join(out,`current-same-board-${width}.png`),fullPage:true});checks.push({width,scope:'frozen actual response in original Board, not new API execution',sum:await page.locator('.budget-heading').innerText()});
  await page.goto(origin);await page.locator('.demo-grid .demo-item').first().waitFor();await page.getByRole('button',{name:'＋ 사진 추가',exact:true}).waitFor();
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));await page.screenshot({path:path.join(out,`candidate-start-final-${width}.png`)});
  await context.close();
 }}finally{await browser.close();fs.writeFileSync(path.join(out,'verification.json'),JSON.stringify(checks,null,2));console.log(JSON.stringify({out,checks}));}})().catch(e=>{console.log(String(e));process.exitCode=1;});
