// Real HTTPS UI checks. The only AI requests are explicitly armed once per phase.
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('../tmp/v1-browser-deps/node_modules/playwright');
const root = path.resolve(__dirname, '..');
const base = path.join(root, 'tmp/railway-20261123/demo-final');
const phase = process.argv[2];
const valid = ['text', 'combined', 'onboarding', 'explain', 'onboarding-cache', 'onboarding-followthrough', 'explain-cache', 'personal-outfit', 'demo-captures'];
assert(valid.includes(phase));
const origin = 'https://frontend-production-4a46f225.up.railway.app';
const query = '카키 바지 주말 산책';
const description = '고요하면서 정돈된 인상을 전하고 싶어요';
const photo = 'C:/Users/오하은/Pictures/Screenshots/테스트 바지.png';
const photoHash = '3fe20c17667c282b0d3f31ee67a9b1db03e8468a33725584dff2d8525a01a24c';
const user = 'railway-final-demo-20261123-bounded';
const out = path.join(base, phase);
let begun = false;
const evidence = { phase, origin, user, started: new Date().toISOString(), browser: 'Edge headless / Playwright', viewport: { width: 1600, height: 1000 }, responses: [], blocked: [], checks: [] };
const check = (name, ok, detail) => { evidence.checks.push({ name, pass: Boolean(ok), detail }); if (!ok) throw Error(name); };
const persist = () => fs.writeFileSync(path.join(out, 'verification.json'), JSON.stringify(evidence, null, 2));
const cleanPost = posted => {
  if (!posted) return posted;
  const { image_base64, ...rest } = posted;
  return { ...rest, ...(image_base64 ? { imageSha256: crypto.createHash('sha256').update(Buffer.from(image_base64, 'base64')).digest('hex') } : {}) };
};
const aiSummary = body => ({ requestId: body.request_id, catalog: body.catalog_version, mode: body.search_mode, calls: body.ai?.provider_calls, records: body.ai?.records, reason_source: body.reason_source, source: body.source, applicationCacheHit: body.trace?.some(t => t.source === 'cache' && t.status === 'hit') });

async function main() {
  const approved = JSON.parse(fs.readFileSync(path.join(base, 'authorization.json')));
  assert(approved.additional_embedding === 1 && approved.additional_generation === 4);
  assert(crypto.createHash('sha256').update(fs.readFileSync(photo)).digest('hex') === photoHash);
  if (phase.endsWith('-cache')) {
    const previous = JSON.parse(fs.readFileSync(path.join(base, phase.replace('-cache', ''), 'verification.json')));
    assert(previous.result?.records?.some(r => r.status === 'ok' && r.provider_calls === 1), 'only a successful prior generation can be cache-checked');
  }
  if (phase === 'combined') {
    const read = JSON.parse(fs.readFileSync(path.join(base, 'after-text.json')));
    assert(read.caches.cache.text_embedding.present && read.caches.cache.photo_embedding.present, 'both successful embedding caches required');
  }
  if (['personal-outfit', 'demo-captures'].includes(phase)) {
    const read = JSON.parse(fs.readFileSync(path.join(base, 'after-text.json')));
    assert(read.caches.cache.photo_embedding.present, 'successful photo cache required');
  }
  fs.mkdirSync(out, { recursive: true });
  fs.writeFileSync(path.join(base, phase + '-started.json'), JSON.stringify({ user, out, at: evidence.started }), { flag: 'wx' });
  begun = true;
  const raw = fs.readFileSync(path.join(root, 'data/runtime/railway-20261123/demo-access.env'), 'utf8');
  const password = raw.match(/^DEMO_PASSWORD=([^\r\n]+)$/m)?.[1];
  assert(password);
  const browser = await chromium.launch({ executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', headless: true });
  let page;
  try {
    const context = await browser.newContext({ viewport: evidence.viewport, serviceWorkers: 'block', httpCredentials: { username: 'viewer', password, origin } });
    const health = await (await context.request.get(origin + '/health', { maxRetries: 0 })).json();
    evidence.health = health;
    const config = health.ai_configuration;
    check('live approved limits and catalog', health.catalog_version === 'v20261119-2200' && !config.ai_disabled && config.usage_policy.run_id === 'railway-demo-20261123' && config.usage_policy.generation_limit === '4' && config.usage_policy.embedding_limit === '3');
    await context.addInitScript(id => localStorage.setItem('customer_user_id', id), user);
    let searches = 0, analyses = 0, explanations = 0;
    const inFlight = new Set();
    await context.route('**/*', async route => {
      const req = route.request(), url = new URL(req.url());
      if (url.origin === origin && req.method() === 'GET' && !url.pathname.startsWith('/api/admin')) return route.continue();
      let p;
      try { p = req.postDataJSON(); } catch { p = {}; }
      let allow = url.origin === origin && req.method() === 'POST' && p?.user_id === user;
      if (allow && url.pathname === '/api/personalized-search') {
        const image = cleanPost(p).imageSha256;
        allow = searches > 0 && (phase === 'text' ? p.query === query && !image : phase === 'combined' ? p.query === query && image === photoHash : ['personal-outfit', 'demo-captures'].includes(phase) ? !p.query && image === photoHash : false);
        if (allow) searches--;
      } else if (allow && url.pathname === '/api/onboarding') {
        allow = !p.description || (phase.startsWith('onboarding') && p.description === description && analyses > 0);
        if (allow && p.description) analyses--;
      } else if (allow && url.pathname === '/api/explain-results') {
        allow = phase.startsWith('explain') && explanations > 0;
        if (allow) explanations--;
      } else if (allow && url.pathname === '/api/events') {
        allow = ['personal-outfit', 'demo-captures'].includes(phase) && p.event_type === 'outfit_pick';
      } else if (allow) {
        allow = ['/api/onboarding/select', '/api/budget-set', '/api/outfit/swap'].includes(url.pathname);
      }
      if (allow) return route.continue();
      evidence.blocked.push({ path: url.pathname, method: req.method(), input: cleanPost(p) });
      return route.abort('blockedbyclient');
    });
    page = await context.newPage();
    page.on('response', response => {
      const url = new URL(response.url());
      if (url.origin !== origin || !url.pathname.startsWith('/api/') || url.pathname.startsWith('/api/images/')) return;
      const task = (async () => {
        try {
          const request = response.request(), body = await response.json();
          evidence.responses.push({ at: new Date().toISOString(), path: url.pathname, http: response.status(), request: request.method() === 'POST' ? cleanPost(request.postDataJSON()) : Object.fromEntries(url.searchParams), body });
          persist();
        } catch { /* A cancelled obsolete request is separately observable in the UI. */ }
      })();
      inFlight.add(task); task.finally(() => inFlight.delete(task));
    });
    const wait = (pathname, predicate = () => true) => page.waitForResponse(r => new URL(r.url()).pathname === pathname && predicate(r), { timeout: 30000 });
    const waitRecommendation = scores => page.waitForResponse(async r => {
      if (new URL(r.url()).pathname !== '/api/recommend') return false;
      try { const b = await r.json(); const sum = Object.values(scores).reduce((a, b) => a + b, 0); return Object.entries(scores).every(([k,v]) => Math.abs((b.persona_scores?.[k] || 0) - v / sum) < 0.0001); } catch { return false; }
    }, { timeout: 20000 });
    const screenshot = label => page.screenshot({ path: path.join(out, label + '.png'), animations: 'disabled', fullPage: phase === 'demo-captures' });
    const getCards = () => page.locator('.product-grid .card').evaluateAll(cards => cards.map(c => ({ text: c.innerText, image: c.querySelector('img')?.getAttribute('src'), loaded: (c.querySelector('img')?.naturalWidth || 0) > 0 })));
    const settledCards = async () => {
      await page.locator('.product-grid .card').first().waitFor({ timeout: 20000 });
      await page.waitForFunction(() => { const img = document.querySelector('.product-grid .card img'); return img && img.naturalWidth > 0; }, undefined, { timeout: 15000 });
    };
    await page.goto(origin, { waitUntil: 'domcontentloaded' });
    await settledCards();
    if (phase === 'text' || phase === 'combined') {
      searches = 1;
      const response = wait('/api/personalized-search');
      await page.getByRole('textbox', { name: '찾고 싶은 옷' }).fill(query);
      if (phase === 'combined') await page.getByLabel('사진 올리기').setInputFiles(photo);
      const r = await response, body = await r.json();
      evidence.result = aiSummary(body);
      if (r.ok() && body.similarity_results?.length) {
        await page.getByRole('button', { name: '유사도순', exact: true }).click();
        await settledCards(); evidence.similarityCards = await getCards();
        await screenshot('01-similarity');
        await page.getByRole('button', { name: '개인화순', exact: true }).click();
        evidence.personalCards = await getCards();
        await screenshot('02-personal');
        check('actual search cards and both sorts', evidence.similarityCards.length > 0 && evidence.personalCards.length > 0, aiSummary(body));
      } else {
        evidence.visibleError = await page.getByRole('alert').innerText();
        await screenshot('01-search-failed');
      }
    } else if (phase.startsWith('onboarding')) {
      await page.locator('.taste').click();
      const rule = wait('/api/onboarding');
      await page.getByLabel('쇼핑 대상').selectOption('men');
      await page.getByRole('button', { name: '레귤러', exact: true }).click();
      await rule;
      await page.getByRole('status').filter({ hasText: /^저장 완료$/ }).waitFor();
      await page.getByText('내 취향을 문장으로 (선택)', { exact: true }).click();
      const result = wait('/api/onboarding', r => r.request().postDataJSON()?.description === description);
      analyses = 1;
      await page.getByLabel('내 취향을 문장으로', { exact: true }).fill(description);
      const response = await result, body = await response.json();
      evidence.result = aiSummary(body);
      const refreshed = waitRecommendation(body.persona_scores);
      await page.getByRole('status').filter({ hasText: /^저장 완료$/ }).waitFor({ timeout: 20000 });
      const refreshedBody = await (await refreshed).json();
      evidence.appliedRecommendation = { request_id: refreshedBody.request_id, persona_scores: refreshedBody.persona_scores, first_id: refreshedBody.recommendations[0].item_id };
      evidence.beforeReload = await page.locator('.drawer').innerText();
      evidence.inputFocusedAfterResponse = await page.getByLabel('내 취향을 문장으로', { exact: true }).evaluate(e => e === document.activeElement);
      await screenshot('01-analysis-saved');
      await page.keyboard.press('Escape');
      await settledCards(); evidence.recommendedCards = await getCards();
      await screenshot('02-applied-recommendation');
      const features = wait('/api/features/' + user);
      const refreshedAfterReload = waitRecommendation(body.persona_scores);
      await page.reload({ waitUntil: 'domcontentloaded' });
      const saved = await (await features).json();
      evidence.restoredRecommendation = await (await refreshedAfterReload).json();
      await page.locator('.taste').click();
      await page.getByRole('status').filter({ hasText: /^저장된 취향$/ }).waitFor();
      evidence.afterReload = await page.locator('.drawer').innerText();
      evidence.restored = saved;
      const matches = Object.entries(body.persona_scores || {}).every(([key, val]) => Math.abs(saved.features?.persona_scores?.[key] - val) < 0.001);
      check('analysis ratios persisted and restored', matches && Object.keys(body.persona_scores || {}).length === 6);
      check('target and fit restored', saved.features?.preferences?.target_audience === 'men' && saved.features?.preferences?.preferred_fit === 'regular');
      await screenshot('03-restored');
    } else if (phase.startsWith('explain')) {
      evidence.product = (await getCards())[0];
      if (phase.endsWith('-cache')) {
        const previous = JSON.parse(fs.readFileSync(path.join(base, 'explain/verification.json')));
        assert(evidence.product.image === previous.product.image, 'different recommendation requires a separate generation budget');
      }
      explanations = 1;
      const result = wait('/api/explain-results');
      await page.locator('.product-grid .card').first().getByRole('button', { name: '이유 문장 보기', exact: true }).click();
      const response = await result, body = await response.json();
      evidence.result = aiSummary(body);
      await page.locator('.product-grid .card .explanation').first().waitFor();
      evidence.displayedExplanation = await page.locator('.product-grid .card .explanation').first().innerText();
      check('generation source or template is honestly labelled', body.reason_source === 'template' ? evidence.displayedExplanation.includes('규칙 문장') : evidence.displayedExplanation.includes('AI 문장'));
      await screenshot('01-explanation');
    } else {
      const personas = evidence.responses.find(r => r.path === '/api/personas')?.body.personas;
      assert(personas);
      searches = 1;
      let response = wait('/api/personalized-search');
      await page.getByLabel('사진 올리기').setInputFiles(photo);
      evidence.initialPhoto = await (await response).json();
      evidence.profiles = [];
      for (const key of phase === 'personal-outfit' ? ['value', 'quality'] : []) {
        const index = personas.findIndex(p => p.key === key || p.key.includes(key));
        assert(index >= 0, 'registry key absent: ' + key);
        await page.locator('.taste').click();
        searches = 1;
        response = wait('/api/personalized-search');
        await page.locator('.persona-range input').nth(index).press('End');
        const body = await (await response).json();
        const displayed = await page.locator('.drawer').innerText();
        await page.keyboard.press('Escape');
        await page.getByRole('button', { name: '개인화순', exact: true }).click();
        await settledCards();
        evidence.profiles.push({ key: personas[index].key, displayed, response: body, cards: await getCards() });
        await screenshot('0' + evidence.profiles.length + '-persona-' + key);
      }
      await page.getByRole('button', { name: '유사도순', exact: true }).click();
      if (phase === 'demo-captures') { await settledCards(); await screenshot('01-photo'); }
      const anchorCard = page.locator('.product-grid .card').filter({ has: page.locator('img[src*="/5339819?"]') });
      check('demo anchor is present in same photo candidate set', await anchorCard.count() === 1);
      response = wait('/api/budget-set');
      await anchorCard.getByRole('button', { name: /이 옷으로 코디/ }).click();
      const fixed = await (await response).json();
      evidence.outfit = fixed;
      check('fixed photo item remains in every returned set', fixed.sets?.length > 0 && fixed.sets.every(set => set.some(i => i.item_id === '5339819' && i.locked)));
      check('all backend outfit totals agree with prices', fixed.sets.every(set => set.reduce((s, i) => s + i.price, 0) === set[0].set_total_price));
      await page.locator('.set-tabs button').nth(1).click();
      if (phase === 'demo-captures') await page.waitForFunction(() => [...document.querySelectorAll('.outfit-grid img')].every(img => img.naturalWidth > 0), undefined, { timeout: 20000 });
      await screenshot('03-fixed-outfit');
      response = wait('/api/outfit/swap');
      await page.locator('.outfit-grid').getByRole('button', { name: '다른 옷으로', exact: true }).first().click();
      const swap = await (await response).json(); evidence.swap = swap;
      check('real replacement alternatives', swap.alternatives?.length > 0);
      await page.locator('.alternative-grid').getByRole('button', { name: '이 옷으로 교체', exact: true }).first().click();
      evidence.afterSwap = await page.locator('.outfit-grid').innerText();
      evidence.afterSwapImages = await page.locator('.outfit-grid img').evaluateAll(imgs => imgs.map(i => i.getAttribute('src')));
      check('replaced item and fixed anchor both displayed', evidence.afterSwapImages.some(s => s.includes('/5339819?')) && evidence.afterSwapImages.some(s => s.includes('/' + swap.alternatives[0].item_id + '?')));
      evidence.visibleTotal = await page.locator('.budget-summary').innerText().catch(() => null);
      if (phase === 'demo-captures') await page.waitForFunction(() => [...document.querySelectorAll('.outfit-grid img')].every(img => img.naturalWidth > 0), undefined, { timeout: 20000 });
      await screenshot('04-replaced-outfit');
    }
    if (phase.endsWith('-cache') || phase === 'onboarding-followthrough') check('success cache without additional provider call', evidence.result?.calls === 0 && (evidence.result?.applicationCacheHit || evidence.result?.records?.some(r => r.status === 'cache')));
    await Promise.allSettled([...inFlight]);
    evidence.completed = true;
  } catch (error) {
    if (page) await page.screenshot({ path: path.join(out, 'failure.png'), animations: 'disabled' }).catch(() => {});
    throw error;
  } finally { await browser.close(); }
}
main().catch(error => { evidence.error = String(error.message).slice(0, 1200); process.exitCode = 1; }).finally(() => {
  if (begun) persist();
  console.log(JSON.stringify({ evidence: out, completed: evidence.completed, result: evidence.result, checks: evidence.checks, error: evidence.error }));
});
