// Private Railway Streamlit through authenticated SSH, not local operating 8501.
const fs = require('node:fs'), path = require('node:path');
const { chromium } = require('../tmp/v1-browser-deps/node_modules/playwright');
const out = path.resolve(__dirname, '../tmp/railway-20261123/dashboard-' + Date.now());
fs.mkdirSync(out, { recursive: true });
const result = { scope: 'Railway dashboard via account-authenticated SSH loopback tunnel', tabs: [], errors: [], failedRequests: [] };
(async () => {
  const browser = await chromium.launch({ executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1600, height: 1100 } });
    page.on('pageerror', e => result.errors.push(e.message));
    page.on('requestfailed', r => result.failedRequests.push({ path: new URL(r.url()).pathname, error: r.failure()?.errorText }));
    await page.goto('http://127.0.0.1:18551/', { waitUntil: 'domcontentloaded' });
    await page.getByRole('tab').first().waitFor({ timeout: 30000 });
    const names = await page.getByRole('tab').allTextContents();
    for (let i = 0; i < names.length; i++) {
      await page.getByRole('tab').nth(i).click();
      await page.waitForTimeout(1200);
      if (i === 2) await page.getByRole('button', { name: '규칙·최종 점수 비교 실행', exact: true }).waitFor({ timeout: 45000 });
      if (i === 3) await page.getByRole('button', { name: '코디 생성', exact: true }).waitFor({ timeout: 45000 });
      await page.waitForFunction(() => document.querySelectorAll('[data-testid="stSkeleton"]').length === 0, { timeout: 45000 });
      await page.waitForTimeout(1500);
      const panel = page.getByRole('tabpanel').filter({ visible: true });
      const text = await panel.innerText();
      result.tabs.push({ name: names[i], text, errorElements: await page.locator('[data-testid="stException"]').count(), missingSubmitWarning: text.includes('Missing Submit Button') });
      await page.screenshot({ path: path.join(out, `${i + 1}-tab.png`), fullPage: true });
    }
    result.versionVisible = (await page.locator('body').innerText()).includes('v20261119-2200');
    result.pass = result.tabs.length === 6 && result.tabs.every(t => t.errorElements === 0 && !t.missingSubmitWarning) && result.errors.length === 0;
  } finally { await browser.close(); }
})().catch(error => { result.error = String(error.stack); process.exitCode = 1; })
  .finally(() => {
    fs.writeFileSync(path.join(out, 'verification.json'), JSON.stringify(result, null, 2));
    console.log(JSON.stringify({ evidence: out, pass: result.pass || false, error: result.error }));
  });
