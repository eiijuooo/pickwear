// Real HTTPS browser E2E against the new Railway environment; no response replay.
const fs = require('node:fs'), path = require('node:path'), assert = require('node:assert/strict');
const { chromium } = require('../tmp/v1-browser-deps/node_modules/playwright');
const root = path.resolve(__dirname, '..');
const base = process.env.RAILWAY_DEMO_URL;
if (!base || !base.startsWith('https://')) throw new Error('Explicit Railway HTTPS URL required');
const origin = new URL(base).origin;
if (!new URL(base).hostname.endsWith('.up.railway.app')) throw new Error('Unexpected external test target');
const values = Object.fromEntries(fs.readFileSync(path.join(root, 'data/runtime/railway-20261123/.env'), 'utf8')
  .trim().split(/\r?\n/).map(row => { const i = row.indexOf('='); return [row.slice(0, i), row.slice(i + 1)]; }));
const out = path.join(root, 'tmp/railway-20261123/browser-' + Date.now());
fs.mkdirSync(out, { recursive: true });
const evidence = { scope: 'real HTTPS + new browser context + Railway backend/Redis', origin,
  user: 'railway-browser-' + Date.now(), checks: [], requests: [], errors: [] };
const check = (name, value, details) => { evidence.checks.push({ name, pass: !!value, details }); assert.ok(value, name); };
let browser;
(async () => {
  browser = await chromium.launch({ executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', headless: true });
  evidence.browser = browser.version();
  const anonymous = await browser.newContext();
  check('unauthenticated page denied', (await anonymous.request.get(origin)).status() === 401);
  check('unauthenticated API denied', (await anonymous.request.get(origin + '/api/personas')).status() === 401);
  await anonymous.close();
  const context = await browser.newContext({ viewport: { width: 1600, height: 1000 }, deviceScaleFactor: 1,
    serviceWorkers: 'block', httpCredentials: { username: 'viewer', password: values.SITE_PASSWORD } });
  const health = await context.request.get(origin + '/health').then(r => r.json());
  evidence.health = health;
  check('correct catalog', health.catalog_version === 'v20261119-2200');
  check('AI OFF before interaction', health.ai_configuration?.ai_disabled === true);
  check('customer admin blocked', (await context.request.get(origin + '/api/admin/stats')).status() === 404);
  await context.addInitScript(user => localStorage.setItem('customer_user_id', user), evidence.user);
  const page = await context.newPage();
  page.on('pageerror', error => evidence.errors.push(error.message));
  const bodies = {};
  page.on('response', async response => {
    const url = new URL(response.url());
    if (url.origin !== origin || !url.pathname.startsWith('/api/') || url.pathname.startsWith('/api/images/')) return;
    const row = { path: url.pathname, status: response.status(), at: Date.now() };
    try { const body = await response.json(); bodies[url.pathname] = body;
      Object.assign(row, { request_id: body.request_id, catalog_version: body.catalog_version, ai_calls: body.ai_calls, trace: body.trace });
    } catch (_) {}
    evidence.requests.push(row);
  });
  const api = suffix => page.waitForResponse(r => new URL(r.url()).pathname === suffix && r.request().method() !== 'OPTIONS', { timeout: 30000 });
  const displayedIds = () => page.locator('.product-grid .card img').evaluateAll(nodes => nodes.map(img =>
    decodeURIComponent(new URL(img.src).pathname.split('/').pop())));
  await page.goto(origin, { waitUntil: 'domcontentloaded' });
  await page.locator('.product-grid .card').first().waitFor();
  await page.waitForFunction(() => [...document.querySelectorAll('.product-grid img')].some(img => img.complete && img.naturalWidth > 0));
  check('real product image decoded', await page.locator('.product-grid img').first().evaluate(img => img.naturalWidth > 0));
  await page.screenshot({ path: path.join(out, '01-find.png'), fullPage: true });

  await page.locator('.taste').click();
  let pending = api('/api/onboarding');
  await page.getByLabel('쇼핑 대상').selectOption('men'); await pending;
  pending = api('/api/onboarding');
  await page.getByRole('button', { name: '레귤러', exact: true }).click(); await pending;
  await page.waitForTimeout(800);
  const slider = page.locator('.persona-range input').first();
  pending = api('/api/onboarding/select');
  await slider.focus(); await page.keyboard.press('ArrowRight'); await page.keyboard.press('ArrowRight');
  const finalRatios = await page.locator('.persona-range input').evaluateAll(nodes => nodes.map(n => Number(n.value)));
  const savedResponse = await pending; check('real preference save HTTP200', savedResponse.status() === 200);
  await page.waitForTimeout(800);
  const features = await context.request.get(origin + '/api/features/' + evidence.user).then(r => r.json());
  evidence.saved_features = features;
  check('target and fit preserved', features.features.preferences.target_audience === 'men' && features.features.preferences.preferred_fit === 'regular');
  await page.reload(); await page.locator('.product-grid .card').first().waitFor(); await page.locator('.taste').click();
  const restored = await page.locator('.persona-range input').evaluateAll(nodes => nodes.map(n => Number(n.value)));
  check('refresh restores last ratios', JSON.stringify(restored) === JSON.stringify(finalRatios), restored);
  await page.screenshot({ path: path.join(out, '02-preferences.png'), fullPage: true });
  await page.keyboard.press('Escape');
  check('drawer closes by Escape', await page.getByRole('dialog').count() === 0);

  pending = api('/api/personalized-search');
  await page.getByRole('textbox', { name: '찾고 싶은 옷' }).fill('바지');
  const searchResponse = await pending; const search = await searchResponse.json();
  check('keyword search HTTP200', searchResponse.status() === 200);
  evidence.search = { query: '바지', request_id: search.request_id, similarity: search.similarity_results?.map(i => i.item_id), personalized: search.personalized_results?.map(i => i.item_id) };
  await page.getByRole('button', { name: '유사도순', exact: true }).click();
  check('similarity sort selected', await page.getByRole('button', { name: '유사도순', exact: true }).getAttribute('aria-pressed') === 'true');
  check('similarity order matches API', JSON.stringify(await displayedIds()) === JSON.stringify(evidence.search.similarity));
  await page.getByRole('button', { name: '개인화순', exact: true }).click();
  check('personal sort selected', await page.getByRole('button', { name: '개인화순', exact: true }).getAttribute('aria-pressed') === 'true');
  check('personal order matches API', JSON.stringify(await displayedIds()) === JSON.stringify(evidence.search.personalized));
  await page.screenshot({ path: path.join(out, '03-search.png'), fullPage: true });

  pending = api('/api/budget-set');
  await page.getByRole('button', { name: '이 옷으로 코디 ↗', exact: true }).first().click();
  const boardResponse = await pending; const board = await boardResponse.json();
  const boardRequest = boardResponse.request().postDataJSON();
  evidence.anchor = boardRequest.anchor_item_id; evidence.board = board;
  check('fixed outfit returned', boardResponse.status() === 200 && board.sets?.length > 0);
  check('anchor retained in every set', board.sets.every(set => set.some(i => i.item_id === evidence.anchor)));
  const tabs = page.locator('.set-tabs button');
  if (await tabs.count() > 1) await tabs.nth(1).click();
  check('fixed product badge', await page.getByText('고정한 옷', { exact: true }).count() > 0);
  pending = api('/api/outfit/swap');
  await page.getByRole('button', { name: '다른 옷으로', exact: true }).first().click();
  const swapResponse = await pending; const swap = await swapResponse.json();
  check('slot alternatives returned', swapResponse.status() === 200 && swap.alternatives?.length > 0);
  evidence.swap = swap;
  await page.getByRole('button', { name: '이 옷으로 교체', exact: true }).first().click();
  check('anchor survives replacement', await page.getByText('고정한 옷', { exact: true }).count() > 0);
  await page.screenshot({ path: path.join(out, '04-outfit-swap.png'), fullPage: true });
  evidence.photo_search = { status: 'unverified', reason: 'AI OFF; deployment provider key and live-call budget not supplied' };
  check('no browser script errors', evidence.errors.length === 0, evidence.errors);
  evidence.pass = true;
})().catch(error => { evidence.error = String(error.stack); process.exitCode = 1; })
  .finally(async () => {
    if (browser) await browser.close();
    fs.writeFileSync(path.join(out, 'verification.json'), JSON.stringify(evidence, null, 2));
    console.log(JSON.stringify({ evidence: out, pass: evidence.pass || false, error: evidence.error }));
  });
