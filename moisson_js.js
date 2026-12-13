#!/usr/bin/env node
/* Moissonne un agenda qui se remplit en JavaScript.
 *
 * L'agrégateur ne lit que le HTML livré. Or la plupart des salles servent aujourd'hui une
 * page vide que le navigateur remplit : « aucune donnée structurée » ne veut alors pas dire
 * « rien à prendre », mais « il faut un navigateur ». Celui-ci en ouvre un.
 *
 * La détection des fiches est générique, sans configuration par site : on cherche les blocs
 * qui se répètent en portant à la fois une date et un lien, et on garde la famille la plus
 * nombreuse. Un site qui ne s'y prête pas rend zéro — on ne devine pas.
 *
 *   node moisson_js.js https://botanique.be/fr/agenda
 *   node moisson_js.js --salles salles_js.json --sortie agenda_js.json
 *
 * robots.txt est consulté avant toute visite, avec notre propre agent, et une interdiction
 * est respectée sans contournement.
 */
const fs = require('fs');
const path = require('path');
const https = require('https');
const { URL } = require('url');

const UA = 'sunbird-agenda/1.0 (agenda pour l\'app Sunbird; ' +
           'https://github.com/vanstiphouts-blip/sunbird-agenda)';
const PW = process.env.PW_PATH || '/home/claude/.npm-global/lib/node_modules/@playwright/mcp/node_modules/playwright-core';
const CHROME = process.env.CHROME_PATH || '/opt/pw-browsers/chromium-1243/chrome-linux64/chrome';
const HORIZON = 120;                       // jours : au-delà, l'agenda ne sert plus

/* ---- robots.txt ------------------------------------------------------------------- */
function lire(u) {
  return new Promise(res => {
    const q = https.get(u, { headers: { 'User-Agent': UA }, timeout: 20000 }, r => {
      if (r.statusCode >= 300 && r.statusCode < 400 && r.headers.location) {
        r.resume(); return res(lire(new URL(r.headers.location, u).href));
      }
      if (r.statusCode !== 200) { r.resume(); return res({ code: r.statusCode, txt: '' }); }
      let d = ''; r.setEncoding('utf8');
      r.on('data', c => d += c); r.on('end', () => res({ code: 200, txt: d }));
    });
    q.on('timeout', () => { q.destroy(); res({ code: 0, txt: '' }); });
    q.on('error', () => res({ code: 0, txt: '' }));
  });
}

async function permis(cible) {
  const u = new URL(cible);
  const r = await lire(u.origin + '/robots.txt');
  // 401 et 403 valent refus ; une autre panne ne vaut pas interdiction, mais on reste prudent
  if (r.code === 401 || r.code === 403) return { ok: false, pourquoi: 'robots.txt refusé (' + r.code + ')' };
  if (r.code !== 200) return { ok: true, pourquoi: 'robots.txt injoignable, on suit les usages' };
  let dans = false, regles = [];
  for (const ligne of r.txt.split(/\r?\n/)) {
    const l = ligne.replace(/#.*$/, '').trim();
    if (!l) continue;
    const m = /^(user-agent|disallow|allow)\s*:\s*(.*)$/i.exec(l);
    if (!m) continue;
    const [, cle, val] = m;
    if (/user-agent/i.test(cle)) { dans = val.trim() === '*'; continue; }
    if (dans && val.trim()) regles.push([cle.toLowerCase(), val.trim()]);
  }
  const chemin = u.pathname + (u.search || '');
  let verdict = true, longueur = -1;
  for (const [cle, motif] of regles) {
    const p = motif.replace(/\*$/, '');
    if (!chemin.startsWith(p.replace(/\*/g, ''))) continue;
    if (p.length > longueur) { longueur = p.length; verdict = cle === 'allow'; }
  }
  return verdict ? { ok: true, pourquoi: 'autorisé' }
                 : { ok: false, pourquoi: 'robots.txt interdit ' + chemin };
}

/* ---- détection des fiches, dans la page ------------------------------------------- */
const DANS_LA_PAGE = function () {
  const MOIS = { jan: 1, fev: 2, fév: 2, feb: 2, mar: 3, avr: 4, apr: 4, mai: 5, may: 5,
                 jun: 6, jui: 7, juil: 7, jul: 7, aug: 8, aou: 8, aoû: 8, sep: 9, oct: 10,
                 nov: 11, dec: 12, déc: 12, dez: 12, maa: 3, mei: 5, okt: 10 };
  const sansAccent = s => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();

  // Rend { debut, fin }. La fin compte autant que le debut : « 12/12 au 13/12 » n'est pas
  // un evenement passe, et une exposition « 13.12 - 26.12 » court encore aujourd'hui.
  function dateDe(t) {
    if (!t) return null;
    const toutes = [];
    const iso = /(\d{4})-(\d{2})-(\d{2})/g;
    let m;
    while ((m = iso.exec(t))) toutes.push(m[1] + '-' + m[2] + '-' + m[3]);
    const jma = /\b(\d{1,2})[/.](\d{1,2})[/.](\d{4})\b/g;
    while ((m = jma.exec(t)))
      toutes.push(m[3] + '-' + String(+m[2]).padStart(2, '0') + '-' + String(+m[1]).padStart(2, '0'));
    if (toutes.length) { toutes.sort(); return { debut: toutes[0], fin: toutes[toutes.length - 1] }; }
    // « 13 déc 2026 », « DIMANCHE 13 DÉC 2026 », « 13 december »
    const mots = /\b(\d{1,2})\s+([A-Za-zÀ-ÿ]{3,10})\.?\s*(\d{4})?/g;
    while ((m = mots.exec(t))) {
      const mo = MOIS[sansAccent(m[2]).slice(0, 3)];
      if (!mo) continue;
      const an = m[3] ? +m[3] : (new Date()).getFullYear();
      toutes.push(an + '-' + String(mo).padStart(2, '0') + '-' + String(+m[1]).padStart(2, '0'));
    }
    if (toutes.length) { toutes.sort(); return { debut: toutes[0], fin: toutes[toutes.length - 1] }; }
    return null;
  }

  function signature(e) {
    const cl = (e.getAttribute('class') || '').split(/\s+/).filter(Boolean)
      .filter(c => !/^(is-|has-|active|current)/.test(c)).sort().slice(0, 4).join('.');
    return e.tagName + (cl ? '.' + cl : '');
  }

  // 1. tout élément dont le texte propre porte une date
  const porteurs = [];
  const tout = document.querySelectorAll('body *');
  for (const e of tout) {
    if (e.children.length > 6) continue;                 // un petit bloc, pas un conteneur
    // Les dates sont souvent éclatées — « Dimanche », « 13 », « DÉC », « 2026 » — chacune
    // dans sa balise, séparées par des retours à la ligne. On écrase les blancs AVANT de
    // juger de la longueur, sans quoi l'indentation fait dépasser la limite.
    const t = (e.getAttribute('datetime') || e.textContent || '').replace(/\s+/g, ' ').trim();
    if (t.length > 80) continue;
    const d = dateDe(t);
    if (d) porteurs.push({ e: e, d: d.debut, fin: d.fin });
  }
  if (!porteurs.length) return { fiches: [], note: 'aucune date trouvée dans la page' };

  // 2. Pour chacun, sa carte. « Le premier ancêtre qui porte un lien » ne marche pas :
  // quand les fiches n'ont pas de lien propre, la remontée dépasse la carte et les
  // cinquante-sept dates de Wolubilis aboutissaient toutes au MÊME conteneur, donc à une
  // seule fiche. Une carte est un bloc de la TAILLE d'une carte : on remonte tant que le
  // texte reste court, et on s'arrête juste avant qu'il n'enfle.
  const MAX = 420;
  const fam = new Map();
  for (const p of porteurs) {
    let a = p.e, n = 0;
    while (a && a.parentElement && a.parentElement !== document.body && n < 8) {
      const t = (a.parentElement.textContent || '').replace(/\s+/g, ' ').trim();
      if (t.length > MAX) break;
      a = a.parentElement; n++;
      if (a.querySelector('a[href]') && t.length > 40) break;   // une carte complète suffit
    }
    if (!a || a === document.body) continue;
    const s = signature(a);
    if (!fam.has(s)) fam.set(s, []);
    fam.get(s).push({ carte: a, d: p.d, fin: p.fin });
  }
  // 3. La famille retenue n'est pas la plus nombreuse mais celle qui porte le plus de dates
  // À VENIR DISTINCTES. Le nombre brut choisissait des blocs de navigation répétés — 47 chez
  // WIELS contre 9 vraies fiches, 196 à l'Atelier 210 contre 84.
  const auj0 = new Date(); auj0.setHours(0, 0, 0, 0);
  let best = null;
  for (const [s, l] of fam) {
    const jours = new Set();
    for (const x of l) {
      const f = new Date((x.fin || x.d) + 'T12:00:00');
      if (!isNaN(f) && f >= auj0) jours.add(x.d);
    }
    if (!best || jours.size > best.n) best = { s: s, l: l, n: jours.size };
  }
  if (!best || best.n < 3) return { fiches: [], note: 'aucune famille de fiches à venir' };

  const vus = new Set(), fiches = [];
  for (const { carte, d, fin } of best.l) {
    if (vus.has(carte)) continue;
    vus.add(carte);
    let lien = '';
    for (const c of carte.querySelectorAll('a[href]')) {
      const t = (c.textContent || '').replace(/\s+/g, ' ').trim();
      if (!lien) lien = c.href;
      if (t.length > 3 && !/^(achetez?|acheter|tickets?|billets?)/i.test(t)) { lien = c.href; break; }
    }
    // Le titre : un intertitre d'abord, un lien seulement à défaut — sans quoi le plus long
    // texte de lien est le bouton de billetterie, et toutes les fiches s'appellent
    // « Achetez vos tickets ».
    const REBUT = /^(achetez?|acheter|tickets?|billets?|r[ée]server|book|buy|info|plus d|lire |en savoir|read more|voir|more)/i;
    const bon = t => t && t.length > 2 && t.length < 120 && !REBUT.test(t);
    let titre = '';
    for (const c of carte.querySelectorAll('h1,h2,h3,h4,h5')) {
      const t = (c.textContent || '').replace(/\s+/g, ' ').trim();
      if (bon(t) && t.length > titre.length) titre = t;
    }
    if (!titre) for (const c of carte.querySelectorAll('a[href],strong')) {
      const t = (c.textContent || '').replace(/\s+/g, ' ').trim();
      if (bon(t) && t.length > titre.length) titre = t;
    }
    if (!titre) titre = (carte.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 90);
    // Beaucoup de fiches font precéder le titre de leur date : « 13.12.2026 Happy Sunday! ».
    // On la retire, sans toucher aux titres qui ne sont QUE des dates : ceux-la seront
    // comptes plus bas pour juger si la salle vaut la peine.
    // Un badge et un jour de semaine precedent souvent la date : « NEW EVENT THU 17.12.2026 »,
    // « Free 17.12.2026 Book launch ». On les retire avant la date elle-meme.
    titre = titre.replace(/^\s*(new\s+(event|artist|date)|sold\s*out|complet|annul[ée]e?|cancell?ed|gratuit|free|nouveau)\b[\s:·-]*/i, '')
                 .replace(/^\s*(lun|mar|mer|jeu|ven|sam|dim|mon|tue|wed|thu|fri|sat|sun|maa|woe|don|vri|zat|zon)[a-zà-ÿ]*\.?,?\s+/i, '')
                 .replace(/^\s*\d{1,2}[.\/-]\d{1,2}[.\/-]\d{2,4}\s*[–—-]?\s*/, '')
                 .replace(/^\s*\d{1,2}\s+[A-Za-zÀ-ÿ]{3,10}\.?\s+\d{4}\s*[–—-]?\s*/, '')
                 // et la plage de dates que certains collent en fin de titre
                 .replace(/\s*\d{1,2}([.\/-]\d{1,2}([.\/-]\d{2,4})?)?\s*[–—-]\s*\d{1,2}[.\/-]\d{1,2}[.\/-]\d{2,4}\s*$/, '')
                 .replace(/\s*\d{1,2}[.\/-]\d{1,2}[.\/-]\d{2,4}\s*$/, '').trim() || titre;
    fiches.push({ titre: titre, date: d, fin: fin || d, lien: lien });
  }
  return { fiches: fiches, note: best.l.length + ' cartes « ' + best.s + ' », '
           + best.n + ' jour(s) à venir' };
};

/* ---- un lieu ----------------------------------------------------------------------- */
async function moissonne(nav, lieu) {
  const p = await permis(lieu.url);
  if (!p.ok) return { nom: lieu.nom, refus: p.pourquoi, evenements: [] };
  const pg = await nav.newPage({ userAgent: UA, viewport: { width: 1280, height: 1600 } });
  let note = '';
  try {
    await pg.goto(lieu.url, { waitUntil: 'networkidle', timeout: 60000 });
    await pg.waitForTimeout(2500);
    // beaucoup de listes chargent à mesure qu'on descend
    for (let i = 0; i < (lieu.defilements || 4); i++) {
      await pg.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
      await pg.waitForTimeout(1200);
    }
    const r = await pg.evaluate(DANS_LA_PAGE);
    note = r.note;
    const auj = new Date(); auj.setHours(0, 0, 0, 0);
    const fin = new Date(auj.getTime() + HORIZON * 864e5);
    const gardes = [], vus = new Set();
    for (const f of r.fiches) {
      const d = new Date(f.date + 'T12:00:00');
      const df = new Date((f.fin || f.date) + 'T12:00:00');
      if (isNaN(d) || isNaN(df) || df < auj || d > fin) continue;
      const cle = f.date + '|' + f.titre.slice(0, 60);
      if (vus.has(cle)) continue;
      vus.add(cle);
      gardes.push({ titre: f.titre, date: f.date, lien: f.lien,
                    lieu: lieu.nom, categorie: lieu.categorie || 'Spectacle',
                    lat: lieu.lat, lon: lieu.lon });
    }
    gardes.sort((a, b) => a.date.localeCompare(b.date));
    // Deux garde-fous, pour ne pas publier ce qu'on ne peut pas defendre :
    //  — une salle qui rend une poignee d'evenements sur des centaines de cartes n'a pas une
    //    programmation vide : c'est la detection qui echoue ;
    //  — un titre qui n'est qu'une date n'apprend rien ; s'ils le sont presque tous, on jette.
    const DATE_SEULE = /^\s*(\d{1,2}\s+[A-Za-zÀ-ÿ]{3,12}\.?(\s+\d{4})?|\d{1,2}[.\/-]\d{1,2}([.\/-]\d{2,4})?)\s*$/;
    const creux = gardes.filter(g => DATE_SEULE.test(g.titre)).length;
    if (gardes.length < (lieu.minimum || 5))
      return { nom: lieu.nom, note: note, ecarte: gardes.length + ' événement(s) seulement : la détection échoue',
               evenements: [] };
    if (creux > gardes.length / 2)
      return { nom: lieu.nom, note: note, ecarte: creux + '/' + gardes.length + ' titres ne sont qu\'une date',
               evenements: [] };
    return { nom: lieu.nom, note: note, evenements: gardes };
  } catch (e) {
    return { nom: lieu.nom, erreur: String(e).slice(0, 120), note: note, evenements: [] };
  } finally { await pg.close(); }
}

(async () => {
  const { chromium } = require(PW);
  const args = process.argv.slice(2);
  let lieux;
  const iS = args.indexOf('--salles');
  if (iS >= 0) lieux = JSON.parse(fs.readFileSync(args[iS + 1], 'utf8'));
  else lieux = [{ nom: 'essai', url: args[0], categorie: 'Concert' }];

  const nav = await chromium.launch({ executablePath: CHROME, args: ['--no-sandbox'] });
  const tout = [], bilan = [];
  for (const l of lieux) {
    const r = await moissonne(nav, l);
    bilan.push(r);
    if (r.evenements.length) tout.push.apply(tout, r.evenements);
    console.log((r.refus ? 'REFUS' : r.erreur ? 'PANNE' : r.ecarte ? ' écarté' : '  ok ') + ' '
      + String(r.nom).padEnd(26) + ' '
      + (r.refus || r.erreur || r.ecarte || (r.evenements.length + ' événement(s) · ' + (r.note || ''))));
    for (const e of r.evenements.slice(0, 2)) console.log('        ' + e.date + '  ' + e.titre.slice(0, 64));
  }
  await nav.close();
  const iO = args.indexOf('--sortie');
  if (iO >= 0) {
    tout.sort((a, b) => a.date.localeCompare(b.date) || a.lieu.localeCompare(b.lieu));
    fs.writeFileSync(args[iO + 1], JSON.stringify({ releve: new Date().toISOString().slice(0, 10),
                                                    evenements: tout }, null, 1));
    console.log('\n' + tout.length + ' événement(s) écrits dans ' + args[iO + 1]);
  }
  process.exit(0);
})();
