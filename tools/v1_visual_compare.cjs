// Visual-only replay; live gateway access is restricted to GET /api/images/{id}.
const fs = require('node:fs'), path = require('node:path'), http = require('node:http'), crypto = require('node:crypto');
const { chromium } = require('../tmp/v1-browser-deps/node_modules/playwright');
const esbuild = require('../frontend/node_modules/esbuild');
const ROOT = path.resolve(__dirname, '..'), REF = path.join(ROOT, 'tmp/v1-polish/reference');
const OUT = path.join(ROOT, 'evaluation/reports/v1_visual_' + new Date().toISOString().replace(/[:.]/g, '-'));
const EDGE = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
const HASH = b => crypto.createHash('sha256').update(b).digest('hex');
const rows = fs.readFileSync(path.join(ROOT, 'evaluation/reports/v1_verify_20261119_184850/isolated_http.jsonl'), 'utf8').trim().split('\n').map(JSON.parse);
const response = n => structuredClone(rows.find(r => r.name === n).response);
const proof = { scope: 'replay API + live GET images + Google Fonts, no operational state requests', images: [], blocked: [], captures: [], errors: [] };
fs.mkdirSync(OUT, { recursive: true });
esbuild.buildSync({ entryPoints: [path.join(REF, 'src/main.tsx')], bundle: true, outdir: path.join(REF, 'dist'), nodePaths: [path.join(ROOT, 'frontend/node_modules')], jsx: 'automatic', define: { 'process.env.NODE_ENV': '"production"' } });
const files = new Map([['/ref/', Buffer.from('<html><meta charset="UTF-8"><div id="root"></div><link rel="stylesheet" href="/ref/main.css"><script src="/ref/main.js"></script></html>')]]);
for (const [prefix, dir] of [['/ref/', path.join(REF, 'dist')], ['/', path.join(ROOT, 'frontend/dist')]]) {
  for (const n of fs.readdirSync(dir, { recursive: true })) if (fs.statSync(path.join(dir, n)).isFile()) files.set(prefix + n.replaceAll('\\', '/'), fs.readFileSync(path.join(dir, n)));
}
files.set('/', files.get('/index.html'));
const server = http.createServer((req, res) => {
  const b = files.get(req.url); if (!b) { res.writeHead(404); return res.end(); }
  res.setHeader('Content-Type', req.url.endsWith('.js') ? 'text/javascript' : req.url.endsWith('.css') ? 'text/css' : 'text/html; charset=utf-8'); res.end(b);
});
let browser;
(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const origin = `http://127.0.0.1:${server.address().port}`;
  browser = await chromium.launch({ executablePath: EDGE, headless: true });
  const context = await browser.newContext({ viewport: { width: 1600, height: 1000 }, deviceScaleFactor: 1, serviceWorkers: 'block' });
  proof.browser = browser.version(); proof.origin = origin;
  await context.route('**/*', async route => {
    const url = new URL(route.request().url());
    if (['fonts.googleapis.com', 'fonts.gstatic.com'].includes(url.hostname)) return route.continue();
    if (url.origin !== origin) { proof.blocked.push(url.origin + url.pathname); return route.abort(); }
    if (!url.pathname.startsWith('/api/')) return files.has(url.pathname) ? route.continue() : route.abort();
    if (/^\/api\/images\/[0-9]+$/.test(url.pathname) && route.request().method() === 'GET') {
      const upstream = await fetch('http://127.0.0.1:3000' + url.pathname + '?size=thumb');
      const bytes = Buffer.from(await upstream.arrayBuffer());
      proof.images.push({ path: url.pathname, status: upstream.status, bytes: bytes.length, sha256: HASH(bytes), contentType: upstream.headers.get('content-type') });
      return route.fulfill({ status: upstream.status, contentType: upstream.headers.get('content-type') || 'application/octet-stream', body: bytes });
    }
    let data;
    if (url.pathname === '/api/personas') data = response('personas');
    else if (url.pathname.startsWith('/api/features/')) data = response('features clear');
    else if (url.pathname === '/api/recommend') data = response('recommend');
    else if (url.pathname === '/api/budget-set') data = response('anchor top');
    else if (url.pathname === '/api/events') data = { stored: true, trace: [], request_id: 'visual-replay', catalog_version: 'v20261116-0441' };
    else { proof.blocked.push(url.pathname); return route.abort(); }
    return route.fulfill({ json: data });
  });
  const page = await context.newPage();
  page.on('pageerror', e => proof.errors.push(String(e)));
  const capture = async (name, selectors) => {
    if (name.startsWith('reference-')) await page.locator('#switch').evaluate(e => e.style.setProperty('display', 'none', 'important'));
    await page.evaluate(() => document.fonts.ready);
    await page.waitForTimeout(800);
    const metrics = await page.evaluate(selectors => ({ fonts: [...document.fonts].map(f => ({ family: f.family, status: f.status })),
      images: [...document.images].map(i => ({ src: i.getAttribute('src'), complete: i.complete, naturalWidth: i.naturalWidth })),
      boxes: selectors.map(selector => { const e = document.querySelector(selector); if (!e) return { selector, absent: true };
        const r = e.getBoundingClientRect(), s = getComputedStyle(e); return { selector, x: r.x, y: r.y, width: r.width, height: r.height,
          font: s.fontFamily, fontSize: s.fontSize, color: s.color, background: s.backgroundColor, padding: s.padding, gap: s.gap, objectFit: s.objectFit, boxSizing: s.boxSizing }; }) }), selectors);
    proof.captures.push({ name, ...metrics }); await page.screenshot({ path: path.join(OUT, name + '.png'), fullPage: true });
  };
  await page.goto(origin + '/ref/');
  // Preview menu belongs only to the archived reference; omit its height for comparison.
  await page.addStyleTag({ content: '#switch{display:none}' });
  await capture('reference-find', ['.pw-style-003', '.pw-style-006', '.pw-style-019', 'h1', 'article', 'img']);
  await page.locator('#switch button[data-screen="Board"]').evaluate(e => e.click());
  await capture('reference-board', ['h1', 'main', 'article', 'img']);
  await page.locator('#switch button[data-screen="Drawer"]').evaluate(e => e.click());
  await capture('reference-drawer', ['.drawer-wrapper', 'h1', 'h2']);
  await page.goto(origin);
  await page.locator('.product-grid .card').first().waitFor();
  await capture('app-find', ['.header-inner', '.searchbox', 'main', 'h1', '.card', '.photo', '.photo img', '.trace-panel']);
  await page.locator('.taste').click();
  await capture('app-drawer', ['.drawer', 'h2', '.persona-range']);
  await page.keyboard.press('Escape');
  await page.getByRole('spinbutton', { name: '예산 원' }).fill('500000');
  const name = response('anchor top').sets[0].find(i => i.locked).name;
  await page.locator('.product-grid .card').filter({ has: page.getByRole('heading', { name, exact: true }) }).getByRole('button', { name: '이 옷으로 코디 ↗' }).click();
  await page.locator('.set-tabs button').first().waitFor();
  await capture('app-board', ['main', '.budget-summary', '.set-tabs', '.outfit-grid .card', '.photo', '.trace-panel']);
})().catch(e => { proof.failure = String(e.stack); process.exitCode = 1; }).finally(async () => {
  if (browser) await browser.close(); server.close();
  fs.writeFileSync(path.join(OUT, 'comparison.json'), JSON.stringify(proof, null, 2));
  console.log(JSON.stringify({ out: OUT, failure: proof.failure, images: proof.images.length, captures: proof.captures.length }));
});
