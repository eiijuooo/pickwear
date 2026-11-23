const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('../tmp/v1-browser-deps/node_modules/playwright');

const origin = 'https://frontend-production-4a46f225.up.railway.app';
const catalog = 'v20261119-2200';
const run = 'railway-demo-20261123';
const photo = process.argv[2];
const allowedLimits = { generation: process.argv[3], embedding: process.argv[4] };
const id = `railway-photo-verify-${crypto.randomUUID()}`;
const evidenceRoot = path.join(__dirname, '../tmp/railway-20261123/ai-followup/photo-recheck');
const out = path.join(evidenceRoot, 'browser-' + Date.now());
const credentials = path.join(__dirname, '../data/runtime/railway-20261123/demo-access.env');
const searchPath = '/api/personalized-search';
const focusStages = new Set(['upload_validation', 'upload', 'Q2', 'Q3', 'Q4', 'Q5', 'Q6', 'Q7', 'Q8', 'search', 'ai_ledger']);
const evidence = { origin, catalog, id, inputFilename: path.basename(photo || ''), attempts: [], blocked: [], authorizedPhotoCalls: 1 };

const select = (row, keys) => Object.fromEntries(keys.filter(k => k in row).map(k => [k, row[k]]));
const digest = data => crypto.createHash('sha256').update(data).digest('hex');

async function main() {
  assert(photo && /^\d+$/.test(allowedLimits.generation) && /^\d+$/.test(allowedLimits.embedding));
  const photoHash = digest(fs.readFileSync(photo));
  assert(photoHash === '3fe20c17667c282b0d3f31ee67a9b1db03e8468a33725584dff2d8525a01a24c', 'only the approved photo is permitted');
  const auth = JSON.parse(fs.readFileSync(path.join(evidenceRoot, 'additional-authorization.json')));
  assert(auth.embedding_additional === 1 && auth.generation_additional === 0 && String(auth.cumulative_embedding_cap) === allowedLimits.embedding);
  fs.writeFileSync(path.join(evidenceRoot, 'browser-started.json'), JSON.stringify({ at: new Date().toISOString(), id, photoHash, out }), { flag: 'wx' });
  evidence.inputSha256 = photoHash;
  const raw = fs.readFileSync(credentials, 'utf8').replace(/^\uFEFF/, '');
  const password = raw.match(/^DEMO_PASSWORD=([^\r\n]+)$/m)?.[1];
  assert(Boolean(password), 'private demo authentication file unavailable');
  const browser = await chromium.launch({ executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', headless: true });
  try {
    const context = await browser.newContext({ viewport: { width: 1600, height: 1000 }, serviceWorkers: 'block', httpCredentials: { username: 'viewer', password, origin } });
    const health = await context.request.get(origin + '/health', { maxRetries: 0, timeout: 12000 });
    const body = await health.json();
    const config = body.ai_configuration;
    evidence.preflight = { http: health.status(), status: body.status, catalogVersion: body.catalog_version, ai: config };
    assert(health.ok() && body.status === 'ok' && body.catalog_version === catalog && config.ai_disabled === false && config.key_status === 'present');
    assert(config.usage_policy.run_id === run && config.usage_policy.generation_limit === allowedLimits.generation && config.usage_policy.embedding_limit === allowedLimits.embedding, 'session limits differ from approved values');
    await context.addInitScript(user => { localStorage.setItem('customer_user_id', user); }, id);
    let permit = false;
    await context.route('**/*', async route => {
      const request = route.request();
      const url = new URL(request.url());
      if (url.origin === origin && request.method() === 'GET') return route.continue();
      if (url.origin === origin && url.pathname === searchPath && request.method() === 'POST' && permit) {
        const posted = request.postDataJSON();
        evidence.searchConditions = { target_audience: posted.target_audience, top_k: posted.top_k, personalization_weight: posted.personalization_weight };
        if (posted.user_id === id && !posted.query && posted.image_base64 && digest(Buffer.from(posted.image_base64, 'base64')) === photoHash) {
          permit = false;
          return route.continue();
        }
      }
      evidence.blocked.push({ method: request.method(), path: url.pathname });
      return route.abort('blockedbyclient');
    });

    const page = await context.newPage();
    await page.goto(origin, { waitUntil: 'domcontentloaded' });
    async function upload(label, requireCache) {
      const input = page.getByLabel('사진 올리기');
      assert((await page.getByRole('textbox', { name: '찾고 싶은 옷' }).inputValue()) === '');
      const pending = page.waitForResponse(r => new URL(r.url()).pathname === searchPath && r.request().method() === 'POST', { timeout: 16000 });
      const start = Date.now();
      permit = true;
      await input.setInputFiles(photo);
      const response = await pending;
      const result = await response.json();
      const search = {
        label, wallMs: Date.now() - start, http: response.status(), requestId: result.request_id,
        catalog: result.catalog_version, mode: result.search_mode, parsed: result.parsed_query,
        providerCalls: result.ai?.provider_calls, countSource: result.ai?.count_source,
        degraded: result.degraded, uploadId: result.upload_id, error: result.error,
        records: result.ai?.records?.map(row => select(row, ['point', 'kind', 'status', 'provider_calls', 'reason', 'failure_category', 'requested_model', 'response_model', 'timeout_seconds', 'provider_timing', 'wait_ms', 'provider_ms', 'elapsed_ms', 'usage', 'provider_error', 'error_phase'])),
        trace: result.trace?.filter(row => focusStages.has(row.stage)).map(row => select(row, ['stage', 'status', 'source', 'in', 'out', 'ms', 'note', 'search_mode', 'attempts', 'upstream_request_id'])),
        products: result.similarity_results?.map(row => select(row, ['item_id', 'name', 'brand', 'price', 'category_l2', 'image_url', 'score', 'score_components'])),
      };
      evidence.attempts.push(search);
      if (response.ok() && search.products?.length > 0) {
        await page.getByRole('heading', { name: /^사진 검색 결과/ }).waitFor();
        await page.getByRole('button', { name: '유사도순', exact: true }).click();
        const first = search.products[0].item_id;
        await page.waitForFunction(item => {
          const img = document.querySelector('.product-grid .card img');
          return img && img.currentSrc.includes(`/api/images/${item}?`) && img.naturalWidth > 0;
        }, first, { timeout: 15000 });
        search.actualCards = await page.locator('.product-grid .card').count();
        search.renderedImages = await page.locator('.product-grid .card img').evaluateAll(imgs => imgs.map(img => ({ src: img.getAttribute('src'), width: img.naturalWidth, height: img.naturalHeight, complete: img.complete })));
        const local = JSON.parse(fs.readFileSync(path.join(evidenceRoot, '../photo-local-read-only.json')));
        assert(local.photo_sha256 === photoHash && local.catalog === catalog);
        const localIds = local.results.map(row => row.item_id);
        const actualIds = search.products.map(row => row.item_id);
        search.localComparison = { localScope: local.local_scope, overlap: actualIds.filter(id => localIds.includes(id)).length, sameOrder: JSON.stringify(localIds) === JSON.stringify(actualIds), rows: search.products.map((row, rank) => ({ rank: rank + 1, railway: row.item_id, local: localIds[rank], same: row.item_id === localIds[rank], remoteScore: row.score, localScore: local.results[rank]?.score })) };
        if (requireCache) search.sameAsFirst = JSON.stringify(actualIds) === JSON.stringify(evidence.attempts[0].products.map(row => row.item_id));
      } else {
        await page.getByRole('alert').waitFor({ timeout: 10000 });
        search.visibleError = await page.getByRole('alert').innerText();
      }
      await page.screenshot({ path: path.join(out, label + '.png'), animations: 'disabled' });
      const a3 = search.records?.find(row => row.point === 'A3' && row.kind === 'embed_image');
      const expected = requireCache ? 0 : 1;
      search.pass = response.ok() && search.catalog === catalog && search.actualCards === 12 && Boolean(search.uploadId) && search.mode === 'vector'
        && search.trace?.some(t => t.stage === 'Q5' && t.source === 'index' && t.out > 0)
        && search.providerCalls === expected && a3?.provider_calls === expected && a3?.status === (requireCache ? 'cache' : 'ok');
      return search.pass;
    }
    if (await upload('01-photo-search', false)) {
      // Re-open the application so uploading the same bytes exercises the actual cache API.
      await page.reload({ waitUntil: 'domcontentloaded' });
      evidence.cachePass = await upload('02-photo-cache', true);
    }
    evidence.pass = evidence.attempts[0].pass === true && evidence.cachePass === true;
  } finally {
    await browser.close();
  }
}

fs.mkdirSync(out, { recursive: true });
main().catch(error => { evidence.error = String(error.message).slice(0, 700); process.exitCode = 1; }).finally(() => {
  fs.writeFileSync(path.join(out, 'verification.json'), JSON.stringify(evidence, null, 2));
  console.log(JSON.stringify({ evidence: out, pass: evidence.pass === true, attempts: evidence.attempts.map(row => select(row, ['http', 'mode', 'providerCalls', 'requestId', 'pass'])), error: evidence.error }));
});
