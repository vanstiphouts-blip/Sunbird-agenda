#!/usr/bin/env python3
"""Les horaires de tout ce qui roule à Bruxelles, assez petits pour tenir dans un téléphone.

Source : STIB-MIVB, SNCB-NMBS, De Lijn et LETEC, données ouvertes publiées par la Belgian Mobility Company
(https://data.belgianmobility.io), licence Creative Commons Attribution 4.0. Trois requêtes par nuit, cinq une fois par semaine, sans clé.

    python3 transports.py [--stib stib.zip --sncb sncb.zip --delijn delijn.zip --tec tec.zip] [--sortie tc.bin] | --essai

tc.bin est un flux gzip : « SBTC », la longueur d'un en-tête JSON (u32), l'en-tête, puis des colonnes de nombres.
Un arrêt réunit les quais de même nom à moins de 260 mètres.
De Lijn et TEC : seulement les courses qui touchent deux fois le réseau de la STIB, jusqu'à leur terminus.
À partir de « dehors », ce sont les arrêts hors de Bruxelles où va un train ou un bus qui y passe ; leurs coordonnées sont en dizaines de mètres. Un parcours est une suite d'arrêts d'une ligne ;
une course, l'heure de départ de son premier arrêt, un profil (les minutes écoulées à chaque arrêt) et un masque
(les jours où elle roule, à partir du premier jour de l'en-tête). « gares » donne le code européen de chaque gare, celui d'iRail.
Tout au bout, depuis janvier 2027 : pour chaque arrêt, les quais d'où partent vraiment des trams et des bus (leur nombre, leurs positions), puis, pour
chaque arrêt de chaque parcours, le rang du sien, 254 pour un tram sous terre, ou 255 quand on ne peut rien dire : métro, train, loin de Bruxelles, quai qui change d'une course à l'autre. Un lecteur d'avant ignore la fin du fichier.

avis.json : les annonces de la STIB affichées dans tout le réseau (grève, manifestation, nuit gratuite…), et les jours dont
l'horaire vient de changer nettement (la SNCB publie la veille ses trains des jours de grève) : l'app relit alors tc.bin.
"""
import argparse, collections, csv, datetime as dt, gzip, io, json, math, os, re, shutil, struct, sys, tempfile, unicodedata, urllib.request, zipfile

ICI = os.path.dirname(os.path.abspath(__file__))
AGENT = "sunbird-agenda/1.0 (agenda pour l'app Sunbird; https://github.com/vanstiphouts-blip/sunbird-agenda)"
OPS = ("stib", "sncb", "delijn", "tec"); OPS_BMC = {"sncb": "nmbssncb"}
PORTAIL = "https://api-management-discovery-production.azure-api.net/api/gtfs/feed/%s/static"
ANNONCES = "https://api-management-discovery-production.azure-api.net/api/datasets/stibmivb/rt/TravellersInformation"
JOURS = 28
BOITE = (138300.0, 158200.0, 160300.0, 181000.0)            # Lambert 72 : la Région et ses bords
JSEM = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
SOUS = {"0631", "0636"}                                     # Gare du Midi : les deux quais du prémétro, que la STIB ne rattache pas à la station
MODE = {"0": "t", "1": "m", "2": "z", "3": "b"}


def lambert(lat, lon):
    """WGS 84 vers Lambert belge 1972 (EPSG:31370), à un mètre près : pas de bibliothèque à installer."""
    a, f = 6378137.0, 1 / 298.257223563; e2 = f * (2 - f); p, l = math.radians(lat), math.radians(lon)
    N = a / math.sqrt(1 - e2 * math.sin(p) ** 2); X, Y, Z = N * math.cos(p) * math.cos(l), N * math.cos(p) * math.sin(l), N * (1 - e2) * math.sin(p)
    # paramètres de l'IGN belge, du BD72 vers l'ETRS89 (repère de coordonnées), pris à rebours
    tx, ty, tz = -106.8686, 52.2978, -103.7239; rx, ry, rz = (math.radians(v / 3600) for v in (0.3366, -0.457, 1.8422)); s = 1 + -1.2747e-6
    x, y, z = (X - tx) / s, (Y - ty) / s, (Z - tz) / s
    x, y, z = x + rz * y - ry * z, -rz * x + y + rx * z, ry * x - rx * y + z
    a, f = 6378388.0, 1 / 297.0; e2 = f * (2 - f); e = math.sqrt(e2); l = math.atan2(y, x); r = math.hypot(x, y); p = math.atan2(z, r * (1 - e2))
    for _ in range(6): N = a / math.sqrt(1 - e2 * math.sin(p) ** 2); p = math.atan2(z + e2 * N * math.sin(p), r)
    m = lambda q: math.cos(q) / math.sqrt(1 - e2 * math.sin(q) ** 2)
    t = lambda q: math.tan(math.pi / 4 - q / 2) / ((1 - e * math.sin(q)) / (1 + e * math.sin(q))) ** (e / 2)
    p1, p2, l0 = math.radians(49.8333339), math.radians(51.16666723333333), math.radians(4.367486666666666)
    n = (math.log(m(p1)) - math.log(m(p2))) / (math.log(t(p1)) - math.log(t(p2))); F = m(p1) / (n * t(p1) ** n); R = a * F * t(p) ** n; th = n * (l - l0)
    return 150000.013 + R * math.sin(th), 5400088.438 - R * math.cos(th)


def plat(s): return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")).strip()


class Flux:
    def __init__(self, chemin): self.z = zipfile.ZipFile(chemin)
    def lignes(self, nom):
        with self.z.open(nom + ".txt") as f:
            r = csv.reader(io.TextIOWrapper(f, encoding="utf-8-sig")); h = next(r); yield h; yield from r
    def table(self, nom):
        it = self.lignes(nom); h = next(it)
        for r in it: yield dict(zip(h, r))


def masques(F, debut):
    """service → les jours où il roule, un bit par jour à partir de « debut »."""
    J = [debut + dt.timedelta(k) for k in range(JOURS)]; rang = {j.strftime("%Y%m%d"): k for k, j in enumerate(J)}; M = collections.defaultdict(int)
    for r in F.table("calendar"):
        for k, j in enumerate(J):
            if r[JSEM[j.weekday()]] == "1" and r["start_date"] <= j.strftime("%Y%m%d") <= r["end_date"]: M[r["service_id"]] |= 1 << k
    it = F.lignes("calendar_dates"); h = next(it); s, d, x = h.index("service_id"), h.index("date"), h.index("exception_type")
    for r in it:
        k = rang.get(r[d])
        if k is None: continue
        if r[x] == "1": M[r[s]] |= 1 << k
        else: M[r[s]] &= ~(1 << k)
    return M


def minutes(t): h, m, _ = t.split(":"); return int(h) * 60 + int(m)


def lisible(s):
    """« GARE DE L'OUEST » → « Gare de l'Ouest », quand la traduction manque."""
    if s != s.upper(): return s
    t = re.sub(r"[^\W\d_]+", lambda m: m.group(0).capitalize(), s.lower())
    return re.sub(r"(?<!^)\b(De|Du|Des|La|Le|Les|Et|Au|Aux|En|Van|Den|Der|Het|L|D|Ten|Ter|Via|Bis)\b", lambda m: m.group(0).lower(), t)


class Reseau:
    def __init__(self, debut, n):
        self.debut, self.n = debut, n; self.grille = collections.defaultdict(list); self.lignes, self.rl, self.arrets, self.dest, self.rd = [], {}, [], [], {}
        self.par = collections.defaultdict(lambda: collections.defaultdict(int))        # (ligne, destination, arrêts) → (départ, profil) → jours
        self.quai = collections.defaultdict(lambda: collections.defaultdict(int))       # (ligne, destination, arrêts), place → position du quai → courses

    def ligne(self, nom, mode, fond, texte, chez=""):
        k = (nom, mode, chez)
        if k not in self.rl: self.rl[k] = len(self.lignes); self.lignes.append([nom, mode, fond, texte] + [chez] * bool(chez))
        return self.rl[k]

    def touche(self, p):
        """À moins de trois cents mètres d'un quai de la STIB."""
        if not self.grille:
            for a in self.arrets:
                if a["op"] == "stib":
                    for x, y in a["pts"]: self.grille[int(x // 300), int(y // 300)].append((x, y))
        i, j = int(p[0] // 300), int(p[1] // 300); return any(math.hypot(x - p[0], y - p[1]) < 300 for u in (-1, 0, 1) for v in (-1, 0, 1) for x, y in self.grille.get((i + u, j + v), ()))

    def destination(self, fr, nl, brut=""):
        """Ce qui est écrit à l'avant du véhicule ; « brut » : tel que la STIB l'écrit aussi dans ses temps d'attente, quand cela diffère."""
        if plat(brut) == plat(fr): brut = ""
        k = (fr, nl, brut)
        if k not in self.rd: self.rd[k] = len(self.dest); self.dest.append([fr, nl, brut] if brut else [fr, nl] if nl != fr else [fr])
        return self.rd[k]

    def ajoute(self, F, op):
        noms = collections.defaultdict(dict)
        for r in F.table("translations") if "translations.txt" in F.z.namelist() else ():
            if r["table_name"] == "stops" or r["table_name"] == "trips": r["field_value"] and noms[r["field_value"]].setdefault(r["language"], r["translation"])
        def nom(s, l):
            x = noms.get(s, {}).get(l) or noms.get(s, {}).get("fr") or lisible(s)
            if op == "tec": x = re.sub(r"\b(?!SNCB\b|TEC\b|CHU\b|IKEA\b|UCL\b)[A-ZÀ-Ý][A-ZÀ-Ý'-]{2,}\b", lambda m: lisible(m.group(0)), x)      # « WATERLOO Gare » → « Waterloo Gare »
            return re.sub(r"\s+", " ", x).strip()
        # les arrêts : même nom, à moins de 260 mètres de proche en proche
        S = {r["stop_id"]: r for r in F.table("stops")}; pos = {}
        for s, r in S.items():
            try: pos[s] = lambert(float(r["stop_lat"]), float(r["stop_lon"]))
            except ValueError: continue
        dedans = lambda p: BOITE[0] < p[0] < BOITE[2] and BOITE[1] < p[1] < BOITE[3]; M = masques(F, self.debut); voisins = op in ("delijn", "tec")
        utiles = set()
        if voisins:                                    # seules comptent les courses qui touchent deux fois le réseau de la STIB
            pres = {s for s, p in pos.items() if dedans(p) and self.touche(p)}; tr = {r["trip_id"] for r in F.table("trips") if M.get(r["service_id"], 0) & (1 << self.n) - 1}; it = F.lignes("stop_times"); h = next(it); a, b = h.index("trip_id"), h.index("stop_id"); fois = collections.Counter(x[a] for x in it if x[b] in pres and x[a] in tr); bonnes = {k for k, v in fois.items() if v >= 2}
            it = F.lignes("stop_times"); h = next(it); utiles = {x[b] for x in it if x[a] in bonnes}
        quais = [s for s, r in S.items() if r["location_type"] in ("", "0") and s in pos and (s in utiles if voisins else op == "sncb" or dedans(pos[s]))]; G = {}; tas = collections.defaultdict(list)
        for s in quais: tas[plat(nom(S[s]["stop_name"], "fr"))].append(s)
        vers = {}
        for cle, l in sorted(tas.items()):
            reste = list(l)
            while reste:
                g = [reste.pop(0)]; k = 0
                while k < len(g):
                    p = pos[g[k]]; k += 1
                    for s in list(reste):
                        if math.hypot(pos[s][0] - p[0], pos[s][1] - p[1]) < 260 or S[s]["parent_station"] and S[s]["parent_station"] == S[g[k - 1]]["parent_station"]: g.append(s); reste.remove(s)
                i = len(self.arrets); fr = nom(S[g[0]]["stop_name"], "fr"); nl = nom(S[g[0]]["stop_name"], "nl")
                self.arrets.append(dict(fr=fr, nl=nl, op=op, quais=g, modes=set(), pts=[], xy=pos[g[0]], loin=not dedans(pos[g[0]])))
                for s in g: vers[s] = i
        entrees = collections.defaultdict(list)
        for s, r in S.items():
            if r["location_type"] == "2" and r["parent_station"] and s in pos: entrees[r["parent_station"]].append(pos[s])
        parnom = {plat(r["stop_name"]): (nom(r["stop_name"], "fr"), nom(r["stop_name"], "nl")) for r in S.values()}
        def girouette(brut, dernier):
            """« HOP. MILITAIRE » → « Hôpital Militaire », le nom de l'arrêt quand on le reconnaît ; sinon le texte, en minuscules."""
            p = plat(brut)
            if p in parnom: return parnom[p]
            fr = nom(S[dernier]["stop_name"], "fr"); m, d = [x for x in p.split() if len(x) > 2], plat(fr).split()
            if m and "via" not in m and all(any(x.startswith(y[:4]) or y.startswith(x[:3]) and len(y) < 4 for x in d) for y in m): return fr, nom(S[dernier]["stop_name"], "nl")
            f = lambda s: re.sub(r"\s*-+>\s*", " → ", lisible(s)); return f(brut), f(noms.get(brut, {}).get("nl") or brut)
        # les lignes et les courses
        R = {}
        for r in F.table("routes"):
            m = MODE.get(r["route_type"])
            if op == "sncb":
                if not re.match(r"(?:S\d+|IC|L|P|BUS)$", r["route_short_name"]): continue      # pas de trains internationaux ; les bus qui remplacent un train partent de la gare
                m = "z"
            if m == "b" and re.match(r"N\d", r["route_short_name"]): m = "n"
            R[r["route_id"]] = (r["route_short_name"], m, r["route_color"], r["route_text_color"]) + (({"delijn": "D", "tec": "T"}[op],) if voisins else ())
        T = {}
        for r in F.table("trips"):
            j = M.get(r["service_id"], 0) & (1 << self.n) - 1
            if j and r["route_id"] in R and (not voisins or r["trip_id"] in bonnes): T[r["trip_id"]] = (r["route_id"], j, r["trip_headsign"])
        P = collections.defaultdict(list); it = F.lignes("stop_times"); h = next(it); c = [h.index(x) for x in ("trip_id", "departure_time", "stop_id", "stop_sequence", "pickup_type", "drop_off_type")]
        for r in it:
            if r[c[0]] in T: P[r[c[0]]].append((int(r[c[3]]), r[c[1]], r[c[2]], r[c[4]], r[c[5]]))
        ferme = 0
        for t, l in P.items():
            rid, j, tete = T[t]; l.sort(); q = []
            for _, h_, s, monte, descend in l:
                if s not in vers: continue
                if op == "sncb" and monte == "1" and descend == "1": continue         # le train passe sans s'arrêter
                if monte == "1" and 0 < len(q) and _ != l[-1][0]: ferme += 1
                a = vers[s]
                if q and q[-1][0] == a: continue
                q.append((a, minutes(h_), s))
            if len(q) < 2 or op == "sncb" and R[rid][0] != "BUS" and not any(dedans(self.arrets[a]["xy"]) for a, _, _ in q): continue      # un train qui passe par Bruxelles, jusqu'à son terminus : on y rentre aussi, à Louvain ou à Nivelles
            L = self.ligne(*R[rid]); dern = l[-1][2]
            d = self.destination(nom(tete, "fr"), nom(tete, "nl")) if op != "stib" else self.destination(*girouette(tete, dern), brut=tete)
            seq = tuple(a for a, _, _ in q); t0 = q[0][1]
            for a in seq[:]: self.arrets[a]["modes"].add(R[rid][1])
            self.par[L, d, seq][t0, tuple(x - t0 for _, x, _ in q)] |= j
            if R[rid][1] in "tbn" and op != "sncb":
                for i, (_, _, s) in enumerate(q): self.quai[(L, d, seq), i][None if R[rid][1] == "t" and (op == "stib" and s in SOUS or S[s]["parent_station"]) else (round(pos[s][0]), round(pos[s][1]))] += 1
        for a in self.arrets:
            if a["op"] != op: continue
            pts = []; ent = [p for s in a["quais"] for p in entrees.get(S[s]["parent_station"], [])] if "m" in a["modes"] else []
            for p in ent + [pos[s] for s in a["quais"] if not (ent and entrees.get(S[s]["parent_station"]))]:
                if all(math.hypot(p[0] - x, p[1] - y) > 25 for x, y in pts): pts.append(p)
            a["pts"] = pts[:14]; a["codes"] = sorted({int(re.sub(r"\D", "", s)) for s in a["quais"] if re.fullmatch(r"\d{1,4}[A-Z]?", s)}) if op == "stib" else []
            if op == "sncb": a["uic"] = next((int(m[1]) for m in (re.search(r"\b(8\d{6})(?:_|$)", s) for s in a["quais"]) if m), 0)
        print("%s : %d courses, %d parcours en tout, %d montées fermées en route" % (op, len(P), len(self.par), ferme))

    def pied(self, A):
        """D'un arrêt au suivant à pied : à moins de 380 mètres, à 4,7 km/h avec un détour d'un tiers, une minute de marge, une de plus sous terre."""
        G, out = collections.defaultdict(list), []
        for k, a in enumerate(A):
            for x, y in a["pts"]: G[int(x // 400), int(y // 400)].append((k, x, y))
        for k, a in enumerate(A):
            d = {}
            for x, y in a["pts"]:
                i, j = int(x // 400), int(y // 400)
                for u in (-1, 0, 1):
                    for v in (-1, 0, 1):
                        for b, p, q in G.get((i + u, j + v), ()):
                            if b > k: d[b] = min(d.get(b, 1e9), math.hypot(p - x, q - y))
            for b, l in sorted(d.items()):
                if l <= 380: out.append((k, b, math.ceil(l * 1.3 / 78) + 1 + bool((a["modes"] | A[b]["modes"]) & {"m", "z"})))
        return out

    def ecrit(self, chemin, entete):
        sert = sorted({a for (_, d, seq) in self.par for a in seq}, key=lambda a: (self.arrets[a]["loin"], a)); dehors = sum(not self.arrets[a]["loin"] for a in sert); rg = {a: k for k, a in enumerate(sert)}; A = [self.arrets[a] for a in sert]
        ms = sorted({m for v in self.par.values() for m in v.values()}); rm = {m: k for k, m in enumerate(ms)}
        x0, y0 = int(BOITE[0]), int(BOITE[1]); col = []; u8 = lambda l: col.append(bytes(l)); u16 = lambda l: col.append(struct.pack("<%dH" % len(l), *l))
        PAR = sorted(self.par.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2]))
        u8([len(a["pts"]) for a in A]); u8([len(a["codes"]) for a in A]); pts = [(round(p[0] / 10), round(p[1] / 10)) if a["loin"] else (round(p[0]) - x0, round(p[1]) - y0) for a in A for p in a["pts"]]
        u16([p[0] for p in pts]); u16([p[1] for p in pts]); u16([c for a in A for c in a["codes"]])
        u16([k[0] for k, _ in PAR]); u16([k[1] for k, _ in PAR]); u8([len(k[2]) for k, _ in PAR]); u16([rg[a] for k, _ in PAR for a in k[2]])
        paires = self.pied(A); u16([a for a, _, _ in paires]); u16([b for _, b, _ in paires]); u8([m for _, _, m in paires])
        nprof, ncourses, profs, dep, prof, masq = [], [], [], [], [], []
        for (L, d, seq), C in PAR:
            pr = sorted({p for _, p in C}); rp = {p: k for k, p in enumerate(pr)}; nprof.append(len(pr))
            for p in pr:
                dl = [b - a for a, b in zip(p, p[1:])]
                assert all(0 <= x <= 255 for x in dl), (self.lignes[L], p); profs += dl
            l = sorted((t, rp[p], rm[m]) for (t, p), m in C.items()); ncourses.append(len(l)); av = 0
            for t, p, m in l: dep.append(t - av); av = t; prof.append(p); masq.append(m)
        assert max(nprof) < 256 and max(ncourses) < 65536 and len(ms) < 65536
        u8(nprof); u16(ncourses); u8(profs); u16(dep); u8(prof); u16(masq)
        # les quais : celui de neuf courses sur dix au moins ; sinon on ne dit rien
        QA, rgq = [[] for _ in A], []
        for k, _ in PAR:
            for i, a in enumerate(k[2]):
                c = self.quai.get((k, i)); p, n = max(c.items(), key=lambda z: z[1]) if c else (None, 0)
                if c and p is None and n >= .9 * sum(c.values()): rgq.append(254); continue
                if not c or n < .9 * sum(c.values()) or p is None or self.arrets[a]["loin"] or not (0 <= p[0] - x0 < 65536 and 0 <= p[1] - y0 < 65536): rgq.append(255); continue
                l = QA[rg[a]]; j = next((j for j, z in enumerate(l) if math.hypot(z[0] - p[0], z[1] - p[1]) < 4), -1)
                if j < 0: j = len(l); l.append(p)
                rgq.append(j)
        assert max(len(l) for l in QA) < 254
        u8([len(l) for l in QA]); u16([p[0] - x0 for l in QA for p in l]); u16([p[1] - y0 for l in QA for p in l]); u8(rgq)
        E = dict(entete, v=2, du=self.debut.isoformat(), n=self.n, x0=x0, y0=y0, dehors=dehors, lignes=self.lignes, arrets=[[a["fr"]] + ([a["nl"]] if a["nl"] != a["fr"] else []) for a in A], dest=self.dest, masques=ms, gares=[x for k, a in enumerate(A) if a.get("uic") for x in (k, a["uic"])],
                 nb=dict(paires=len(paires), points=len(pts), codes=sum(len(a["codes"]) for a in A), parcours=len(PAR), suite=sum(len(k[2]) for k, _ in PAR), profils=len(profs), courses=len(dep), quais=sum(len(l) for l in QA)))
        j = json.dumps(E, ensure_ascii=False, separators=(",", ":")).encode(); brut = b"SBTC" + struct.pack("<I", len(j)) + j + b"".join(col)
        with open(chemin, "wb") as f, gzip.GzipFile(fileobj=f, mode="wb", compresslevel=9, mtime=0) as g: g.write(brut)
        if os.environ.get("TC_QUAIS"): json.dump({s: k for k, a in enumerate(A) for s in a["quais"]}, open(os.environ["TC_QUAIS"], "w"))      # pour les essais
        print("%s : %d arrêts, %d lignes, %d parcours, %d courses, %d masques ; %d ko, %d ko en gzip ; colonnes %s" % (os.path.basename(chemin), len(A), len(self.lignes), len(PAR), len(dep), len(ms), len(brut) // 1000, os.path.getsize(chemin) // 1000, [len(c) // 1000 for c in col]))
        return E


def fin(F):
    r = next(iter(F.table("feed_info"))); return r["feed_end_date"].strip(), r["feed_version"].strip()


def entete(chemin):
    """L'en-tête d'un tc.bin déjà publié, ou None."""
    try:
        with gzip.open(chemin) as f:
            if f.read(4) != b"SBTC": return None
            return json.loads(f.read(struct.unpack("<I", f.read(4))[0]))
    except Exception: return None


def telecharge(op, chemin):
    rq = urllib.request.Request(PORTAIL % op, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(rq, timeout=240) as r, open(chemin, "wb") as f: shutil.copyfileobj(r, f)
    print("%s : %d ko" % (op, os.path.getsize(chemin) // 1000)); return chemin


def bon(R, flux):
    """Un fichier tronqué ou un jour vide ne remplace pas de bons horaires."""
    j = {op: [0] * R.n for op in ("stib", "sncb", "delijn", "tec")}
    for (L, d, seq), C in R.par.items():
        l = R.lignes[L]; c = j["sncb" if l[1] == "z" else {"D": "delijn", "T": "tec"}[l[4]] if len(l) > 4 else "stib"]
        for m in C.values():
            for k in range(R.n): c[k] += m >> k & 1
    print("courses par jour : " + ", ".join("%s %d à %d" % (op, min(c), max(c)) for op, c in j.items() if op in flux)); R.jours = {op: j[op] for op in flux}
    return min(j["stib"]) > 7000 and min(j["sncb"]) > 250 and all(max(j[op]) > m for op, m in (("delijn", 300), ("tec", 20)) if op in flux) and {"1", "2", "5", "6"} <= {l[0] for l in R.lignes if l[1] == "m"}


def compose(flux, auj, sortie, verifie=True):
    """flux : { opérateur: fichier }, la STIB d'abord."""
    debut = auj - dt.timedelta(1); F = {op: Flux(f) for op, f in flux.items()}; V = {op: fin(f) for op, f in F.items()}
    n = min(JOURS, (min(dt.datetime.strptime(x, "%Y%m%d").date() for x, _ in V.values()) - debut).days + 1)
    if n < 2: print("horaires périmés : %s" % V); return None
    R = Reseau(debut, n)
    for op, f in F.items(): R.ajoute(f, op)
    if verifie and not bon(R, flux): print("horaires incomplets : on garde les précédents"); return None
    return R.ecrit(sortie, dict(le=auj.isoformat(), jours=getattr(R, "jours", {}), **{op: v for op, (_, v) in V.items()}))


# ----- ce qui vaut pour tout le réseau -----
RESEAU = re.compile(r"gr[èe]ve|\bactions? (?:syndicale|nationale|sociale|de gr)|manifestation|journée d.action|préavis|tout le réseau|ensemble du réseau|(?:réseau|service)s? (?:\w+ )?(?:perturb|minimum|réduit|limité|interrompu|adapté)|perturbations|gratuit", re.I)


def annonces(j):
    """Les annonces montrées à cent quais au moins et qui changent un trajet : { fr, nl, en }."""
    def l(x): return json.loads(x) if isinstance(x, str) else x or []
    out = []
    for m in j.get("results") or []:
        try:
            if len(l(m.get("points"))) < 100 and len(l(m.get("lines"))) < 25: continue
            for bloc in l(m.get("content")):
                for x in bloc.get("text") or []:
                    q = {k: re.sub(r"\s+", " ", str(x.get(k) or "")).strip()[:400] for k in ("fr", "nl", "en")}
                    if q["fr"] and RESEAU.search(q["fr"]) and q not in out: out.append(q)
        except (ValueError, AttributeError, TypeError): continue
    return out[:4]


def changes(avant, apres):
    """Les jours dont le nombre de courses a bougé de plus d'un douzième, chez la STIB ou la SNCB, entre deux fichiers."""
    if not avant or not apres or not avant.get("jours") or not apres.get("jours"): return []
    da, db = dt.date.fromisoformat(avant["du"]), dt.date.fromisoformat(apres["du"]); out = []
    for k in range(apres["n"]):
        i = (db - da).days + k
        for op in ("stib", "sncb"):
            a, b = avant["jours"].get(op) or [], apres["jours"].get(op) or []
            if 0 <= i < len(a) and k < len(b) and a[i] and abs(b[k] - a[i]) > a[i] / 12: out.append((db + dt.timedelta(k)).isoformat()); break
    return out


def avise(chemin, auj, avant, apres):
    try: v = json.load(open(chemin, encoding="utf-8"))
    except (OSError, ValueError): v = {}
    try:
        with urllib.request.urlopen(urllib.request.Request(ANNONCES, headers={"User-Agent": AGENT, "Accept": "application/json"}), timeout=60) as f: l = annonces(json.load(f))
    except Exception as e: print("annonces : %s" % e); l = v.get("l", []) if (auj - dt.date.fromisoformat(v.get("le", "2000-01-01"))).days < 2 else []
    # un changement reste signalé jusqu'à ce que le jour soit passé : qui n'ouvre l'app que le surlendemain doit relire aussi
    c = sorted({x for x in v.get("chg", []) if x >= auj.isoformat()} | set(changes(avant, apres))); q = {"le": auj.isoformat(), "tc": (apres or avant or {}).get("le", ""), "chg": c, "l": l}
    json.dump(q, open(chemin, "w", encoding="utf-8"), ensure_ascii=False); print("annonces du réseau : %d, jours changés : %s" % (len(l), ", ".join(c) or "aucun"))


def essai():
    """Un réseau inventé de trois lignes : dates d'exception, noms, quais réunis, girouettes, courses communes à plusieurs jours."""
    def zf(d):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            for k, v in d.items(): z.writestr(k + ".txt", "\n".join(v) + "\n")
        b.seek(0); return b
    la = lambda i: "%.6f,%.6f" % (50.84 + i * .006, 4.35)
    cal = "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date"
    stib = zf({"feed_info": ["feed_end_date,feed_version", "20270110,essai"], "calendar": [cal, "s,1,1,1,1,1,0,0,20270101,20270131", "d,0,0,0,0,0,1,1,20270101,20270131"], "calendar_dates": ["service_id,date,exception_type", "s,20270106,2", "d,20270106,1"],
        "translations": ["table_name,field_name,language,translation,field_value", "stops,stop_name,fr,Hôpital Militaire,HOPITAL MILITAIRE", "stops,stop_name,nl,Militair Hospitaal,HOPITAL MILITAIRE", "stops,stop_name,fr,Gare de l'Ouest,GARE DE L'OUEST", "stops,stop_name,nl,Weststation,GARE DE L'OUEST"],
        "routes": ["route_id,route_short_name,route_type,route_color,route_text_color", "r1,1,1,B5378C,FFFFFF", "r2,81,0,4C8B33,FFFFFF", "r3,N04,3,C44F97,FFFFFF"],
        "stops": ["stop_id,stop_name,stop_lat,stop_lon,location_type,parent_station", "0001,GARE DE L'OUEST," + la(0) + ",0,", "0002F,GARE DE L'OUEST," + la(.2) + ",0,", "0003,BOURSE," + la(1) + ",0,", "0004,HOPITAL MILITAIRE," + la(2) + ",0,"],
        "trips": ["route_id,service_id,trip_id,trip_headsign", "r1,s,t1,BOURSE", "r1,d,t2,BOURSE", "r2,s,t3,HOP. MILITAIRE", "r3,d,t4,GARE DE L'OUEST"],
        "stop_times": ["trip_id,departure_time,stop_id,stop_sequence,pickup_type,drop_off_type"] + ["t1,08:00:30,0001,1,0,0", "t1,08:04:59,0003,2,0,0", "t2,08:00:10,0001,1,0,0", "t2,08:04:20,0003,2,0,0", "t3,09:00:00,0001,1,0,0", "t3,09:01:00,0002F,2,0,0", "t3,09:05:00,0003,3,0,0", "t3,09:12:00,0004,4,0,0", "t4,25:10:00,0004,1,0,0", "t4,25:20:00,0001,2,0,0"]})
    sncb = zf({"feed_info": ["feed_end_date,feed_version", " 20270301, z"], "calendar": [cal, "z,0,0,0,0,0,0,0,20270101,20270301"], "calendar_dates": ["date,exception_type,service_id", "20270107,1,z"], "translations": ["table_name,field_name,field_value,language,translation", "stops,stop_name,Bruxelles-Midi,nl,Brussel-Zuid"],
        "routes": ["route_id,route_short_name,route_type,route_color,route_text_color", "a,S8,2,FFCD00,FFFFFF", "b,BUS,3,FFCD00,FFFFFF"], "stops": ["stop_id,stop_name,stop_lat,stop_lon,location_type,parent_station", "gs:nmbssncb:8814001_3,Bruxelles-Midi," + la(.5) + ",0,", "x,Bruxelles-Nord," + la(3) + ",0,", "loin,Gand,51.03,3.71,0,"],
        "trips": ["route_id,service_id,trip_id,trip_headsign", "a,z,u1,Gand"], "stop_times": ["trip_id,departure_time,stop_id,stop_sequence,pickup_type,drop_off_type", "u1,10:00:00,x,1,0,0", "u1,10:08:00,gs:nmbssncb:8814001_3,2,0,0", "u1,10:40:00,loin,3,0,0"]})
    # De Lijn : une course qui touche deux fois le réseau de la STIB, une autre une seule fois
    delijn = zf({"feed_info": ["feed_end_date,feed_version", "20270301,x"], "calendar": [cal, "v,1,1,1,1,1,1,1,20270101,20270301"], "calendar_dates": ["date,exception_type,service_id"], "routes": ["route_id,route_short_name,route_type,route_color,route_text_color", "q,R30,3,FFFFFF,B59E6A"],
        "stops": ["stop_id,stop_name,stop_lat,stop_lon,location_type,parent_station", "l1,Brussel Beurs," + la(1.02) + ",0,", "l2,Brussel Ziekenhuis," + la(2.02) + ",0,", "l3,Gooik Dorp,50.79,4.11,0,", "l4,Gooik Kerk,50.80,4.11,0,"], "trips": ["route_id,service_id,trip_id,trip_headsign", "q,v,w1,Gooik Dorp", "q,v,w2,Gooik Kerk"],
        "stop_times": ["trip_id,departure_time,stop_id,stop_sequence,pickup_type,drop_off_type", "w1,11:00:00,l2,1,0,0", "w2,12:00:00,l1,1,0,0", "w1,11:08:00,l1,2,0,0", "w2,12:30:00,l4,2,0,0", "w1,11:40:00,l3,3,0,0"]})
    def quais_de(chemin):
        b = gzip.open(chemin).read(); j = json.loads(b[8:8 + struct.unpack_from("<I", b, 4)[0]]); nq, su = j["nb"]["quais"], j["nb"]["suite"]; f = b[len(b) - su - 4 * nq - len(j["arrets"]):]
        return list(f[:len(j["arrets"])]), nq, list(f[len(f) - su:])
    with tempfile.TemporaryDirectory() as d:
        E = compose({"stib": stib, "sncb": sncb, "delijn": delijn}, dt.date(2027, 1, 5), os.path.join(d, "t.bin"), False); F = entete(os.path.join(d, "t.bin")); Q = quais_de(os.path.join(d, "t.bin"))
    V = [("en-tête relu", F == E), ("sept jours, du 4 au 10", (E["du"], E["n"]) == ("2027-01-04", 7)), ("noms français et néerlandais", ["Gare de l'Ouest", "Weststation"] in E["arrets"] and ["Bruxelles-Midi", "Brussel-Zuid"] in E["arrets"]), ("quais réunis, Gand en dernier", E["nb"]["parcours"] == 5 and len(E["arrets"]) == 9 and E["dehors"] == 7 and E["arrets"][7:] == [["Gand"], ["Gooik Dorp"]]),
         ("girouette", ["Hôpital Militaire", "Militair Hospitaal", "HOP. MILITAIRE"] in E["dest"] and ["Gand"] in E["dest"]), ("les jours", sorted(E["masques"]) == sorted({0b1111111, 0b0011011, 0b1100100, 0b0001000})), ("la même course en semaine et le week-end n'en fait qu'une", E["nb"]["courses"] == 5), ("De Lijn, une ligne et sa maison", ["R30", "b", "FFFFFF", "B59E6A", "D"] in E["lignes"]), ("de la Bourse de l'une à celle de l'autre, à pied", E["nb"]["paires"] >= 2)]
    V += [("les quais : un par arrêt servi, rien pour le métro ni le train", sum(Q[0]) == Q[1] and max(x for x in Q[2] if x < 254) < max(Q[0]) and Q[2].count(255) >= 4)]
    V += [("la gare et son code", [E["arrets"][E["gares"][0]][0], E["gares"][1:]] == ["Bruxelles-Midi", [8814001]])]
    m = lambda fr, pts, lg=0: {"content": json.dumps([{"text": [{"fr": fr, "nl": "x", "en": "y"}], "type": "Description"}]), "points": json.dumps([{"id": str(i)} for i in range(pts)]), "lines": json.dumps([{"id": str(i)} for i in range(lg)])}
    A = annonces({"results": [m("Grève nationale. Mardi 12/1, réseau fortement perturbé.", 236), m("Port du masque recommandé dans les lieux fréquentés.", 236), m("Travaux. Manifestation, bus 38 dévié.", 3), m("Nuit du 31/12 : transports  gratuits de 18h à 5h.", 0, 70), m("Action syndicale. Mer 13/1 service réduit.", 180), {"points": "[", "content": None}]})
    V += [("annonces du réseau, et elles seules", [q["fr"][:6] for q in A] == ["Grève ", "Nuit d", "Action"]), ("espaces rangés", "transports gratuits" in A[1]["fr"] if len(A) > 1 else False)]
    a0, a1 = {"du": "2027-01-04", "n": 4, "jours": {"stib": [100, 100, 100, 100], "sncb": [50, 50, 50, 50]}}, {"du": "2027-01-05", "n": 4, "jours": {"stib": [100, 100, 98, 7], "sncb": [50, 20, 50, 50]}}
    V += [("jours changés : le train du 6 seulement, le 8 est nouveau", changes(a0, a1) == ["2027-01-06"]), ("sans décompte d'avant, rien", changes({"du": "2027-01-04", "n": 4}, a1) == [])]
    for n, ok in V:
        if not ok: print("FAUX", n)
    print("%d vérifications, %d faux" % (len(V), sum(not ok for _, ok in V))); return all(ok for _, ok in V)


def garde(op, dossier, auj):
    """De Lijn et le TEC pèsent 230 Mo et changent peu : relus une fois par semaine, gardés entre-temps."""
    f, m = os.path.join(dossier, op + ".zip"), os.path.join(dossier, op + ".le")
    try:
        if (auj - dt.date.fromisoformat(open(m).read().strip())).days < 7 and zipfile.is_zipfile(f): print("%s : gardé du %s" % (op, open(m).read().strip())); return f
    except (OSError, ValueError): pass
    os.makedirs(dossier, exist_ok=True); telecharge(op, f + ".neuf"); os.replace(f + ".neuf", f); open(m, "w").write(auj.isoformat()); return f


def main():
    ap = argparse.ArgumentParser(); [ap.add_argument("--" + op) for op in OPS]; ap.add_argument("--sortie", default=os.path.join(ICI, "tc.bin")); ap.add_argument("--flux", default=os.path.join(ICI, "flux")); ap.add_argument("--jour"); ap.add_argument("--essai", action="store_true"); a = ap.parse_args()
    if a.essai: sys.exit(0 if essai() else 1)
    auj = dt.date.fromisoformat(a.jour) if a.jour else (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1)).date(); d = tempfile.mkdtemp(); v = entete(a.sortie); reste = (dt.date.fromisoformat(v["du"]) + dt.timedelta(v["n"]) - auj).days if v else 0
    flux = {op: getattr(a, op) for op in OPS if getattr(a, op)}
    if flux: compose(flux, auj, a.sortie); return
    neuf = None
    try:
        for op in ("stib", "sncb"): flux[op] = telecharge(OPS_BMC.get(op, "stibmivb"), os.path.join(d, op + ".zip"))
        pareil = v and v.get("v") == 2 and v.get("jours") and v.get("gares") and all(v[op] == fin(Flux(flux[op]))[1] for op in ("stib", "sncb"))      # la SNCB refait son fichier chaque nuit : trains des jours de grève compris
        if pareil and reste >= 12: print("horaires inchangés, encore %d jours" % reste)
        else:
            for op in ("delijn", "tec"):
                try: flux[op] = garde(op, a.flux, auj)
                except Exception as e:
                    print("%s : %s" % (op, e))
                    if reste >= 8: raise                    # sans De Lijn ou TEC, seulement s'il n'y a plus rien de frais
            neuf = compose(flux, auj, a.sortie)
    except Exception as e: print("on garde les horaires précédents (%s)" % e)
    finally: avise(os.path.join(os.path.dirname(os.path.abspath(a.sortie)), "avis.json"), auj, v, neuf); shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__": main()
