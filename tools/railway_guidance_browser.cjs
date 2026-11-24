// Real production HTTPS, a fresh browser and a dedicated user. No response replay.
// Only a proven successful photo cache is allowed; exhausted provider caps stay closed.
const fs = require('node:fs'), path = require('node:path'), crypto = require('node:crypto');
const assert = require('node:assert/strict');
const { chromium } = require('../tmp/v1-browser-deps/node_modules/playwright');
const ROOT = path.resolve(__dirname, '..');
const BASE = path.join(ROOT, 'tmp/railway-guidance-release-20261124');
const OUT = path.join(BASE, 'external-browser-' + Date.now());
const ORIGIN = 'https://frontend-production-4a46f225.up.railway.app';
const PHOTO = path.join(ROOT, 'output/railway-demo-20261204/테스트 바지.png');
const PHOTO_HASH = '3fe20c17667c282b0d3f31ee67a9b1db03e8468a33725584dff2d8525a01a24c';
const USER = 'railway-guidance-review-' + crypto.randomUUID();
const ev = { started: new Date().toISOString(), origin: ORIGIN, user: USER,
  scope: 'real deployed HTTPS; fresh Edge profile; real Redis and services; cached photo only',
  viewport: { width: 1600, height: 1000 }, checks: [], requests: [], responses: [], blocked: [], captures: [] };
const hash = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const password = fs.readFileSync(path.join(ROOT, 'data/runtime/railway-20261123/demo-access.env'), 'utf8')
  .match(/^DEMO_PASSWORD=([^\r\n]+)$/m)?.[1];
const clean = body => {
  if (!body) return body;
  const { image_base64, ...rest } = body;
  return { ...rest, ...(image_base64 ? { imageSha256: hash(Buffer.from(image_base64, 'base64')) } : {}) };
};
const check = (name, pass, detail) => { ev.checks.push({ name, pass: !!pass, detail }); assert.ok(pass, name); };
const persist = () => fs.writeFileSync(path.join(OUT, 'verification.json'), JSON.stringify(ev, null, 2));

async function main() {
  assert(password);
  const baseline = JSON.parse(fs.readFileSync(path.join(BASE, 'before-browser.json')));
  assert(Date.now() - Date.parse(baseline.at) < 15 * 60 * 1000, 'fresh read-only baseline required');
  const usage = baseline.ledger.ai_usage;
  assert(usage.embedding_remaining_by_reservation_policy === 0 && usage.generation_remaining_by_reservation_policy === 0);
  assert(baseline.photo_cache.present && baseline.photo_cache.dimension === 768 && baseline.photo_cache.ttl_seconds > 1800);
  assert(hash(fs.readFileSync(PHOTO)) === PHOTO_HASH);
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch({ executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', headless: true });
  ev.browser = browser.version();
  let page;
  try {
    const guest = await browser.newContext({ serviceWorkers: 'block' });
    const challenge = await guest.request.get(ORIGIN + '/');
    check('anonymous customer access requires authentication', challenge.status() === 401 &&
      /^Basic /i.test(challenge.headers()['www-authenticate'] || ''), challenge.status());
    await guest.close();
    const context = await browser.newContext({ viewport: ev.viewport, serviceWorkers: 'block',
      httpCredentials: { username: 'viewer', password, origin: ORIGIN } });
    const health = await (await context.request.get(ORIGIN + '/health')).json();
    ev.health = health;
    check('current catalog and closed provider budgets', health.catalog_version === 'v20261119-2200' &&
      health.ai_configuration?.ai_disabled === false && health.ai_configuration?.usage_policy?.embedding_limit === '3' &&
      health.ai_configuration?.usage_policy?.generation_limit === '4');
    const features = await (await context.request.get(ORIGIN + '/api/features/' + USER)).json();
    check('dedicated user has no stored preferences', features.persona_source === 'default', features);
    const admin = await context.request.get(ORIGIN + '/api/admin/stats');
    check('viewer cannot access admin API through customer URL', admin.status() === 404, admin.status());
    // Set only a fresh test identity. No cookies, stored preference values or old login state are imported.
    await context.addInitScript(id => localStorage.setItem('customer_user_id', id), USER);
    let photoArmed = false;
    await context.route('**/*', async route => {
      const request = route.request(), url = new URL(request.url());
      let posted; try { posted = request.postDataJSON(); } catch { posted = null; }
      const input = clean(posted);
      let allow = false;
      if (url.origin === ORIGIN && request.method() === 'GET' && !url.pathname.startsWith('/api/admin')) allow = true;
      if (['fonts.googleapis.com', 'fonts.gstatic.com'].includes(url.hostname) && request.method() === 'GET') allow = true;
      if (url.origin === ORIGIN && request.method() === 'POST' && posted?.user_id === USER) {
        if (url.pathname === '/api/personalized-search') {
          allow = posted.query === '바지' && !input.imageSha256 ||
            photoArmed && !posted.query && input.imageSha256 === PHOTO_HASH;
        } else if (url.pathname === '/api/onboarding') allow = !posted.description;
        else allow = ['/api/onboarding/select', '/api/budget-set', '/api/outfit/swap', '/api/events'].includes(url.pathname);
      }
      if (url.origin === ORIGIN && url.pathname.startsWith('/api/') && !url.pathname.startsWith('/api/images/'))
        ev.requests.push({ at: new Date().toISOString(), method: request.method(), path: url.pathname,
          input: input || Object.fromEntries(url.searchParams), allowed: allow });
      if (allow) return route.continue();
      ev.blocked.push({ host: url.hostname, path: url.pathname, method: request.method() });
      return route.abort('blockedbyclient');
    });
    page = await context.newPage();
    const inFlight = new Set();
    page.on('response', response => {
      const url = new URL(response.url());
      if (url.origin !== ORIGIN || !url.pathname.startsWith('/api/') || url.pathname.startsWith('/api/images/')) return;
      const task = (async () => {
        try {
          const body = await response.json();
          ev.responses.push({ at: new Date().toISOString(), path: url.pathname, http: response.status(),
            timing: response.request().timing(), body }); persist();
        } catch { /* obsolete browser requests may be cancelled; no automatic retries are added */ }
      })();
      inFlight.add(task); task.finally(() => inFlight.delete(task));
    });
    const wait = pathname => page.waitForResponse(r => new URL(r.url()).pathname === pathname, { timeout: 25000 });
    const settled = async () => {
      await page.locator('.product-grid .card').first().waitFor({ timeout: 25000 });
      // Real cards intentionally use loading=lazy; scroll each row into view before judging its image.
      const cards = page.locator('.product-grid .card');
      for (let i = 0; i < await cards.count(); i += 4) await cards.nth(i).scrollIntoViewIfNeeded();
      await page.waitForFunction(() => { const images = [...document.querySelectorAll('.product-grid .card img')];
        return images.length > 0 && images.every(i => i.complete && i.naturalWidth > 0); }, undefined, { timeout: 25000 });
      await page.evaluate(() => window.scrollTo(0, 0));
    };
    const capture = async name => {
      await page.screenshot({ path: path.join(OUT, name + '.png'), animations: 'disabled', fullPage: true });
      ev.captures.push(name + '.png');
    };
    let responsePromise = wait('/api/recommend');
    const navigation = await page.goto(ORIGIN, { waitUntil: 'domcontentloaded' });
    const initial = await (await responsePromise).json();
    await settled();
    const initialText = await page.locator('.result-preferences').innerText();
    check('viewer opens real customer app with product images', navigation.status() === 200 && initial.recommendations?.length > 0);
    check('fresh healthy user sees unsaved default, not a Redis outage', initial.persona_source === 'default' &&
      initialText.includes('기본값(미저장)') && initialText.includes('취향 미설정') && !initialText.includes('조회 실패'), initialText);
    ev.initial = initial;
    await capture('01-new-viewer-default');

    responsePromise = wait('/api/personalized-search');
    await page.getByRole('textbox', { name: '찾고 싶은 옷' }).fill('바지');
    const searchResponse = await responsePromise, keyword = await searchResponse.json();
    await settled();
    const guidance = await page.locator('.search-guidance').innerText();
    ev.keyword = keyword;
    check('keyword search and server condition guidance', searchResponse.ok() && keyword.similarity_results?.length === 12 &&
      keyword.ai?.provider_calls === 0 && guidance.includes('순위에 반영') && guidance.includes('바지'), guidance);
    await capture('02-keyword-conditions');
    const savesBefore = ev.requests.filter(r => r.path === '/api/onboarding/select').length;
    await page.getByRole('button', { name: '유사도순', exact: true }).click();
    await page.getByRole('button', { name: '개인화순', exact: true }).click();
    check('sort switches do not save or alter taste', ev.requests.filter(r => r.path === '/api/onboarding/select').length === savesBefore);

    await page.getByRole('button', { name: '취향 바꾸기', exact: true }).click();
    const savePromise = wait('/api/onboarding/select');
    responsePromise = wait('/api/personalized-search');
    await page.locator('.persona-range').filter({ hasText: '가성비형' }).getByRole('slider').press('End');
    const saveResponse = await savePromise, saved = await saveResponse.json();
    ev.firstSave = { status: saveResponse.status(), body: saved, timing: saveResponse.request().timing() };
    check('first production save succeeds without retry', saveResponse.ok() && saved.stored === true &&
      ev.requests.filter(r => r.path === '/api/onboarding/select').length === 1, ev.firstSave);
    const updatedResponse = await responsePromise, updated = await updatedResponse.json();
    await page.getByRole('status').filter({ hasText: /^저장 완료$/ }).first().waitFor();
    await page.keyboard.press('Escape');
    await settled();
    const applied = await page.locator('.result-preferences').innerText();
    check('saved taste updates real search results', updatedResponse.ok() && updated.persona_source !== 'default' &&
      applied.includes('가성비형 100%') && !applied.includes('이전 결과'), applied);
    ev.updated = updated;
    await capture('03-saved-taste-results');

    const restoredPromise = wait('/api/features/' + USER);
    responsePromise = wait('/api/recommend');
    await page.reload({ waitUntil: 'domcontentloaded' });
    const restored = await (await restoredPromise).json(), recommended = await (await responsePromise).json();
    await settled();
    ev.restored = restored; ev.restoredRecommendation = recommended;
    check('same browser reload restores persisted ratios', restored.persona_source !== 'default' &&
      Object.entries(saved.persona_scores).every(([k,v]) => (restored.features.persona_scores[k] || 0) === v) &&
      (await page.locator('.result-preferences').innerText()).includes('가성비형 100%'));
    await capture('04-reloaded-persisted-taste');

    photoArmed = true;
    responsePromise = wait('/api/personalized-search');
    await page.getByLabel('사진 올리기').setInputFiles(PHOTO);
    const photoResponse = await responsePromise, photo = await photoResponse.json();
    ev.photo = photo;
    check('photo succeeds through actual A3 cache and vector search', photoResponse.ok() && photo.search_mode === 'vector' &&
      photo.similarity_results?.length === 12 && photo.ai?.provider_calls === 0 && photo.ai?.records?.some(r => r.point === 'A3' && r.status === 'cache'),
      { mode: photo.search_mode, ai: photo.ai });
    await page.getByRole('button', { name: '유사도순', exact: true }).click();
    await settled();
    await capture('05-cached-photo-real-cards');
    const anchor = photo.similarity_results[0].item_id;
    const anchorCard = page.locator('.product-grid .card').filter({ has: page.locator(`img[src*="/${anchor}?"]`) });
    responsePromise = wait('/api/budget-set');
    await anchorCard.getByRole('button', { name: /이 옷으로 코디/ }).click();
    const outfitResponse = await responsePromise, outfit = await outfitResponse.json();
    ev.outfit = outfit; ev.anchor = anchor;
    check('fixed item remains in each real outfit and totals agree', outfitResponse.ok() && outfit.sets?.length >= 2 &&
      outfit.sets.every(set => set.some(i => i.item_id === anchor && i.locked) &&
        set.reduce((sum,i) => sum + i.price, 0) === set[0].set_total_price));
    await page.locator('.set-tabs button').nth(1).click();
    await capture('06-fixed-outfit-set-two');
    responsePromise = wait('/api/outfit/swap');
    await page.locator('.outfit-grid').getByRole('button', { name: '다른 옷으로', exact: true }).first().click();
    const swapResponse = await responsePromise, swap = await swapResponse.json();
    ev.swap = swap;
    check('real nonfixed replacement alternatives', swapResponse.ok() && swap.alternatives?.length > 0);
    const replacement = swap.alternatives[0], previous = outfit.sets[1];
    await page.locator('.alternative-grid').getByRole('button', { name: '이 옷으로 교체', exact: true }).first().click();
    const images = await page.locator('.outfit-grid img').evaluateAll(items => items.map(i => i.getAttribute('src')));
    const totalText = await page.locator('.budget-summary').innerText();
    const expectedTotal = previous.filter(i => i.slot !== swap.swap_slot).reduce((sum,i) => sum + i.price, 0) + replacement.price;
    check('replacement preserves anchor and displayed correct sum', images.some(s => s.includes(`/${anchor}?`)) &&
      images.some(s => s.includes(`/${replacement.item_id}?`)) && replacement.set_total_price === expectedTotal &&
      totalText.includes(expectedTotal.toLocaleString('ko-KR')), { anchor, replacement: replacement.item_id, expectedTotal, totalText });
    await capture('07-replaced-outfit');
    await Promise.allSettled([...inFlight]);
    check('no provider calls in any observed response', ev.responses.every(r => !r.body.ai?.provider_calls));
    check('no unexpected API or external request needed', ev.blocked.length === 0, ev.blocked);
    check('no failed API responses', ev.responses.every(r => r.http < 400), ev.responses.filter(r => r.http >= 400));
    ev.pass = true;
  } catch (error) {
    if (page) await page.screenshot({ path: path.join(OUT, 'failure.png'), animations: 'disabled', fullPage: true }).catch(() => {});
    throw error;
  } finally { await browser.close(); }
}
main().catch(error => { ev.error = String(error.message).replaceAll(password || '__none__', '[REDACTED]').slice(0, 1200); process.exitCode = 1; })
  .finally(() => { if (fs.existsSync(OUT)) persist(); console.log(JSON.stringify({ output: OUT, pass: ev.pass === true, checks: ev.checks, error: ev.error })); });
