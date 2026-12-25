# -*- coding: utf-8 -*-
"""La page suivante d'une liste. Une salle qui montre vingt-cinq concerts et un bouton « Load more » en a souvent cent :
sans suivre ce bouton, le relevé s'arrêtait à la fin du mois sans que rien ne le dise. On ne devine pas d'adresse : on suit
le lien que la page donne elle-même, sur le même site."""
import re
import urllib.parse

MOT = re.compile(r"(?i)^\W*(?:suivante?s?|page suivante|next(?: page)?|volgende(?: pagina)?|older(?: posts| events)?|plus d.[ée]v[ée]nements|(?:load|show|view|see) more.*|meer (?:laden|tonen|weergeven).*|toon meer.*|voir plus.*|afficher plus.*|charger plus.*|[ée]v[ée]nements suivants|next events)\W*$")
CLASSE = re.compile(r"(?i)\bnext\b|pager__item--next|load-?more|nav-next|page-next|pagination-next")
PAGE = re.compile(r"(?i)(?:[?&](?:page|paged|p|pg|_page|e-page-\w+|query-\d+-page|sf_paged|tx_\w+%5B\w*page\w*%5D|start|offset)=(\d+)|/page/(\d+)/?$|/pagina/(\d+)/?$|/p(\d+)/?$)")


def _pager(a):
    e = a
    for _ in range(5):
        if e is None: return False
        if re.search(r"(?i)pag(?:er|ination|inate|e-numbers|enavi)|nav-links|load-?more|infinite", (e.get("class") or "") + " " + (e.get("id") or "") + " " + " ".join(k for k in e.attrib if k.startswith("data-"))): return True
        e = e.getparent()
    return False


def suivante(d, vrai, vus):
    """L'adresse de la page qui suit celle-ci, ou rien."""
    base = urllib.parse.urlparse(vrai); hote = base.netloc.replace("www.", ""); m = PAGE.search(vrai); ici = int(next(g for g in m.groups() if g)) if m else None; cand = []
    for a in d.iter("a", "link", "button"):
        h = (a.get("href") or a.get("data-href") or a.get("data-url") or a.get("data-next-page") or "").strip()
        if not h or h.startswith(("#", "javascript", "mailto", "tel")): continue
        try: y = urllib.parse.urljoin(vrai, h); q = urllib.parse.urlparse(y)
        except ValueError: continue
        if q.netloc.replace("www.", "") != hote: continue
        y = q._replace(fragment="").geturl()
        if y in vus or y == vrai: continue
        rel = (a.get("rel") or "").lower().split(); t = " ".join((a.text_content() if a.tag != "link" else "").split()); lab = a.get("aria-label") or a.get("title") or ""; cl = (a.get("class") or "") + " " + ((a.getparent().get("class") or "") if a.getparent() is not None else "")
        pg = PAGE.search(y); meme = q.path.rstrip("/") == base.path.rstrip("/") or re.sub(r"/(?:page|pagina)/\d+$|/p\d+$", "", q.path.rstrip("/")) == re.sub(r"/(?:page|pagina)/\d+$|/p\d+$", "", base.path.rstrip("/"))
        if not meme: continue
        n = int(next(g for g in pg.groups() if g)) if pg else None
        if n is not None and ici is not None and n <= ici: continue
        fort = "next" in rel or MOT.match(t) or MOT.match(lab) or CLASSE.search(cl)
        if fort and (pg or "next" in rel or q.query != base.query): cand.append((0 if pg else 1, n or 0, y))
        elif pg and _pager(a) and re.fullmatch(r"\W*\d{1,3}\W*", t or "") and n <= (ici if ici is not None else 1) + 1: cand.append((2, n, y))
    return min(cand)[2] if cand else None
