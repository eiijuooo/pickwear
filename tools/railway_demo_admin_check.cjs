// Authenticated public HTTPS Streamlit actions; no onboarding AI, CT or simulator execution.
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('../tmp/v1-browser-deps/node_modules/playwright');
const base = path.resolve(__dirname, '../tmp/railway-20261123/demo-final');
const out = path.join(base, 'admin-https-' + Date.now());
fs.mkdirSync(out);
const origin = 'https://dashboard-production-c9bab703.up.railway.app';
const evidence = { origin, scope: 'Actual authenticated HTTPS Edge / Streamlit / production gateway', checks: [], testUser: 'dash-railway-final-20261123', responses: {} };
const expect = (name, pass) => { evidence.checks.push({ name, pass: Boolean(pass) }); if (!pass) throw Error(name); };
async function downloaded(page, label) {
  const summary = page.locator('summary').filter({ hasText: label }).filter({ visible: true });
  await summary.waitFor({ timeout: 45000 });
  const details = summary.locator('xpath=..');
  if ((await details.getAttribute('open')) === null) await summary.click();
  const [download] = await Promise.all([page.waitForEvent('download', { timeout: 20000 }), details.getByRole('button', { name: '응답 원본 다운로드', exact: true }).click()]);
  const chunks = [];
  for await (const chunk of await download.createReadStream()) chunks.push(chunk);
  return JSON.parse(Buffer.concat(chunks).toString('utf8'));
}
async function main() {
  const raw = fs.readFileSync(path.resolve(__dirname, '../data/runtime/railway-20261123/dashboard-access.env'), 'utf8');
  const password = raw.match(/^DASHBOARD_SITE_PASSWORD=([^\r\n]+)$/m)?.[1];
  if (!password) throw Error('private dashboard authentication unavailable');
  const browser = await chromium.launch({ executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', headless: true });
  let page;
  try {
    const context = await browser.newContext({ viewport: { width: 1600, height: 1100 }, acceptDownloads: true, serviceWorkers: 'block', httpCredentials: { username: 'operator', password, origin } });
    page = await context.newPage();
    await page.goto(origin, { waitUntil: 'domcontentloaded' });
    const tab = name => page.getByRole('tab', { name, exact: true });
    const button = name => page.getByRole('button', { name, exact: true });
    const screenshot = name => page.screenshot({ path: path.join(out, name + '.png'), animations: 'disabled' });
    await tab('추천·페르소나').waitFor({ timeout: 40000 });
    evidence.tabs = await page.getByRole('tab').allTextContents();
    if (process.argv[2] !== 'outfit-metrics') {
    await tab('추천·페르소나').click();
    await button('추천 실행').waitFor({ timeout: 45000 });
    await page.getByRole('textbox', { name: '비교 식별자 (preview_id)', exact: true }).fill(evidence.testUser);
    const count = page.getByRole('spinbutton', { name: '추천 수 top_n', exact: true });
    await count.fill('5'); await count.press('Tab');
    await button('추천 실행').click();
    const preview = await downloaded(page, '추천 점수·후보 근거·trace');
    evidence.responses.preview = preview;
    expect('real preview scores and trace', preview.catalog_version === 'v20261119-2200' && preview.recommendations?.length === 5 && preview.recommendations.every(r => Number.isFinite(r.rank_score)) && preview.trace?.length > 0);
    expect('preview no-record contract', preview.snapshot?.available && Object.values(preview.side_effects || {}).length > 0 && Object.values(preview.side_effects).every(v => v === false));
    await screenshot('01-preview');
    }
    await tab('코디').click();
    await button('코디 생성').waitFor({ timeout: 45000 });
    await page.getByRole('textbox', { name: '검수 사용자', exact: true }).fill(evidence.testUser);
    await page.getByRole('textbox', { name: '고정 상품 ID', exact: true }).fill('5339819');
    await button('코디 생성').click();
    const fixed = await downloaded(page, '코디 전체 세트·점수·trace');
    evidence.responses.outfit = fixed;
    expect('fixed actual photo item in each outfit', fixed.sets?.length > 0 && fixed.sets.every(set => set.some(i => i.item_id === '5339819' && i.locked)));
    expect('actual price totals', fixed.sets.every(set => set.reduce((sum, i) => sum + i.price, 0) === set[0].set_total_price));
    await button('슬롯 교체 대안 · 더 보기').click();
    const swap = await downloaded(page, '교체 금액·점수 변화·trace');
    evidence.responses.swap = swap;
    expect('real replacement alternatives and price differences', swap.alternatives?.length > 0 && swap.alternatives.every(i => i.item_id !== '5339819' && Number.isFinite(i.delta_price)));
    await screenshot('02-outfit-swap');
    await tab('지표').click();
    const ab = await downloaded(page, 'A/B 전체 설정·결과');
    evidence.responses.metrics = ab;
    expect('actual report version and policy', ab.report_catalog_version === 'v20261119-2200' && ab.same_catalog && ab.metadata?.policy_version === 'v1-no-newness-20261119');
    await screenshot('03-metrics');
    expect('six tabs and no Streamlit exception', evidence.tabs.length === 6 && await page.getByTestId('stException').count() === 0);
    evidence.pass = true;
  } catch (error) {
    if (page) await page.screenshot({ path: path.join(out, 'failure.png') }).catch(() => {});
    throw error;
  } finally { await browser.close(); }
}
main().catch(error => { evidence.error = String(error.message).slice(0, 1200); process.exitCode = 1; }).finally(() => {
  fs.writeFileSync(path.join(out, 'verification.json'), JSON.stringify(evidence, null, 2));
  console.log(JSON.stringify({ evidence: out, pass: evidence.pass, checks: evidence.checks, error: evidence.error }));
});
