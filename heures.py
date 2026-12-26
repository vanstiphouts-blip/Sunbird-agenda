# -*- coding: utf-8 -*-
"""Les heures d'ouverture que les lieux publient sur leur propre site, relues un mois sur l'autre.

liens.py ouvre chaque nuit une trentième partie des sites pour voir s'ils vivent encore ; la page est là, autant y lire les heures. On ne garde que ce qui
se lit sans deviner : les données structurées (schema.org), sinon un tableau complet des sept jours dans le texte. Une page qui se contredit ne dit rien.

L'app est livrée avec ce que le même lecteur avait trouvé sur la même page (socle : « lus »). Seul un changement compte : des heures nouvelles, ou des heures
là où il n'y en avait pas. OpenStreetMap garde la main : dès qu'il donne les heures d'un lieu, celles du site ne servent plus.

    python3 heures.py https://un-site.be     ce qu'on y lit
    python3 heures.py --essai                vérifie le lecteur, sans réseau
heures.json : { fiche : { h : heures, d : jour de la lecture } }"""
import os
import sys

import re, json, html, unicodedata
J = ['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su']
NOMS = {'lundi': 0, 'mardi': 1, 'mercredi': 2, 'jeudi': 3, 'vendredi': 4, 'samedi': 5, 'dimanche': 6, 'maandag': 0, 'dinsdag': 1, 'woensdag': 2, 'donderdag': 3, 'vrijdag': 4, 'zaterdag': 5, 'zondag': 6,
        'monday': 0, 'tuesday': 1, 'wednesday': 2, 'thursday': 3, 'friday': 4, 'saturday': 5, 'sunday': 6, 'mon': 0, 'tue': 1, 'tues': 1, 'wed': 2, 'thu': 3, 'thur': 3, 'thurs': 3, 'fri': 4, 'sat': 5, 'sun': 6, 'lun': 0, 'mar': 1, 'mer': 2, 'jeu': 3, 'ven': 4, 'sam': 5, 'dim': 6,
        'mo': 0, 'tu': 1, 'we': 2, 'th': 3, 'fr': 4, 'sa': 5, 'su': 6}
def hm(h, m):
    h, m = int(h), int(m or 0); return h * 60 + m if 0 <= h <= 24 and m < 60 else None
def fmt(t): t %= 1440; return '%02d:%02d' % (t // 60, t % 60)
def osm(S):
    """S : sept listes de plages [(début, fin)] ; [] veut dire fermé. En chaîne d'OpenStreetMap."""
    S = [sorted(set(x)) for x in S]; out = []; i = 0; fait = [False] * 7; G = {}
    for d in range(7): G.setdefault(tuple(S[d]), []).append(d)
    for pl, ds in sorted(G.items(), key=lambda a: a[1][0]):
        if not pl: continue
        r = []; i = 0
        while i < len(ds):
            j = i
            while j + 1 < len(ds) and ds[j + 1] == ds[j] + 1: j += 1
            r.append(J[ds[i]] if i == j else J[ds[i]] + ('-' if j - i > 1 else ',') + J[ds[j]]); i = j + 1
        out.append(','.join(r) + ' ' + ','.join(fmt(a) + '-' + fmt(b) for a, b in pl))
    return '; '.join(out)
def sain(S):
    """Sept jours connus, au moins trois d'ouverture, des plages qui ont un sens."""
    if any(x is None for x in S): return False
    if sum(bool(x) for x in S) < 3: return False
    for x in S:
        for a, b in x:
            d = (b - a) % 1440 or 1440
            if d < 60 or d > 1440 or a < 300 and not (a == 0 and d == 1440) or b > 1440 + 480: return False      # une ouverture à une heure du matin, une fermeture à midi : mal lu, ou mal écrit
        y = sorted(x)
        if len(y) > 3 or any(y[k][1] % 1440 > y[k + 1][0] and y[k][1] <= 1440 or y[k][1] > 1440 for k in range(len(y) - 1)): return False
    return True
# ---- 1. schema.org
def blocs(t):
    for m in re.finditer(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', t, re.S | re.I):
        s = m.group(1).strip(); s = re.sub(r'^\s*<!--|-->\s*$', '', s)
        try: yield json.loads(s, strict=False)
        except Exception:
            try: yield json.loads(re.sub(r',\s*([}\]])', r'\1', s), strict=False)
            except Exception: pass
def marche(o):
    if isinstance(o, dict):
        yield o
        for v in o.values(): yield from marche(v)
    elif isinstance(o, list):
        for v in o: yield from marche(v)
def heure(s):
    m = re.match(r'^\s*T?(\d{1,2}):?(\d\d)?', str(s)); return hm(m.group(1), m.group(2)) if m else None
def jour(s): return NOMS.get(re.sub(r'^.*[/#]', '', str(s)).strip().lower())
def texte_osm(s):
    """« Mo-Fr 10:00-19:00 », « Mo,Tu,We 09:00-12:00 » (openingHours)."""
    S = {}; ok = False
    for m in re.finditer(r'((?:Mo|Tu|We|Th|Fr|Sa|Su)(?:\s*[-,]\s*(?:Mo|Tu|We|Th|Fr|Sa|Su))*)\s+(\d{1,2}:\d\d)\s*[-–]\s*(\d{1,2}:\d\d)', s):
        ds = []
        for q in re.split(r'\s*,\s*', m.group(1)):
            a = re.split(r'\s*-\s*', q); i = J.index(a[0]); j = J.index(a[-1]); ds += list(range(i, j + 1)) if j >= i else list(range(i, 7)) + list(range(0, j + 1))
        a, b = heure(m.group(2)), heure(m.group(3)); ok = True
        for d in ds: S.setdefault(d, []).append((a, b if b > a else b + 1440))
    return S if ok else None
def schema(t):
    L = []
    for b in blocs(t):
        for o in marche(b):
            q = o.get('openingHoursSpecification'); S = {}
            if q:
                for e in q if isinstance(q, list) else [q]:
                    if not isinstance(e, dict) or e.get('validFrom') and e.get('validThrough') and str(e['validFrom'])[:10] == str(e['validThrough'])[:10]: continue
                    ds = e.get('dayOfWeek'); ds = ds if isinstance(ds, list) else [ds]; ds = [jour(d.get('@id') or d.get('name') if isinstance(d, dict) else d) for d in ds]; a, b2 = heure(e.get('opens')), heure(e.get('closes'))
                    for d in ds:
                        if d is None: continue
                        S.setdefault(d, [])
                        if a is None or b2 is None or a == b2 and a != 0: continue
                        if a == 0 and b2 == 0: continue                 # 00:00-00:00 veut presque toujours dire fermé
                        S[d].append((a, b2 if b2 > a else b2 + 1440))
            q = o.get('openingHours')
            if q and not S: S = texte_osm(' ; '.join(q) if isinstance(q, list) else str(q)) or {}
            if S: L.append(S)
    for m in re.finditer(r'itemprop=["\']openingHours["\'][^>]*(?:content|datetime)=["\']([^"\']+)', t, re.I):
        S = texte_osm(m.group(1))
        if S: L.append(S)
    if not L: return None
    F = {}
    if len(L) > 1 and all(len(S) <= 6 for S in L) and len({tuple(sorted(S)) for S in L}) == len(L):      # une balise par jour ou par groupe de jours
        for S in L:
            for d, x in S.items(): F.setdefault(d, []).extend(x)
        L = [F]
    R = {osm([S.get(d, []) for d in range(7)]) for S in L if sain([S.get(d, []) for d in range(7)])}
    return R.pop() if len(R) == 1 else None                                                            # deux adresses, deux horaires : on ne tranche pas
# ---- 2. le texte
def lignes(t):
    t = re.sub(r'(?is)<(script|style|noscript|svg|template)\b.*?</\1>', ' ', t); t = re.sub(r'(?i)<(br|/p|/div|/li|/tr|/h\d|/section|/dt|/dd|/td|/th)\b[^>]*>', '\n', t); t = html.unescape(re.sub(r'<[^>]+>', ' ', t)).replace('\u200b', '')
    return [x for x in (re.sub(r'[\s\u00a0\u202f]+', ' ', l).strip() for l in t.split('\n')) if x]
MJ = r'(?:lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|maandag|dinsdag|woensdag|donderdag|vrijdag|zaterdag|zondag|monday|tuesday|wednesday|thursday|friday|saturday|sunday|mon|tues?|wed|thurs?|thu|fri|sat|sun|lun|mar|mer|jeu|ven|sam|dim)s?\b\.?'
RJ = re.compile(r'\b(' + MJ + r')(?:\s*(?:(-|–|—|\bau\b|\bà\b|\btot(?: en met)?\b|\bt/m\b|\bto\b|\buntil\b|>)|(,|&|\+|/|\bet\b|\ben\b|\band\b))\s*(?:le\s+)?(?=' + MJ + r'))?', re.I)
RH = re.compile(r'(?<![\d:.])(\d{1,2})(?:\s*[:hHu.]\s*(\d\d)?\s*(?:h\b|u\b|uur\b|heures?\b)?|\s*(?=(?:am|pm)\b)|(?=\s*(?:-|–|—|à|to|tot)\s*\d{1,2}\s*(?:[hHu]|am\b|pm\b)))\s*(am|pm)?\s*(?:-|–|—|à|a|to|tot|until|jusqu\W?[àa]u?|>)\s*(\d{1,2}|minuit|middernacht|midnight|midi)\s*(?:[:hHu.]\s*(\d\d)?)?\s*(am|pm)?', re.I)
FERME = re.compile(r'\b(ferm[ée]e?s?|closed|gesloten|rust(?:dag)?|repos)\b', re.I); TOUS = re.compile(r'\b(7\s*/\s*7|7j/7|7\s*jours\s*(?:sur|/)\s*7|tous les jours|every\s?day|daily|elke dag|alle dagen|7 days a week|7 dagen op 7)\b', re.I)
def sansacc(s): return s
def plages(s):
    L = []
    for m in RH.finditer(s):
        a = hm(m.group(1), m.group(2)); f = m.group(4).lower()
        b = 1440 if f in ('minuit', 'middernacht', 'midnight') else 720 if f == 'midi' else hm(f, m.group(5))
        if a is None or b is None: return None
        p1, p2 = (m.group(3) or '').lower(), (m.group(6) or '').lower()
        if p2 == 'pm' and b < 720: b += 720
        if p2 == 'am' and b >= 720: b -= 720
        if p1 == 'pm' and a < 720 or not p1 and p2 == 'pm' and a < b - 720 and a < 720 and a + 720 < b: a += 720
        if p1 == 'am' and a >= 720: a -= 720
        L.append((a, b if b > a else b + 1440))
    return L
def texte(t):
    """Un tableau des jours : chaque ligne nomme des jours puis des heures, ou « fermé ». Tout doit y être, une seule fois."""
    LG = lignes(t); R = set(); i = 0
    if any(len(l) < 160 and re.search(r'(?i)(ferm|closed|geslot)[^.;]{0,24}\b(midi|soir|lunch|evening|middag|avond)', l) and RJ.search(l) and not plages(l) for l in LG): return None      # « fermé le samedi midi et dimanche »
    def jours(s):
        ds = []; fin = 0; it = list(RJ.finditer(s)); k = 0
        while k < len(it):
            d = NOMS.get(re.sub(r's?\.?$', '', it[k].group(1).lower()) if it[k].group(1).lower().rstrip('.') not in NOMS else it[k].group(1).lower().rstrip('.'))
            if d is None: return None, 0
            if it[k].group(2) and k + 1 < len(it):
                w = it[k + 1].group(1).lower().rstrip('.'); e = NOMS.get(w, NOMS.get(re.sub(r's$', '', w))); 
                if e is None: return None, 0
                ds += list(range(d, e + 1)) if e >= d else list(range(d, 7)) + list(range(0, e + 1)); fin = it[k + 1].end(); k += 2 if not it[k + 1].group(3) else 2; continue
            ds.append(d); fin = it[k].end(); k += 1
        return ds, fin
    k = 0
    while k < len(LG):
        S = {}; mal = False; vides = 0; j = k; att = None; clos_ = False
        while j < len(LG) and vides < 3 and not mal:
            s = LG[j]; j += 1
            if len(s) > 160: vides += 1; att = None; continue
            tous = TOUS.search(s); seg = []
            if tous and not S: 
                p = plages(s[tous.end():]) or plages(s)
                if p:
                    S = {d: p for d in range(7)}; clos = set()
                    for l in LG[max(0, j - 3):j + 4]:                       # « presque tous les jours… » puis « Fermé le mardi »
                        if FERME.search(l) and len(l) < 80: clos |= {d for d in (jours(l)[0] or [])}
                    if re.search(r'presque|sauf|except|behalve|almost', s, re.I) and not clos: mal = True
                    for d in clos: S[d] = []
                    break
            it = list(RJ.finditer(s))
            if it: clos_ = False
            if not it:
                p = plages(s)
                if clos_ and p and re.search(r'[a-zà-ÿ]{3,}', re.sub(r'heures?|minuit', '', s.lower())): att = None      # « Dimanche / Fermé. / * Deux services de 18h à… » : la suite parle d'autre chose ; « Samedi / Fermé / 18:30 - 22:30 », non
                if att is not None and (p or FERME.search(s)):
                    if p is None: mal = True; break
                    for d in att:
                        if FERME.search(s) and not p: S.setdefault(d, [])
                        else: S[d] = sorted(set(S.get(d, []) + p))
                    clos_ = bool(FERME.search(s) and not p)
                    vides = 0
                else: vides += 1
                continue
            # découpe la ligne : groupe de jours, puis ses heures jusqu'au groupe suivant
            pos = 0; grp = []; cur = []; der = None
            for m in it:
                if der is not None and re.search(r'\d|ferm|closed|geslot', s[der:m.start()], re.I): grp.append((cur, der, m.start())); cur = []
                cur.append(m); der = m.end()
            grp.append((cur, der, len(s)))
            for g, a, b in grp:
                ds, _ = jours(s[g[0].start():a]); q = s[a:b]
                if not ds: mal = True; break
                p = plages(q)
                if p is None: mal = True; break
                if p: 
                    if any(d in S and S[d] and S[d] != p for d in ds): mal = True; break       # deux horaires pour un même jour
                    for d in ds: S[d] = p
                    att = ds
                elif FERME.search(q) or FERME.search(s[:g[0].start()]):
                    for d in ds: S.setdefault(d, [])
                    att = None
                else: att = ds
            vides = 0
        if S and not mal:
            if len(S) == 7 and sain([S[d] for d in range(7)]): R.add(osm([S[d] for d in range(7)]))
            elif len(S) in (5, 6) and any(S.values()): pass                                      # jours manquants : fermé, ou oublié ? on ne devine pas
        k = max(k + 1, j if S else k + 1)
    return R.pop() if len(R) == 1 else None
USINE = {'Mo-Su 09:00-17:00', 'Mo-Fr 09:00-17:00', 'Mo-Sa 09:00-17:00', 'Mo-Fr 09:00-18:00', 'Mo-Su 00:00-00:00'}      # les heures qu'une extension met d'office, jamais corrigées
def lit(pages):
    """pages : [[url, html]…] → (chaîne, d'où) ou None ; les pages doivent être d'accord."""
    Q = {}
    for f, n in ((schema, 'schema'), (texte, 'texte')):
        R = [(r, u) for u, t in pages for r in [f(t)] if r]
        if R:
            if len({r for r, _ in R}) > 1: return None
            Q[n] = R[0]
    if 'schema' in Q and Q['schema'][0] in USINE: del Q['schema']
    if len(Q) == 2 and Q['schema'][0] != Q['texte'][0]: return None      # la page se contredit
    for n in ('schema', 'texte'):
        if n in Q: return Q[n][0], n + ('+texte' if len(Q) == 2 else ''), Q[n][1]
    return None


# ---- d'un mois à l'autre
ICI = os.path.dirname(os.path.abspath(__file__)); ETAT = os.path.join(ICI, "heures.json")


def etat():
    try: return json.load(open(ETAT, encoding="utf-8"))
    except Exception: return {}


def note(R, jour):
    """R : { fiche : page }, les pages ouvertes cette nuit. Garde ce qui s'y lit ; une page muette ne retire rien."""
    E = etat(); n = 0
    for i, t in R.items():
        try: r = lit([["", t]])
        except Exception: r = None
        if r and (E.get(i) or {}).get("h") != r[0]: n += 1
        if r: E[i] = {"h": r[0], "d": jour}
    json.dump(dict(sorted(E.items())), open(ETAT, "w", encoding="utf-8"), ensure_ascii=False, indent=0, separators=(",", ":")); return n


def ajoute(chg, socle, E=None):
    """Joint aux différences de la nuit les heures relues : hl, et le jour, ho. Pour les versions de l'app dont le socle dit ce qui avait été lu."""
    if "lus" not in socle: return 0
    n = 0; from_osm = lambda i: i in socle["v"] and socle["v"][i][2 + "nkhtawpcuxyqvs".index("h")]
    for i, q in (etat() if E is None else E).items():
        if i not in socle["lus"] and i not in socle["v"] and i not in socle["hs"] and i not in socle["b"]: continue
        if from_osm(i) or (chg.get(i) or {}).get("h") or q["h"] in (socle["lus"].get(i), socle["hs"].get(i)): continue
        chg.setdefault(i, {}).update(hl=q["h"], ho=q["d"]); n += 1
    return n


def essai():
    fautes = 0
    def dit(ok, t, x=""):
        nonlocal fautes; fautes += not ok; print("ok  " if ok else "FAUX", t, "" if ok else x)
    CAS = [("<p>Lundi : fermé<br>Mardi : 12h - 14h30 / 18h30 - 22h<br>Mercredi 12:00-14:30 18:30-22:00<br>Jeudi 12h à 14h30<br>Vendredi 12h à minuit<br>Samedi de 18h à 23h<br>Dimanche fermé</p>", "Tu,We 12:00-14:30,18:30-22:00; Th 12:00-14:30; Fr 12:00-00:00; Sa 18:00-23:00"),
           ("<li>Du lundi au vendredi de 8h à 18h</li><li>Samedi et dimanche : 9h00–17h00</li>", "Mo-Fr 08:00-18:00; Sa,Su 09:00-17:00"), ("<p>Open daily 11am - 11pm</p>", "Mo-Su 11:00-23:00"), ("<p>Mon-Fri 8am–6pm<br>Sat 9am-5pm<br>Sun closed</p>", "Mo-Fr 08:00-18:00; Sa 09:00-17:00"),
           ("<div>maandag</div><div>gesloten</div><div>dinsdag t/m zaterdag</div><div>11.30 - 22.00</div><div>zondag</div><div>12.00 - 21.00</div>", "Tu-Sa 11:30-22:00; Su 12:00-21:00"), ("<p>Mardi - samedi : 12h-14h</p>", None), ("<p>Concert mardi de 20h à 23h</p>", None),
           ('<script type="application/ld+json">{"@type":"Restaurant","openingHours":["Mo-Fr 11:00-22:00","Sa 12:00-23:00"]}</script>', "Mo-Fr 11:00-22:00; Sa 12:00-23:00"), ('<script type="application/ld+json">{"@type":"Restaurant","openingHours":["Mo-Su 09:00-17:00"]}</script>', None)]
    for t, veut in CAS: r = lit([["", t]]); dit((r and r[0]) == veut, "lu : %s" % veut, r)
    S = {"v": {"n1": [50.8, 4.3, "A", "Bar", "Mo 10:00-12:00"] + [""] * 11, "n2": [50.8, 4.3, "B", "Bar"] + [""] * 12, "n3": [50.8, 4.3, "C", "Bar"] + [""] * 12}, "lus": {"n1": "", "n2": "", "n3": "Mo-Su 10:00-11:00", "b4": ""}, "hs": {"b4": "Tu-Su 10:00-18:00"}, "b": ["b4", "b5"]}
    E = {i: {"h": "Mo-Su 11:00-23:00", "d": "2027-01-05"} for i in ("n1", "n2", "b4", "b5", "zz")}; E["n3"] = {"h": "Mo-Su 10:00-11:00", "d": "2027-01-05"}; chg = {}; n = ajoute(chg, S, E)
    dit(set(chg) == {"n2", "b4", "b5"} and chg["n2"] == {"hl": "Mo-Su 11:00-23:00", "ho": "2027-01-05"}, "seuls les changements, et jamais contre OpenStreetMap", chg)
    chg = {"n2": {"h": "Mo-Su 08:00-10:00", "o": "2027-01-02"}}; ajoute(chg, S, E); dit("hl" not in chg["n2"], "OpenStreetMap vient de donner les heures", chg); dit(ajoute({}, {"v": {}}, E) == 0, "une ancienne version de l'app ne reçoit rien")
    print("fautes :", fautes); sys.exit(1 if fautes else 0)


if __name__ == "__main__":
    if "--essai" in sys.argv: essai()
    else:
        import liens
        for u in sys.argv[1:]: print(u, "→", lit([list(liens.prend(u))]))
