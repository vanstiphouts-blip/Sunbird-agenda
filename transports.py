#!/usr/bin/env python3
"""Les horaires de la STIB et des trains à Bruxelles, assez petits pour tenir dans un téléphone.

Source : STIB-MIVB et SNCB-NMBS, données ouvertes publiées par la Belgian Mobility Company
(https://data.belgianmobility.io), licence Creative Commons Attribution 4.0. Deux requêtes par nuit, sans clé.

    python3 transports.py [--stib stib.zip] [--sncb sncb.zip] [--sortie tc.bin]

tc.bin est un flux gzip : « SBTC », la longueur d'un en-tête JSON (u32), l'en-tête, puis des colonnes de nombres.
Un arrêt réunit les quais de même nom à moins de 260 mètres.
À partir de « dehors », ce sont les gares du reste du pays où va un train qui passe par Bruxelles ; leurs coordonnées sont en dizaines de mètres. Un parcours est une suite d'arrêts d'une ligne ;
une course, l'heure de départ de son premier arrêt, un profil (les minutes écoulées à chaque arrêt) et un masque
(les jours où elle roule, à partir du premier jour de l'en-tête).
"""
import argparse, collections, csv, datetime as dt, gzip, io, json, math, os, re, shutil, struct, sys, tempfile, unicodedata, urllib.request, zipfile

ICI = os.path.dirname(os.path.abspath(__file__))
AGENT = "sunbird-agenda/1.0 (agenda pour l'app Sunbird; https://github.com/vanstiphouts-blip/sunbird-agenda)"
PORTAIL = "https://api-management-discovery-production.azure-api.net/api/gtfs/feed/%s/static"
JOURS = 28
BOITE = (138300.0, 158200.0, 160300.0, 181000.0)            # Lambert 72 : la Région et ses bords
JSEM = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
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
        self.debut, self.n = debut, n; self.lignes, self.rl, self.arrets, self.dest, self.rd = [], {}, [], [], {}
        self.par = collections.defaultdict(lambda: collections.defaultdict(int))        # (ligne, destination, arrêts) → (départ, profil) → jours

    def ligne(self, nom, mode, fond, texte):
        k = (nom, mode)
        if k not in self.rl: self.rl[k] = len(self.lignes); self.lignes.append([nom, mode, fond, texte])
        return self.rl[k]

    def destination(self, fr, nl, brut=""):
        """Ce qui est écrit à l'avant du véhicule ; « brut » : tel que la STIB l'écrit aussi dans ses temps d'attente, quand cela diffère."""
        if plat(brut) == plat(fr): brut = ""
        k = (fr, nl, brut)
        if k not in self.rd: self.rd[k] = len(self.dest); self.dest.append([fr, nl, brut] if brut else [fr, nl] if nl != fr else [fr])
        return self.rd[k]

    def ajoute(self, F, op):
        noms = collections.defaultdict(dict)
        for r in F.table("translations"):
            if r["table_name"] == "stops" or r["table_name"] == "trips": noms[r["field_value"]].setdefault(r["language"], r["translation"])
        def nom(s, l):
            x = noms.get(s, {}).get(l) or noms.get(s, {}).get("fr") or lisible(s)
            return re.sub(r"\s+", " ", x).strip()
        # les arrêts : même nom, à moins de 260 mètres de proche en proche
        S = {r["stop_id"]: r for r in F.table("stops")}; pos = {}
        for s, r in S.items():
            try: pos[s] = lambert(float(r["stop_lat"]), float(r["stop_lon"]))
            except ValueError: continue
        dedans = lambda p: BOITE[0] < p[0] < BOITE[2] and BOITE[1] < p[1] < BOITE[3]
        quais = [s for s, r in S.items() if r["location_type"] in ("", "0") and s in pos and (op == "sncb" or dedans(pos[s]))]; G = {}; tas = collections.defaultdict(list)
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
            R[r["route_id"]] = (r["route_short_name"], m, r["route_color"], r["route_text_color"])
        M = masques(F, self.debut); T = {}
        for r in F.table("trips"):
            j = M.get(r["service_id"], 0) & (1 << self.n) - 1
            if j and r["route_id"] in R: T[r["trip_id"]] = (r["route_id"], j, r["trip_headsign"])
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
                q.append((a, minutes(h_)))
            if len(q) < 2 or op == "sncb" and R[rid][0] != "BUS" and not any(dedans(self.arrets[a]["xy"]) for a, _ in q): continue      # un train qui passe par Bruxelles, jusqu'à son terminus : on y rentre aussi, à Louvain ou à Nivelles
            L = self.ligne(*R[rid]); dern = l[-1][2]
            d = self.destination(nom(tete, "fr"), nom(tete, "nl")) if op == "sncb" else self.destination(*girouette(tete, dern), brut=tete)
            seq = tuple(a for a, _ in q); t0 = q[0][1]
            for a in seq[:]: self.arrets[a]["modes"].add(R[rid][1])
            self.par[L, d, seq][t0, tuple(x - t0 for _, x in q)] |= j
        for a in self.arrets:
            if a["op"] != op: continue
            pts = []; ent = [p for s in a["quais"] for p in entrees.get(S[s]["parent_station"], [])] if "m" in a["modes"] else []
            for p in ent + [pos[s] for s in a["quais"] if not (ent and entrees.get(S[s]["parent_station"]))]:
                if all(math.hypot(p[0] - x, p[1] - y) > 25 for x, y in pts): pts.append(p)
            a["pts"] = pts[:14]; a["codes"] = sorted({int(re.sub(r"\D", "", s)) for s in a["quais"] if re.fullmatch(r"\d{1,4}[A-Z]?", s)}) if op == "stib" else []
        print("%s : %d courses, %d parcours en tout, %d montées fermées en route" % (op, len(P), len(self.par), ferme))

    def ecrit(self, chemin, entete):
        sert = sorted({a for (_, d, seq) in self.par for a in seq}, key=lambda a: (self.arrets[a]["loin"], a)); dehors = sum(not self.arrets[a]["loin"] for a in sert); rg = {a: k for k, a in enumerate(sert)}; A = [self.arrets[a] for a in sert]
        ms = sorted({m for v in self.par.values() for m in v.values()}); rm = {m: k for k, m in enumerate(ms)}
        x0, y0 = int(BOITE[0]), int(BOITE[1]); col = []; u8 = lambda l: col.append(bytes(l)); u16 = lambda l: col.append(struct.pack("<%dH" % len(l), *l))
        PAR = sorted(self.par.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2]))
        u8([len(a["pts"]) for a in A]); u8([len(a["codes"]) for a in A]); pts = [(round(p[0] / 10), round(p[1] / 10)) if a["loin"] else (round(p[0]) - x0, round(p[1]) - y0) for a in A for p in a["pts"]]
        u16([p[0] for p in pts]); u16([p[1] for p in pts]); u16([c for a in A for c in a["codes"]])
        u8([k[0] for k, _ in PAR]); u16([k[1] for k, _ in PAR]); u8([len(k[2]) for k, _ in PAR]); u16([rg[a] for k, _ in PAR for a in k[2]])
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
        E = dict(entete, du=self.debut.isoformat(), n=self.n, x0=x0, y0=y0, dehors=dehors, lignes=self.lignes, arrets=[[a["fr"]] + ([a["nl"]] if a["nl"] != a["fr"] else []) for a in A], dest=self.dest, masques=ms,
                 nb=dict(points=len(pts), codes=sum(len(a["codes"]) for a in A), parcours=len(PAR), suite=sum(len(k[2]) for k, _ in PAR), profils=len(profs), courses=len(dep)))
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


def bon(R):
    """Un fichier tronqué ou un jour vide ne remplace pas de bons horaires."""
    j = {"stib": [0] * R.n, "sncb": [0] * R.n}
    for (L, d, seq), C in R.par.items():
        c = j["sncb" if R.lignes[L][1] == "z" else "stib"]
        for m in C.values():
            for k in range(R.n): c[k] += m >> k & 1
    print("courses par jour : STIB %d à %d, trains %d à %d" % (min(j["stib"]), max(j["stib"]), min(j["sncb"]), max(j["sncb"])))
    return min(j["stib"]) > 7000 and min(j["sncb"]) > 250 and {"1", "2", "5", "6"} <= {l[0] for l in R.lignes if l[1] == "m"}


def compose(stib, sncb, auj, sortie, verifie=True):
    debut = auj - dt.timedelta(1); s, z = Flux(stib), Flux(sncb); fs, vs = fin(s); fz, vz = fin(z)
    n = min(JOURS, (min(dt.datetime.strptime(x, "%Y%m%d").date() for x in (fs, fz)) - debut).days + 1)
    if n < 2: print("horaires périmés : fin le %s et le %s" % (fs, fz)); return None
    R = Reseau(debut, n); R.ajoute(s, "stib"); R.ajoute(z, "sncb")
    if verifie and not bon(R): print("horaires incomplets : on garde les précédents"); return None
    return R.ecrit(sortie, dict(v=1, le=auj.isoformat(), stib=vs, sncb=vz))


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
        "routes": ["route_id,route_short_name,route_type,route_color,route_text_color", "a,S8,2,FFCD00,FFFFFF", "b,BUS,3,FFCD00,FFFFFF"], "stops": ["stop_id,stop_name,stop_lat,stop_lon,location_type,parent_station", "m,Bruxelles-Midi," + la(.5) + ",0,", "x,Bruxelles-Nord," + la(3) + ",0,", "loin,Gand,51.03,3.71,0,"],
        "trips": ["route_id,service_id,trip_id,trip_headsign", "a,z,u1,Gand"], "stop_times": ["trip_id,departure_time,stop_id,stop_sequence,pickup_type,drop_off_type", "u1,10:00:00,x,1,0,0", "u1,10:08:00,m,2,0,0", "u1,10:40:00,loin,3,0,0"]})
    with tempfile.TemporaryDirectory() as d:
        E = compose(stib, sncb, dt.date(2027, 1, 5), os.path.join(d, "t.bin"), False); F = entete(os.path.join(d, "t.bin"))
    V = [("en-tête relu", F == E), ("sept jours, du 4 au 10", (E["du"], E["n"]) == ("2027-01-04", 7)), ("noms français et néerlandais", ["Gare de l'Ouest", "Weststation"] in E["arrets"] and ["Bruxelles-Midi", "Brussel-Zuid"] in E["arrets"]), ("quais réunis, Gand en dernier", E["nb"]["parcours"] == 4 and len(E["arrets"]) == 6 and E["dehors"] == 5 and E["arrets"][5] == ["Gand"]),
         ("girouette", ["Hôpital Militaire", "Militair Hospitaal", "HOP. MILITAIRE"] in E["dest"] and ["Gand"] in E["dest"]), ("les jours", sorted(E["masques"]) == sorted({0b1111111, 0b0011011, 0b1100100, 0b0001000})), ("la même course en semaine et le week-end n'en fait qu'une", E["nb"]["courses"] == 4)]
    for n, ok in V:
        if not ok: print("FAUX", n)
    print("%d vérifications, %d faux" % (len(V), sum(not ok for _, ok in V))); return all(ok for _, ok in V)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--stib"); ap.add_argument("--sncb"); ap.add_argument("--sortie", default=os.path.join(ICI, "tc.bin")); ap.add_argument("--jour"); ap.add_argument("--essai", action="store_true"); a = ap.parse_args()
    if a.essai: sys.exit(0 if essai() else 1)
    auj = dt.date.fromisoformat(a.jour) if a.jour else (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1)).date(); d = tempfile.mkdtemp()
    stib = a.stib or telecharge("stibmivb", os.path.join(d, "stib.zip")); v = entete(a.sortie)
    if v and not a.stib:                        # les mêmes horaires de la STIB, relus il y a moins de trois jours, et deux semaines devant soi : rien à refaire
        reste = (dt.date.fromisoformat(v["du"]) + dt.timedelta(v["n"]) - auj).days
        if v["stib"] == fin(Flux(stib))[1] and (auj - dt.date.fromisoformat(v["le"])).days < 3 and reste >= 12: print("horaires inchangés, encore %d jours" % reste); return
    compose(stib, a.sncb or telecharge("nmbssncb", os.path.join(d, "sncb.zip")), auj, a.sortie)


if __name__ == "__main__": main()
