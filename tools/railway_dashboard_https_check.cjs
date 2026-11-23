// External login check using isolated Edge contexts and the real Streamlit dashboard.
const fs = require('node:fs');
const path = require('node:path');
const { randomBytes } = require('node:crypto');
const { chromium } = require('../tmp/v1-browser-deps/node_modules/playwright');

const origin = new URL(process.argv[2]).origin;
const customer = 'https://frontend-production-4a46f225.up.railway.app';
const state = path.resolve(__dirname, '../data/runtime/railway-20261123');
const output = path.resolve(__dirname, '../tmp/railway-20261123/ai-followup/admin-https-' + Date.now());
const evidence = { origin, customer, checks: [], tabs: [], sockets: [] };

function variable(file, name) {
  const raw = fs.readFileSync(path.join(state, file), 'utf8').replace(/^\uFEFF/, '');
  const entry = raw.split(/\r?\n/).find(line => line.startsWith(name + '='));
  if (!entry) throw Error(`Private credential file is missing ${name}`);
  return entry.slice(name.length + 1);
}

const operatorPassword = variable('dashboard-access.env', 'DASHBOARD_SITE_PASSWORD');
const viewerPassword = variable('demo-access.env', 'DEMO_PASSWORD');
const expectedTabs = ['데이터 파이프라인', '검색', '추천·페르소나', '코디', '지표', '운영'];

function check(name, pass, detail) {
  evidence.checks.push({ name, pass: Boolean(pass), detail });
  if (!pass) throw Error(name);
}

async function test(browser) {
  if (origin === customer || !/^https:\/\/[a-z0-9-]+\.up\.railway\.app$/.test(origin)) {
    throw Error('Expected the dedicated Railway HTTPS dashboard origin');
  }
  const guest = await browser.newContext({ serviceWorkers: 'block' });
  const start = await guest.request.get(origin + '/');
  check('anonymous HTTPS login challenge', start.status() === 401 && /^Basic /i.test(start.headers()['www-authenticate'] || ''), start.status());
  const anonymousPage = await guest.newPage();
  let anonymousNavigation;
  try {
    anonymousNavigation = (await anonymousPage.goto(origin + '/', { waitUntil: 'domcontentloaded', timeout: 15000 }))?.status();
  } catch (error) {
    if (!/ERR_INVALID_AUTH_CREDENTIALS|ERR_HTTP_RESPONSE_CODE_FAILURE/.test(error.message)) throw error;
    anonymousNavigation = 'Chromium rejected navigation without credentials';
  }
  check('fresh browser cannot open dashboard without login', await anonymousPage.getByRole('tab').count() === 0 &&
    (anonymousNavigation === 401 || typeof anonymousNavigation === 'string'), anonymousNavigation);
  const websocket = await guest.request.get(origin + '/_stcore/stream', { headers: {
    Connection: 'Upgrade', Upgrade: 'websocket', Origin: origin, 'Sec-WebSocket-Version': '13',
    'Sec-WebSocket-Key': randomBytes(16).toString('base64'),
  } });
  check('anonymous WebSocket upgrade denied', websocket.status() === 401, websocket.status());
  const config = await guest.request.get(origin + '/_stcore/host-config');
  check('anonymous Streamlit config denied', config.status() === 401, config.status());
  const readiness = await guest.request.get(origin + '/_stcore/health');
  check('unauthenticated readiness is only Streamlit status', readiness.status() === 200 && (await readiness.text()).trim() === 'ok', readiness.status());
  await guest.close();

  const viewer = await browser.newContext({ httpCredentials: { username: 'viewer', password: viewerPassword } });
  const denied = await viewer.request.get(origin + '/');
  check('customer credentials do not authenticate on admin origin', denied.status() === 401, denied.status());
  const original = await viewer.request.get(customer + '/');
  const adminApi = await viewer.request.get(customer + '/api/admin/stats');
  check('original customer HTTPS and admin API block', original.status() === 200 && adminApi.status() === 404, { customer: original.status(), admin: adminApi.status() });
  await viewer.close();

  const operator = await browser.newContext({ httpCredentials: { username: 'operator', password: operatorPassword, origin },
    serviceWorkers: 'block', viewport: { width: 1600, height: 1050 } });
  try {
    const page = await operator.newPage();
    page.on('websocket', socket => {
      const url = new URL(socket.url());
      evidence.sockets.push({ protocol: url.protocol, host: url.host, path: url.pathname });
    });
    const response = await page.goto(origin + '/', { waitUntil: 'domcontentloaded' });
    check('operator logs in with separate credential', response?.status() === 200, response?.status());
    const tabs = page.getByRole('tab');
    await tabs.first().waitFor({ timeout: 35000 });
    const names = await tabs.allTextContents();
    check('six real Streamlit tabs rendered over secure websocket', JSON.stringify(names) === JSON.stringify(expectedTabs) &&
      evidence.sockets.some(socket => socket.protocol === 'wss:' && socket.host === new URL(origin).host && socket.path === '/_stcore/stream'), names);

    const markers = ['S1~S8 처리 기록', '조건 일치 기반 검색 평가', '규칙·최종 점수 비교 실행', '코디 생성', 'A/B 전체 설정·결과', '사용 원장 / 한도'];
    for (let i = 0; i < names.length; i++) {
      await tabs.nth(i).click();
      const panel = page.getByRole('tabpanel').filter({ visible: true });
      await panel.getByText(markers[i], { exact: true }).first().waitFor({ timeout: 45000 });
      await page.waitForFunction(() => document.querySelectorAll('[data-testid="stSkeleton"]').length === 0, { timeout: 45000 });
      evidence.tabs.push({ name: names[i], marker: markers[i] });
      if (i === 0) {
        const values = await panel.getByTestId('stMetricValue').allTextContents();
        check('live published catalog counts', values.includes('10,410') && values.includes('10,246') && values.includes('10,229'), values);
        await page.screenshot({ path: path.join(output, '01-catalog.png'), animations: 'disabled' });
      }
      if (i === 4) {
        const report = await panel.getByText(/ab-20261119-134004-7e7b7449/).first().innerText();
        check('live dashboard loads existing evaluation with actual catalog', report.includes('v20261119-2200'), report);
        await page.screenshot({ path: path.join(output, '02-metrics.png'), animations: 'disabled' });
      }
    }
    check('no Streamlit exception after rendering each tab', await page.getByTestId('stException').count() === 0);
    evidence.pass = true;
  } finally {
    await operator.close();
  }
}

fs.mkdirSync(output, { recursive: true });
(async () => {
  const browser = await chromium.launch({ executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', headless: true });
  try {
    await test(browser);
  } finally {
    await browser.close();
  }
})().catch(error => {
  evidence.error = String(error.message).replaceAll(operatorPassword, '[REDACTED]').replaceAll(viewerPassword, '[REDACTED]').slice(0, 1000);
  process.exitCode = 1;
}).finally(() => {
  fs.writeFileSync(path.join(output, 'verification.json'), JSON.stringify(evidence, null, 2));
  console.log(JSON.stringify({ evidence: output, pass: evidence.pass === true, checks: evidence.checks, error: evidence.error }));
});
