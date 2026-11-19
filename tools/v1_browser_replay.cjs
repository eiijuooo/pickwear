// Actual Edge renderer, isolated response replay. Never connects to an operational API.
// npm install --prefix tmp/v1-browser-deps --no-audit --no-fund playwright@1.56.0
// node tools/v1_browser_replay.cjs
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const crypto = require('node:crypto');
const assert = require('node:assert/strict');
const { chromium } = require('../tmp/v1-browser-deps/node_modules/playwright');
const ROOT = path.resolve(__dirname, '..');
const DIST = path.join(ROOT, 'frontend/dist');
const SOURCE = 'evaluation/reports/v1_verify_20261119_184850/isolated_http.jsonl';
const OUT = path.join(ROOT, 'evaluation/reports/v1_browser_' + new Date().toISOString().replace(/[:.]/g, '-'));
const EDGE = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
const WAIT = 1000;
const sha = b => crypto.createHash('sha256').update(b).digest('hex');
const records = fs.readFileSync(path.join(ROOT, SOURCE), 'utf8').trim().split('\n').map(JSON.parse);
const record = name => structuredClone(records.find(r => r.name === name).response);
fs.mkdirSync(OUT, { recursive: true });
const evidence = { source: SOURCE, source_sha256: sha(fs.readFileSync(path.join(ROOT, SOURCE))),
  scope: 'actual headless Edge, full unchanged app, replay only; no new backend E2E',
  requests: [], blocked: [], checks: [], measurements: [], errors: [], bundle: {} };
const check = (name, value, details) => { evidence.checks.push({ name, pass: !!value, details }); assert.ok(value, name); };
const allowed = new Map();
for (const name of ['index.html', ...fs.readdirSync(path.join(DIST, 'assets')).map(n => 'assets/' + n)]) {
  if (!fs.statSync(path.join(DIST, name)).isFile()) continue;
  const bytes = fs.readFileSync(path.join(DIST, name));
  allowed.set('/' + name, bytes); evidence.bundle[name] = sha(bytes);
}
const server = http.createServer((req, res) => {
  const name = req.url === '/' ? '/index.html' : req.url.split('?')[0];
  const bytes = allowed.get(name);
  if (!bytes) { res.writeHead(404); return res.end(); }
  res.setHeader('Content-Type', name.endsWith('.js') ? 'text/javascript' : name.endsWith('.css') ? 'text/css' : 'text/html');
  res.end(bytes);
});
let browser;
(async () => {
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const origin = `http://127.0.0.1:${server.address().port}`;
  evidence.server = origin;
  browser = await chromium.launch({ executablePath: EDGE, headless: true });
  evidence.browser = browser.version();
  const context = await browser.newContext({ viewport: { width: 1600, height: 1000 }, deviceScaleFactor: 1, serviceWorkers: 'block' });
  let saved = record('personas').default_scores, saves = 0, swaps = 0;
  let reordered = false, delayNextRecommendation = false, delayedStarted = false;
  const anchor = records.find(r => r.name === 'anchor top').input.anchor_item_id;
  await context.route('**/*', async route => {
    const req = route.request(), url = new URL(req.url());
    if (url.origin !== origin) { evidence.blocked.push({ url: url.origin + url.pathname, reason: 'external' }); return route.abort(); }
    if (!url.pathname.startsWith('/api/')) {
      if (url.pathname === '/' || allowed.has(url.pathname)) return route.continue();
      evidence.blocked.push({ url: url.pathname, reason: 'non-allowlisted static' }); return route.abort();
    }
    const body = req.postDataJSON();
    const entry = { path: url.pathname, method: req.method(), at: Date.now(), body, query: url.search };
    evidence.requests.push(entry);
    let response;
    if (url.pathname === '/api/personas') response = record('personas');
    else if (url.pathname.startsWith('/api/features/')) {
      response = record('features'); response.features.persona_scores = saved;
    } else if (url.pathname === '/api/onboarding/select') {
      saves++; saved = body.persona_scores; response = record('select'); response.persona_scores = saved;
      await new Promise(r => setTimeout(r, 200));
    } else if (url.pathname === '/api/recommend') {
      response = record('recommend');
      // Controlled order permutation only for rank-badge client test, not a ranking quality claim.
      if (reordered) response.recommendations = [...response.recommendations].reverse();
      if (delayNextRecommendation) {
        delayNextRecommendation = false; delayedStarted = true;
        await new Promise(r => setTimeout(r, 1800));
      }
    } else if (url.pathname === '/api/personalized-search') response = record('search');
    else if (url.pathname === '/api/budget-set') {
      response = record(body.anchor_item_id ? 'anchor top' : 'unanchored'); swaps = 0;
    } else if (url.pathname === '/api/outfit/swap') {
      response = record(swaps === 0 ? 'swap top' : swaps === 1 ? 'more top' : 'exhaustion 1');
      if (swaps >= 2) response.swap_slot = body.swap_slot;
      swaps++;
    } else if (url.pathname === '/api/events') {
      // In-memory event acknowledgement; never stored in the operational ledger.
      response = { stored: true, trace: [], request_id: 'replay-event', catalog_version: 'v20261116-0441' };
    } else if (url.pathname.startsWith('/api/images/')) {
      entry.mode = 'intentional image unavailable'; return route.fulfill({ status: 503, body: '' });
    } else {
      evidence.blocked.push({ url: url.pathname, reason: 'unexpected API' }); return route.abort();
    }
    entry.mode = 'replay'; entry.response_at = Date.now();
    return route.fulfill({ json: response }).catch(e => {
      entry.delivery_error = String(e); // Aborted stale requests are expected in the race test.
    });
  });
  const page = await context.newPage();
  page.on('pageerror', e => evidence.errors.push(String(e)));
  await page.goto(origin);
  await page.locator('.product-grid .card').first().waitFor();
  const measure = async label => {
    const result = await page.evaluate(() => ({ viewport: { width: innerWidth, height: innerHeight, dpr: devicePixelRatio, visualScale: visualViewport.scale },
      document: { scrollWidth: document.documentElement.scrollWidth, clientWidth: document.documentElement.clientWidth },
      boxes: ['.header-inner', 'main', 'footer', '.product-grid', '.find-aside', '.drawer', '.set-tabs', '.alternatives', '.searchbox'].map(selector => {
        const e = document.querySelector(selector); if (!e) return { selector, absent: true };
        const s = getComputedStyle(e), r = e.getBoundingClientRect();
        return { selector, boxSizing: s.boxSizing, width: s.width, maxWidth: s.maxWidth, paddingLeft: s.paddingLeft, paddingRight: s.paddingRight,
          borderLeft: s.borderLeftWidth, borderRight: s.borderRightWidth, x: r.x, rectWidth: r.width,
          contentWidth: r.width - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight) - parseFloat(s.borderLeftWidth) - parseFloat(s.borderRightWidth) };
      }) }));
    evidence.measurements.push({ label, ...result });
    await page.screenshot({ path: path.join(OUT, label + '.png'), fullPage: true });
    return result;
  };
  if (process.argv.includes('--remaining')) {
    const opener = page.locator('.taste');
    await opener.click();
    const slider = page.locator('.persona-range input').first();
    reordered = true; delayNextRecommendation = true;
    await slider.focus(); await page.keyboard.press('ArrowRight');
    for (let n = 0; n < 40 && !delayedStarted; n++) await page.waitForTimeout(50);
    check('delayed old recommendation started', delayedStarted);
    reordered = false;
    await page.keyboard.press('ArrowRight');
    const latestValue = await slider.inputValue();
    await page.waitForTimeout(2400);
    check('late old response does not overwrite newer results', JSON.stringify(await page.locator('.product-grid h3').allTextContents()) === JSON.stringify(record('recommend').recommendations.map(i => i.name)));
    check('focus survives delayed result race', await slider.evaluate(e => e === document.activeElement));
    await page.reload(); await page.locator('.product-grid .card').first().waitFor();
    await opener.click();
    check('last value restored after in-flight request race', await slider.inputValue() === latestValue);
    await page.keyboard.press('Escape');
    await page.setViewportSize({ width: 390, height: 844 });
    await page.getByRole('spinbutton', { name: '예산 원' }).fill('500000');
    const anchorName = record('anchor top').sets[0].find(i => i.item_id === anchor).name;
    await page.locator('.product-grid .card').filter({ has: page.getByRole('heading', { name: anchorName, exact: true }) }).getByRole('button', { name: '이 옷으로 코디 ↗' }).click();
    await page.locator('.set-tabs button').first().waitFor();
    await page.locator('.set-tabs button').nth(1).click();
    await page.locator('.set-tabs button').first().click();
    await page.getByRole('button', { name: '다른 옷으로', exact: true }).first().click();
    await page.locator('.alternatives .card').first().waitFor();
    const mobile = await measure('mobile-populated-alternatives');
    check('390 populated alternatives no overflow', mobile.document.scrollWidth === 390);
    await page.getByRole('button', { name: '더 보기', exact: true }).click();
    await page.waitForTimeout(150);
    await page.getByRole('button', { name: '이 옷으로 교체', exact: true }).first().click();
    check('390 replace button reachable and card updated', (await page.locator('.outfit-grid h3').allTextContents()).includes(record('more top').alternatives[0].name));
    await measure('mobile-replaced');
    check('no unexpected APIs or page errors', evidence.errors.length === 0 && !evidence.blocked.some(r => r.reason === 'unexpected API'));
    return;
  }
  const wide = await measure('desktop-find');
  check('1600 border-box 1440 / content1344', wide.boxes.slice(0, 3).every(b => b.boxSizing === 'border-box' && b.rectWidth === 1440 && b.contentWidth === 1344), wide.boxes);
  const opener = page.locator('.taste');
  await opener.click();
  await page.getByRole('dialog').waitFor();
  await measure('desktop-drawer');
  await page.keyboard.press('Escape');
  check('Escape returns focus to actual opener', await opener.evaluate(e => e === document.activeElement));
  await opener.click();
  const slider = page.locator('.persona-range input').first();
  await slider.focus();
  const beforeSaves = saves, started = Date.now();
  await page.keyboard.press('ArrowRight');
  await page.keyboard.press('ArrowRight');
  const finalValue = await slider.inputValue();
  await page.waitForTimeout(750);
  check('rapid keyboard changes coalesce into one delayed save', saves === beforeSaves + 1,
    { finalValue, requests: evidence.requests.filter(r => r.path.endsWith('/select') && r.at >= started), started });
  check('save response preserves input focus', await slider.evaluate(e => e === document.activeElement));
  await page.waitForTimeout(WAIT);
  check('results refresh preserves input focus', await slider.evaluate(e => e === document.activeElement));
  await page.reload();
  await page.locator('.product-grid .card').first().waitFor();
  await opener.click();
  check('features replay restores final ratio', await slider.inputValue() === finalValue);
  check('ratio-only retains women and over', await page.getByLabel('쇼핑 대상').inputValue() === 'women' &&
    await page.getByRole('button', { name: '오버', exact: true }).getAttribute('aria-pressed') === 'true');
  await page.keyboard.press('Escape');
  const beforeNames = await page.locator('.product-grid h3').allTextContents();
  reordered = true;
  await opener.click(); await slider.focus(); await page.keyboard.press('ArrowRight');
  await page.keyboard.press('Escape');
  await page.locator('.rank').first().waitFor();
  const rankStart = Date.now();
  const rankRows = await page.locator('.product-grid .card').evaluateAll(es => es.map(e => ({ name: e.querySelector('h3').textContent, badge: e.querySelector('.rank')?.textContent })));
  check('rank badge equals before/after position difference', rankRows.every((r, i) => !r.badge || Number(r.badge.replace('↑', '').trim()) === beforeNames.indexOf(r.name) - i), rankRows);
  await page.waitForTimeout(1200); check('rank badge still present at 1.2s', await page.locator('.rank').count() > 0);
  await page.locator('.rank').first().waitFor({ state: 'detached', timeout: 1800 });
  check('rank badge removed around2sec', Date.now() - rankStart >= 1800 && Date.now() - rankStart < 2600, { elapsed: Date.now() - rankStart });
  await page.getByRole('textbox', { name: '찾고 싶은 옷' }).fill('검정 슬랙스');
  await page.getByRole('button', { name: '유사도순', exact: true }).waitFor();
  const searchCount = evidence.requests.filter(r => r.path === '/api/personalized-search').length;
  for (const [label, key] of [['유사도순', 'similarity_results'], ['개인화순', 'personalized_results']]) {
    await page.getByRole('button', { name: label, exact: true }).click();
    check(label + ' uses same response list', JSON.stringify(await page.locator('.product-grid h3').allTextContents()) === JSON.stringify(record('search')[key].map(i => i.name)));
  }
  check('sort switching creates no search request', searchCount === evidence.requests.filter(r => r.path === '/api/personalized-search').length);
  await page.getByRole('textbox', { name: '찾고 싶은 옷' }).fill('');
  await page.waitForTimeout(WAIT);
  // Actual archived recommendation contains the top anchor; no invented item inserted.
  const anchorName = record('anchor top').sets[0].find(i => i.item_id === anchor).name;
  const anchorCard = page.locator('.product-grid .card').filter({ has: page.getByRole('heading', { name: anchorName, exact: true }) });
  await page.getByRole('spinbutton', { name: '예산 원' }).fill('500000');
  await anchorCard.getByRole('button', { name: '이 옷으로 코디 ↗' }).click();
  await page.locator('.set-tabs button').first().waitFor();
  for (let i = 0; i < record('anchor top').sets.length; i++) {
    await page.locator('.set-tabs button').nth(i).click();
    check('set ' + i + ' preserves anchor', await page.locator('.outfit-grid .card').filter({ hasText: anchorName }).locator('.badge').textContent() === '고정한 옷');
  }
  await page.locator('.set-tabs button').first().click();
  await measure('desktop-board');
  await page.getByRole('button', { name: '다른 옷으로', exact: true }).first().click();
  await page.locator('.alternatives .card').first().waitFor();
  await page.getByRole('button', { name: '더 보기', exact: true }).click();
  await page.waitForTimeout(150);
  const swapRequests = evidence.requests.filter(r => r.path === '/api/outfit/swap');
  check('more sends all previously seen alternative IDs', record('swap top').alternatives.every(i => swapRequests[1].body.exclude_item_ids.includes(i.item_id)), swapRequests.map(r => r.body));
  check('more replay IDs disjoint', record('more top').alternatives.every(i => !record('swap top').alternatives.some(j => j.item_id === i.item_id)));
  await page.getByRole('button', { name: '이 옷으로 교체', exact: true }).first().click();
  check('replacement card shown, anchor remains', (await page.locator('.outfit-grid h3').allTextContents()).includes(record('more top').alternatives[0].name) && await page.locator('.outfit-grid .badge').count() === 1);
  await page.getByRole('button', { name: '다른 옷으로', exact: true }).first().click();
  await page.getByText('조건에 맞는 대안을 모두 보았어요.').waitFor();
  check('exhaustion disables more', await page.getByRole('button', { name: '더 보기', exact: true }).isDisabled());
  await page.setViewportSize({ width: 390, height: 844 });
  const mobileBoard = await measure('mobile-board');
  check('390 board no document overflow', mobileBoard.document.scrollWidth === 390);
  await opener.click();
  const mobileDrawer = await measure('mobile-drawer');
  check('390 drawer no document overflow', mobileDrawer.document.scrollWidth === 390);
  await page.keyboard.press('Tab');
  check('drawer keyboard focus contained', await page.getByRole('dialog').evaluate(e => e.contains(document.activeElement)));
  await page.keyboard.press('Escape');
  check('390 Escape restores opener', await opener.evaluate(e => e === document.activeElement));
  await page.getByRole('button', { name: /① 옷 찾기/ }).click();
  await page.waitForTimeout(WAIT);
  const mobileFind = await measure('mobile-find');
  check('390 find no document overflow', mobileFind.document.scrollWidth === 390);
  await page.getByRole('textbox', { name: '찾고 싶은 옷' }).click();
  check('390 search reachable', await page.getByRole('textbox', { name: '찾고 싶은 옷' }).evaluate(e => e === document.activeElement));
  check('no page exceptions', evidence.errors.length === 0, evidence.errors);
  check('no unexpected APIs', !evidence.blocked.some(r => r.reason === 'unexpected API'));
})().catch(e => { evidence.failure = e.stack; process.exitCode = 1; }).finally(async () => {
  if (browser) await browser.close();
  server.close();
  evidence.ended = new Date().toISOString();
  fs.writeFileSync(path.join(OUT, 'verification.json'), JSON.stringify(evidence, null, 2));
  console.log(JSON.stringify({ out: OUT, checks: evidence.checks.length, failure: evidence.failure || null }));
});
