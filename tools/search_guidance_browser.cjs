// Full application in real Edge, recorded Railway responses and isolated storage.
// No request can reach an operational API or an AI provider.
const fs = require('node:fs'), path = require('node:path'), http = require('node:http');
const crypto = require('node:crypto'), assert = require('node:assert/strict');
const { chromium } = require('../tmp/v1-browser-deps/node_modules/playwright');
const ROOT = path.resolve(__dirname, '..'), BASE = path.join(ROOT, 'tmp/v1-search-guidance-20261124');
const phase = process.argv[2] || 'before';
const errorsOnly = process.argv.includes('--errors-only');
const DIST = path.join(BASE, phase + '-dist');
const OUT = path.join(BASE, phase + '-browser-' + Date.now());
fs.mkdirSync(OUT);
const fixtures = JSON.parse(fs.readFileSync(path.join(BASE, phase === 'before' ? 'fixtures.json' : 'fixtures-after.json')));
const copy = v => structuredClone(v), sha = v => crypto.createHash('sha256').update(v).digest('hex');
const evidence = { phase, scope: 'Real Edge full-app response replay; isolated in-memory saves; not new production E2E',
  errorsOnly, requests: [], blocked: [], checks: [], screenshots: [], errors: [], responses: [] };
const check = (name, ok, details) => { evidence.checks.push({ name, pass: !!ok, details }); assert.ok(ok, name); };
const staticFiles = new Map();
function load(folder, prefix = '') {
  for (const entry of fs.readdirSync(folder, { withFileTypes: true })) {
    if (entry.isDirectory()) load(path.join(folder, entry.name), prefix + entry.name + '/');
    else staticFiles.set('/' + prefix + entry.name, fs.readFileSync(path.join(folder, entry.name)));
  }
}
load(DIST);
const references = ['/index.html', ...staticFiles.get('/index.html').toString().matchAll(/(?:src|href)="(\/assets\/[^"?#]+\.(?:js|css))"/g)].map(v => typeof v === 'string' ? v : v[1]);
evidence.bundle = references.map(file => ({file,sha256:sha(staticFiles.get(file))}));
const server = http.createServer((req, res) => {
  const key = req.url === '/' ? '/index.html' : req.url.split('?')[0], bytes = staticFiles.get(key);
  if (!bytes) { res.writeHead(404); return res.end(); }
  res.setHeader('Content-Type', key.endsWith('.js') ? 'text/javascript' : key.endsWith('.css') ? 'text/css' : 'text/html');
  res.end(bytes);
});
let browser;
(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const origin = `http://127.0.0.1:${server.address().port}`;
  evidence.origin = origin;
  browser = await chromium.launch({ executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', headless: true });
  evidence.browser = browser.version();
  const context = await browser.newContext({ viewport: { width: 1600, height: 1000 }, deviceScaleFactor: 1, serviceWorkers: 'block' });
  let saved = copy(fixtures.personas.default_scores), errorMode = '', saveFailure = false, audience = 'all', fit = 'any';
  await context.route('**/*', async route => {
    const req = route.request(), url = new URL(req.url());
    if (url.origin !== origin) {
      evidence.blocked.push({ origin: url.origin, path: url.pathname, reason: 'external blocked' });
      return route.abort();
    }
    if (!url.pathname.startsWith('/api/')) {
      if (url.pathname === '/' || staticFiles.has(url.pathname)) return route.continue();
      evidence.blocked.push({ path: url.pathname, reason: 'unknown static' }); return route.abort();
    }
    if (url.pathname.startsWith('/api/images/')) {
      const id = url.pathname.split('/').at(-1), file = path.join(BASE, 'assets', id + '.image');
      if (!fs.existsSync(file)) { evidence.blocked.push({ path: url.pathname, reason: 'missing image fixture' }); return route.fulfill({ status: 404, body: '' }); }
      return route.fulfill({ status: 200, contentType: 'image/jpeg', body: fs.readFileSync(file) });
    }
    const body = req.postDataJSON(), record = { path: url.pathname, method: req.method(), at: Date.now(), body: body ? { ...body } : null };
    if (body?.image_base64) record.body.image_base64 = 'sha256:' + sha(Buffer.from(body.image_base64, 'base64'));
    evidence.requests.push(record);
    let response, status = 200;
    if (url.pathname === '/api/personas') response = copy(fixtures.personas);
    else if (url.pathname.startsWith('/api/features/')) {
      response = copy(fixtures.features); response.features.persona_scores = copy(saved);
      response.features.preferences = { target_audience: audience, preferred_fit: fit };
    } else if (url.pathname === '/api/recommend') response = copy(fixtures.recommend);
    else if (url.pathname === '/api/onboarding/select') {
      await new Promise(r => setTimeout(r, 250));
      if (saveFailure) { status = 503; response = { error: 'preference_not_saved', trace: [], request_id: 'fault-save', catalog_version: 'v20261119-2200' }; }
      else { saved = copy(body.persona_scores); response = { ...copy(fixtures.select), stored: true, persona_scores: copy(saved) }; }
    } else if (url.pathname === '/api/personalized-search') {
      if (errorMode && body.image_base64) {
        const cause = errorMode === 'limit' ? 'ai_call_limit' : 'permission';
        status = 503;
        response = { error: 'image_embedding_unavailable', request_id: 'isolated-image-' + errorMode, catalog_version: 'v20261119-2200',
          trace: [{ stage: 'Q4', source: 'fallback', status: 'fallback', note: 'embedding_unavailable', failure_reason: cause }], ai: { provider_calls: 0 } };
      } else {
        const key = body.image_base64 ? (body.query ? 'combined' : 'photo') : (body.query === '바지' ? 'keyword' : 'text');
        response = copy(fixtures[key] || fixtures.text);
        if (key === 'photo') {
          const selected = Object.keys(fixtures.profiles).find(k => saved[k] === 100);
          if (selected) response = copy(fixtures.profiles[selected]);
        }
        evidence.responses.push({ kind: key, request: record.body, request_id: response.request_id,
          core_sha256: sha(JSON.stringify({ parsed: response.parsed_query, mode: response.search_mode,
            similarity: response.similarity_results, personal: response.personalized_results })),
          similarity_ids: response.similarity_results.map(i => i.item_id), personalized_ids: response.personalized_results.map(i => i.item_id) });
      }
    } else if (url.pathname === '/api/budget-set') response = copy(fixtures.outfit);
    else if (url.pathname === '/api/outfit/swap') response = copy(fixtures.swap);
    else if (url.pathname === '/api/events') response = { stored: true, request_id: 'isolated-event', catalog_version: 'v20261119-2200', trace: [] };
    else { evidence.blocked.push({ path: url.pathname, reason: 'unexpected API' }); return route.abort(); }
    record.responseAt = Date.now(); record.status = status;
    return route.fulfill({ status, json: response }).catch(e => { record.delivery = 'aborted client request'; });
  });
  const page = await context.newPage();
  page.on('pageerror', error => evidence.errors.push(String(error)));
  const settle = async () => { await page.waitForTimeout(1100); };
  const capture = async name => {
    const file = path.join(OUT, name + '.png');
    // Load native lazy images without requesting any source beyond the route allowlist.
    await page.locator('img').evaluateAll(images => images.forEach(img => { img.loading = 'eager'; }));
    await page.waitForFunction(() => [...document.images].every(img => img.complete));
    await page.screenshot({ path: file, fullPage: true });
    evidence.screenshots.push({ name, file, sha256: sha(fs.readFileSync(file)) });
    if (['text', 'photo-error-limit', 'save-failure'].includes(name)) {
      await page.evaluate(() => window.scrollTo(0, 0));
      const preview = path.join(OUT, name + '-viewport.png');
      await page.screenshot({path:preview});
      evidence.screenshots.push({name:name+'-viewport',file:preview,sha256:sha(fs.readFileSync(preview))});
    }
  };
  await page.goto(origin); await page.locator('.product-grid .card').first().waitFor();
  await page.getByLabel('찾고 싶은 옷').fill('카키 바지 주말 산책'); await settle();
  check('search result update retains input focus', await page.getByLabel('찾고 싶은 옷').evaluate(el => el === document.activeElement));
  await capture('text');
  if (phase === 'before') {
    evidence.observations = { appliedConditionSummary: await page.locator('.search-guidance').count(),
      topPreferenceSummary: await page.locator('.result-preferences').count(),
      parsedQueryOnlyInDetails: await page.getByText('읽은 조건 · 출처', { exact: true }).count() };
  } else {
    check('text conditions explain ranking rather than a color filter', /순위.*카키|카키.*순위/s.test(await page.locator('.search-guidance').innerText()));
    check('uninterpreted residual is visible', (await page.locator('.search-guidance').innerText()).includes('주말 산책'));
    check('A4 timeout fallback is visible', (await page.locator('.search-guidance').innerText()).includes('시간'));
  }
  const photo = path.join(ROOT, 'output/railway-demo-20261204/테스트 바지.png');
  await page.getByLabel('사진 올리기').setInputFiles(photo); await settle(); await capture('combined');
  // The recorded photo case uses men/regular; text and combined use all/any.
  audience = 'men'; fit = 'regular'; await page.reload(); await settle();
  await page.getByLabel('사진 올리기').setInputFiles(photo); await settle(); await capture('photo');
  if (phase !== 'before' && !errorsOnly) {
    const beforeSort = evidence.requests.filter(r => r.path === '/api/onboarding/select').length;
    await page.getByRole('button', { name: '유사도순', exact: true }).click();
    await page.getByRole('button', { name: '개인화순', exact: true }).click(); await settle();
    check('sort switching does not save preferences', evidence.requests.filter(r => r.path === '/api/onboarding/select').length === beforeSort);
    const opener = page.getByRole('button', { name: '취향 바꾸기', exact: true });
    await opener.click(); await page.keyboard.press('Escape');
    check('drawer returns focus to result opener', await opener.evaluate(el => el === document.activeElement));
    audience = 'men'; fit = 'regular'; await page.reload(); await settle();
    await page.getByLabel('사진 올리기').setInputFiles(photo); await settle();
    for (const [key, name] of [['value', '가성비형'], ['quality', '품질 중시형']]) {
      await opener.click();
      const slider = page.locator('.persona-range').filter({ hasText: name }).getByRole('slider');
      await slider.focus(); await page.keyboard.press('End');
      await settle(); await settle();
      check(name + ' save focus survives', await slider.evaluate(el => el === document.activeElement));
      await page.keyboard.press('Escape'); await capture(key);
      check(name + ' actual recorded order retained', JSON.stringify(await page.locator('.product-grid h3').allTextContents()) === JSON.stringify(fixtures.profiles[key].personalized_results.map(i => i.name)));
      check(name + ' API discount is displayed as a percentage', (await page.locator('.personal-evidence').allTextContents()).some(t => t.includes('할인율 30%')));
    }
    saveFailure = true; await opener.click();
    const qualitySlider = page.locator('.persona-range').filter({ hasText: '품질 중시형' }).getByRole('slider');
    await qualitySlider.focus(); await page.keyboard.press('ArrowLeft'); await page.waitForTimeout(100); await page.keyboard.press('ArrowLeft');
    const lastRatio = Number(await qualitySlider.inputValue());
    await page.waitForTimeout(450);
    check('pending save is visible by the result list', (await page.locator('.result-preferences').innerText()).includes('저장 중'));
    await settle(); await page.keyboard.press('Escape');
    check('failed save is not reported as saved', (await page.locator('.result-preferences').innerText()).includes('저장 실패'));
    check('failed save retains applied old taste', (await page.locator('.result-preferences').innerText()).includes('품질 중시형 100%'));
    check('failed preference save offers save retry rather than removing the photo', await page.getByRole('alert').getByRole('button', {name:'취향 다시 저장',exact:true}).count() === 1);
    await capture('save-failure');
    saveFailure = false; await page.getByRole('alert').getByRole('button', { name: '취향 다시 저장', exact: true }).click(); await settle();
    check('retry stores latest rapid edit only', saved.quality === lastRatio);
    await opener.click();
    await qualitySlider.focus(); await page.keyboard.press('End'); await settle(); await settle(); await page.keyboard.press('Escape');
    await page.reload(); await settle(); await opener.click();
    check('reload restores last stored ratio', await page.locator('.persona-range').filter({ hasText: '품질 중시형' }).getByRole('slider').inputValue() === '100');
    check('audience and fit survive', await page.getByLabel('쇼핑 대상').inputValue() === 'men' && await page.getByRole('button', { name: '레귤러', exact: true }).getAttribute('aria-pressed') === 'true');
    await page.keyboard.press('Escape');
    await page.getByLabel('사진 올리기').setInputFiles(photo); await settle();
    await page.getByRole('button', { name: '유사도순', exact: true }).click();
    await page.locator('.product-grid .card').first().getByRole('button', { name: '이 옷으로 코디 ↗' }).click();
    await settle();
    await page.locator('.set-tabs button').nth(1).click(); await capture('fixed-outfit');
    await page.locator('.outfit-grid').getByRole('button', { name: '다른 옷으로' }).first().click(); await settle();
    await page.locator('.alternative-grid').getByRole('button', { name: '이 옷으로 교체', exact: true }).first().click(); await settle(); await capture('swapped');
    check('swapped total matches API', (await page.locator('.budget-summary').innerText()).includes(fixtures.swap.alternatives[0].set_total_price.toLocaleString('ko-KR')));
    check('fixed item remains', (await page.locator('.outfit-grid').innerText()).includes('Vietnam War'));
    await page.getByRole('button', { name: /① 옷 찾기/ }).click(); await settle();
    await page.setViewportSize({ width: 390, height: 844 }); await capture('mobile');
    check('390px document has no horizontal overflow', await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await page.setViewportSize({ width: 1600, height: 1000 });
  }
  for (const fault of ['limit', 'provider']) {
    errorMode = fault;
    await page.getByLabel('사진 올리기').setInputFiles(photo); await settle();
    // Re-selecting identical bytes preserves the existing request key; use a fresh mount.
    await page.reload(); await settle(); await page.getByLabel('사진 올리기').setInputFiles(photo); await settle();
    await capture('photo-error-' + fault);
    const alert = await page.getByRole('alert').innerText();
    evidence[fault + 'Error'] = alert;
    if (phase !== 'before') {
      check(fault + ' has accurate error wording', fault === 'limit' ? alert.includes('한도') : alert.includes('연결'));
      check('photo failure is not labelled loading', await page.locator('.result-count').innerText() === '검색 중단');
      const before = evidence.requests.length;
      await page.getByRole('button', { name: '사진 빼고 검색어 입력', exact: true }).click();
      check('keyword recovery focuses input', await page.getByLabel('찾고 싶은 옷').evaluate(el => el === document.activeElement));
      await page.getByLabel('찾고 싶은 옷').fill('바지'); await settle();
      check('keyword recovery sends no image', evidence.requests.slice(before).filter(r => r.path === '/api/personalized-search').every(r => !r.body.image_base64));
    }
  }
  check('no unexpected API or static calls', evidence.blocked.every(r => r.reason === 'external blocked'));
  check('no page exceptions', evidence.errors.length === 0);
  evidence.provider_calls_this_run = 0;
  evidence.viewport = {desktop:{width:1600,height:1000},mobile:{width:390,height:844},deviceScaleFactor:1};
  evidence.passed = true;
})().catch(error => { evidence.failure = String(error.stack || error); process.exitCode = 1; }).finally(async () => {
  fs.writeFileSync(path.join(OUT, 'verification.json'), JSON.stringify(evidence, null, 2));
  if (browser) await browser.close(); server.close();
  console.log(JSON.stringify({ folder: OUT, passed: evidence.passed || false, failure: evidence.failure, checks: evidence.checks.length }));
});
