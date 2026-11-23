// One actual Railway gateway redeploy; observes the same customer proxy/browser.
const fs = require('node:fs'), path = require('node:path'), crypto = require('node:crypto');
const { execFile } = require('node:child_process'), { promisify } = require('node:util');
const run = promisify(execFile);
const { chromium } = require('../tmp/v1-browser-deps/node_modules/playwright');
const root = path.resolve(__dirname, '..');
const origin = 'https://frontend-production-4a46f225.up.railway.app';
const project = 'd8d49332-064e-44eb-b0e0-92b2710a192c', environment = 'cd8186ce-59e9-483b-a169-979c1b2a0072';
const cli = path.join(root, 'tmp/railway-cli/node_modules/@railway/cli/bin/railway.exe');
const earlier = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
if (!earlier.pass || earlier.origin !== origin) throw Error('Successful actual Railway browser proof required');
const privateValues = Object.fromEntries(fs.readFileSync(path.join(root, 'data/runtime/railway-20261123/.env'), 'utf8').trim().split(/\r?\n/).map(l => { const n=l.indexOf('=');return [l.slice(0,n),l.slice(n+1)]; }));
const out = path.join(root, 'tmp/railway-20261123/recovery-' + Date.now());
fs.mkdirSync(out, { recursive: true });
const evidence = { origin, user: earlier.user, image_id: earlier.anchor, samples: [], checks: [], frontend_restarted: false };
const sha = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const invoke = async args => (await run(cli, args, { cwd: root, encoding: 'utf8', maxBuffer: 4 * 1024 * 1024 })).stdout;
const check = (name, value) => { evidence.checks.push({ name, pass: !!value }); if (!value) throw Error(name); };
let browser;
(async () => {
  browser = await chromium.launch({ executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', headless: true });
  const context = await browser.newContext({ viewport: { width:1600,height:1000 }, httpCredentials: { username:'viewer',password:privateValues.SITE_PASSWORD } });
  const health = () => context.request.get(origin + '/health', { timeout: 5000 });
  const getFeatures = () => context.request.get(origin + '/api/features/' + evidence.user).then(r => r.json());
  const getImage = async size => {
    const r=await context.request.get(origin + '/api/images/' + evidence.image_id + '?size=' + size);
    check('image ' + size + ' HTTP200',r.status()===200);
    return sha(await r.body());
  };
  evidence.before_features = await getFeatures();
  evidence.before_images = { original:await getImage('original'),thumb:await getImage('thumb') };
  await context.addInitScript(user => localStorage.setItem('customer_user_id',user),evidence.user);
  const page = await context.newPage();
  await page.goto(origin, { waitUntil:'domcontentloaded' });
  await page.locator('.product-grid .card').first().waitFor();
  evidence.dns_before = await invoke(['ssh','--service','frontend','--project',project,'--environment',environment,'--','nslookup','api-gateway.railway.internal']);
  evidence.started_at = new Date().toISOString();
  const start = Date.now();
  evidence.redeploy = JSON.parse(await invoke(['redeploy','--service','api-gateway','--yes','--json']));
  const target = evidence.redeploy.deploymentId || evidence.redeploy.id;
  let consecutive=0, latestStatus, lastStatusCheck=0;
  while (Date.now()-start < 240000) {
    const row={at:new Date().toISOString(),elapsed_ms:Date.now()-start};
    try { const r=await health();row.http=r.status();const body=await r.json();row.status=body.status;row.dependencies=body.dependencies;row.request_id=body.request_id; }
    catch(error) {row.error=error.name;}
    if(Date.now()-lastStatusCheck>7000){
      const deployments=JSON.parse(await invoke(['deployment','list','--service','api-gateway','--limit','2','--json']));
      latestStatus=deployments.find(x=>x.id===target)?.status;lastStatusCheck=Date.now();
    }
    row.deployment_status=latestStatus;evidence.samples.push(row);
    if(latestStatus==='SUCCESS' && row.http===200 && row.status==='ok') consecutive++; else consecutive=0;
    if(consecutive>=3) break;
    await page.waitForTimeout(2000);
  }
  check('new gateway deployment automatically recovers',consecutive>=3);
  evidence.dns_after=await invoke(['ssh','--service','frontend','--project',project,'--environment',environment,'--','nslookup','api-gateway.railway.internal']);
  evidence.after_features=await getFeatures();
  check('saved user state survives gateway redeploy',JSON.stringify(evidence.before_features.features)===JSON.stringify(evidence.after_features.features));
  evidence.after_images={original:await getImage('original'),thumb:await getImage('thumb')};
  check('original and thumb bytes preserved',JSON.stringify(evidence.before_images)===JSON.stringify(evidence.after_images));
  const pending=page.waitForResponse(r=>new URL(r.url()).pathname==='/api/personalized-search' && r.request().method()==='POST');
  await page.getByRole('textbox',{name:'찾고 싶은 옷'}).fill('바지');
  const r=await pending,b=await r.json();
  check('same open page POST search after redeploy',r.status()===200 && b.personalized_results?.length>0);
  evidence.search_request_id=b.request_id;
  await page.locator('.taste').click();
  evidence.restored_ratios=await page.locator('.persona-range input').evaluateAll(nodes=>nodes.map(n=>Number(n.value)));
  check('same browser still displays saved ratios',JSON.stringify(evidence.restored_ratios)===JSON.stringify(earlier.checks.find(x=>x.name==='refresh restores last ratios').details));
  await page.screenshot({path:path.join(out,'after-gateway-redeploy.png'),fullPage:true});
  evidence.pass=true;
})().catch(error=>{evidence.error=String(error.stack);process.exitCode=1;})
  .finally(async()=>{if(browser)await browser.close();fs.writeFileSync(path.join(out,'verification.json'),JSON.stringify(evidence,null,2));console.log(JSON.stringify({evidence:out,pass:evidence.pass||false,error:evidence.error}));});
