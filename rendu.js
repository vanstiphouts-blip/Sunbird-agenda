#!/usr/bin/env node
/* Ouvre une page dans un vrai navigateur, attend qu'elle se remplisse et rend son HTML en JSON.
 * robots.txt a été vérifié par recolte.py ; l'agent est le nôtre, annoncé comme tel. */
const UA = "sunbird-agenda/1.0 (agenda pour l'app Sunbird; https://github.com/vanstiphouts-blip/sunbird-agenda)";
const { chromium } = require(process.env.PW_PATH || '/home/claude/.npm-global/lib/node_modules/@playwright/mcp/node_modules/playwright-core');
(async () => {
  const nav = await chromium.launch({ executablePath: process.env.CHROME_PATH || '/opt/pw-browsers/chromium-1243/chrome-linux64/chrome', args: ['--no-sandbox'] });
  let o = { code: 0, url: process.argv[2], html: '' };
  try {
    const p = await nav.newPage({ userAgent: UA, viewport: { width: 1280, height: 1800 } });
    const r = await p.goto(process.argv[2], { waitUntil: 'domcontentloaded', timeout: 45000 });
    try { await p.waitForLoadState('networkidle', { timeout: 20000 }); } catch (e) {}
    for (let i = 0; i < 6; i++) { await p.evaluate(() => window.scrollTo(0, document.body.scrollHeight)); await p.waitForTimeout(900); }
    o = { code: r ? r.status() : 0, url: p.url(), html: await p.content() };
  } catch (e) { o.erreur = String(e).slice(0, 160); }
  process.stdout.write(JSON.stringify(o), () => { nav.close().finally(() => process.exit(0)); });
})();
