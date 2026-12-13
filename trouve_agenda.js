#!/usr/bin/env node
/* Trouve la page d'agenda d'un lieu en suivant sa propre navigation.
 *
 * Deviner des chemins (/fr/agenda, /programme…) echoue deux fois sur trois : beaucoup de
 * sites repondent 200 a tout, si bien que la premiere reponse gagne meme quand ce n'est pas
 * l'agenda — Wolubilis a recu un repertoire de PDF, La Venerie sa page jeune public.
 *
 * Un visiteur, lui, ouvre l'accueil et clique sur « Agenda ». C'est ce qu'on fait ici : on
 * lit les liens de navigation, on garde ceux dont le texte parle de programme, et on les
 * note selon ce qu'ils rendent vraiment — des dates, et combien.
 *
 *   node trouve_agenda.js https://www.wolubilis.be
 *   node trouve_agenda.js --salles candidats.json --sortie salles_js.json
 */
const fs = require('fs');
const https = require('https');
const { URL } = require('url');

const UA = 'sunbird-agenda/1.0 (agenda pour l\'app Sunbird; ' +
           'https://github.com/vanstiphouts-blip/sunbird-agenda)';
const PW = process.env.PW_PATH || '/home/claude/.npm-global/lib/node_modules/@playwright/mcp/node_modules/playwright-core';
const CHROME = process.env.CHROME_PATH || '/opt/pw-browsers/chromium-1243/chrome-linux64/chrome';

const DIT_AGENDA = /\b(agenda|programme|programma|programmation|saison|calendrier|calendar|concerts?|spectacles?|[ée]v[ée]nements?|events?|expositions?|affiche|a[- ]l'affiche|tickets?|billetterie|wat\s*&\s*wanneer|activit[ée]s)\b/i;
const REBUT = /\b(presse|press|contact|jobs?|emploi|newsletter|boutique|shop|don|soutien|mentions|cookies?|privacy|vie priv|plan du site|location|louer|[ée]cole|stages?)\b/i;

/* ---- robots.txt : la regle ne change pas ------------------------------------------- */
function lire(u, saut) {
  saut = saut || 0;
  return new Promise(res => {
    const q = https.get(u, { headers: { 'User-Agent': UA }, timeout: 20000 }, r => {
      if (r.statusCode >= 300 && r.statusCode < 400 && r.headers.location && saut < 4) {
        r.resume(); return res(lire(new URL(r.headers.location, u).href, saut + 1));
      }
      if (r.statusCode !== 200) { r.resume(); return res({ code: r.statusCode, txt: '' }); }
      let d = ''; r.setEncoding('utf8');
      r.on('data', c => d += c); r.on('end', () => res({ code: 200, txt: d }));
    });
    q.on('timeout', () => { q.destroy(); res({ code: 0, txt: '' }); });
    q.on('error', () => res({ code: 0, txt: '' }));
  });
}

async function regles(origine) {
  const r = await lire(origine + '/robots.txt');
  if (r.code === 401 || r.code === 403) return null;        // null = on n'y va pas
  if (r.code !== 200) return [];
  let dans = false; const out = [];
  for (const ligne of r.txt.split(/\r?\n/)) {
    const l = ligne.replace(/#.*$/, '').trim();
    const m = /^(user-agent|disallow|allow)\s*:\s*(.*)$/i.exec(l);
    if (!m) continue;
    if (/user-agent/i.test(m[1])) { dans = m[2].trim() === '*'; continue; }
    if (dans && m[2].trim()) out.push([m[1].toLowerCase(), m[2].trim()]);
  }
  return out;
}

function permis(regs, chemin) {
  if (regs === null) return false;
  let verdict = true, longueur = -1;
  for (const [cle, motif] of regs) {
    const p = motif.replace(/\*/g, '');
    if (!chemin.startsWith(p)) continue;
    if (p.length > longueur) { longueur = p.length; verdict = cle === 'allow'; }
  }
  return verdict;
}

/* ---- ce qu'une page rend vraiment --------------------------------------------------- */
const COMPTE_DATES = function () {
  const MOIS = { jan: 1, fev: 2, fév: 2, feb: 2, mar: 3, avr: 4, apr: 4, mai: 5, may: 5,
                 jun: 6, jui: 7, juil: 7, jul: 7, aug: 8, aou: 8, aoû: 8, sep: 9, oct: 10,
                 nov: 11, dec: 12, déc: 12, maa: 3, mei: 5, okt: 10 };
  const sa = s => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
  // Une page « Past events » est pleine de dates et ne sert a rien : on ne compte que
  // l'avenir. Sans quoi le score choisit les archives, qui en ont toujours davantage.
  const auj = new Date(); auj.setHours(0, 0, 0, 0);
  const an0 = auj.getFullYear();
  const date = t => {
    if (!t) return null;
    let m = /(\d{4})-(\d{2})-(\d{2})/.exec(t);
    if (m) return new Date(+m[1], +m[2] - 1, +m[3]);
    m = /\b(\d{1,2})[/.](\d{1,2})[/.](\d{4})\b/.exec(t);
    if (m) return new Date(+m[3], +m[2] - 1, +m[1]);
    m = /\b(\d{1,2})\s+([A-Za-zÀ-ÿ]{3,10})\.?\s*(\d{4})?/.exec(t);
    if (m) { const mo = MOIS[sa(m[2]).slice(0, 3)];
      if (mo) return new Date(m[3] ? +m[3] : an0, mo - 1, +m[1]); }
    return null;
  };
  let n = 0;
  for (const e of document.querySelectorAll('body *')) {
    if (e.children.length > 6) continue;
    const t = (e.getAttribute('datetime') || e.textContent || '').replace(/\s+/g, ' ').trim();
    if (t.length > 80) continue;
    const d = date(t);
    if (d && !isNaN(d) && d >= auj) n++;
  }
  return { dates: n, liens: document.querySelectorAll('a[href]').length };
};

const NAVIGATION = function () {
  const out = [];
  for (const a of document.querySelectorAll('a[href]')) {
    const t = (a.textContent || '').replace(/\s+/g, ' ').trim();
    if (!t || t.length > 40) continue;
    let h; try { h = new URL(a.href, location.href); } catch (e) { continue; }
    if (h.origin !== location.origin) continue;
    if (/\.(pdf|jpe?g|png|zip|docx?)$/i.test(h.pathname)) continue;
    out.push({ texte: t, href: h.href, chemin: h.pathname });
  }
  return out;
};

async function trouve(nav, racine) {
  const o = new URL(racine).origin;
  const regs = await regles(o);
  if (regs === null) return { refus: 'robots.txt refusé' };
  const pg = await nav.newPage({ userAgent: UA, viewport: { width: 1280, height: 1400 } });
  try {
    await pg.goto(racine, { waitUntil: 'domcontentloaded', timeout: 45000 });
    await pg.waitForTimeout(2000);
    const liens = await pg.evaluate(NAVIGATION);
    // on ne garde que ce qui parle de programme, sans les rubriques qui n'en sont pas
    const vus = new Set(), cands = [];
    for (const l of liens) {
      if (!DIT_AGENDA.test(l.texte) && !DIT_AGENDA.test(l.chemin)) continue;
      if (REBUT.test(l.texte)) continue;
      if (!permis(regs, l.chemin)) continue;
      const c = l.href.split('#')[0];
      if (vus.has(c)) continue;
      vus.add(c);
      cands.push(l);
      if (cands.length >= 8) break;
    }
    // la page d'accueil elle-meme est parfois l'agenda
    const essais = [{ texte: '(accueil)', href: racine, chemin: new URL(racine).pathname }].concat(cands);
    let best = null;
    for (const c of essais) {
      try {
        if (c.href !== racine) {
          await pg.goto(c.href, { waitUntil: 'networkidle', timeout: 45000 });
        }
        await pg.waitForTimeout(1800);
        for (let i = 0; i < 2; i++) {
          await pg.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
          await pg.waitForTimeout(900);
        }
        const r = await pg.evaluate(COMPTE_DATES);
        // Un lien dont le texte EST le mot « agenda » vaut mieux qu'un titre de spectacle
        // qui se trouve porter beaucoup de dates.
        const franc = /^(agenda|programme|programma|programmation|saison|calendrier|calendar|concerts?|spectacles?|[ée]v[ée]nements?|events?|activit[ée]s)$/i.test(c.texte.trim());
        const passe = /\b(past|pass[ée]s?|archives?|historique)\b/i.test(c.texte);
        const note = r.dates * (passe ? 0.1 : 1) * (franc ? 1.6 : 1);
        if (!best || note > best.note) best = { url: c.href, texte: c.texte, dates: r.dates, note: note };
      } catch (e) { /* une page qui ne repond pas ne disqualifie pas le lieu */ }
    }
    return best && best.dates >= 5 ? best : { maigre: best };
  } finally { await pg.close(); }
}

(async () => {
  const { chromium } = require(PW);
  const args = process.argv.slice(2);
  const iS = args.indexOf('--salles');
  const lieux = iS >= 0 ? JSON.parse(fs.readFileSync(args[iS + 1], 'utf8'))
                        : [{ nom: 'essai', racine: args[0] }];
  const nav = await chromium.launch({ executablePath: CHROME, args: ['--no-sandbox'] });
  const out = [];
  for (const l of lieux) {
    let r;
    try { r = await trouve(nav, l.racine); }
    catch (e) { r = { erreur: String(e).slice(0, 90) }; }
    if (r.url) {
      out.push(Object.assign({}, l, { url: r.url }));
      console.log('  ok   ' + String(l.nom).padEnd(28) + r.dates + ' dates · « ' + r.texte + ' » · ' + r.url.slice(0, 62));
    } else {
      const d = r.refus || r.erreur || ('trop peu de dates' + (r.maigre ? ' (' + r.maigre.dates + ')' : ''));
      console.log('  --   ' + String(l.nom).padEnd(28) + d);
    }
  }
  await nav.close();
  const iO = args.indexOf('--sortie');
  if (iO >= 0) {
    fs.writeFileSync(args[iO + 1], JSON.stringify(out, null, 1));
    console.log('\n' + out.length + ' lieu(x) sur ' + lieux.length + ' écrits dans ' + args[iO + 1]);
  }
  process.exit(0);
})();
