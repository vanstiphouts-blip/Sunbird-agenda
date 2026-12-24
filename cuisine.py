# -*- coding: utf-8 -*-
"""Ce qu'on mange et ce qu'on trouve dans un lieu, en codes courts que l'app sait nommer dans trois langues.

`cuisines(etiquettes)` lit la clé cuisine d'OpenStreetMap (deux cents valeurs, écrites de toutes les façons) ; à défaut, le nom du lieu quand il le dit
en toutes lettres (« Pizzeria Venezia », « Friterie de la Barrière »). `plus(etiquettes)` relève le wifi, le halal, la réservation, le billard…
"""
import re
import unicodedata

DE = {
    "ital": "italian pasta italian_pizza sicilian sardinian roman piadina spaghetti_bolognese", "pizz": "pizza italian_pizza turkish_pizza",
    "belg": "belgian belgium regional local mussels flemish", "fran": "french alsatian breton lyonnaise", "bras": "brasserie bistro bistrot",
    "japo": "japanese sushi ramen nikkei soba udon izakaya", "sush": "sushi", "rame": "ramen",
    "thai": "thai", "viet": "vietnamese pho indochinese", "chin": "chinese sichuan cantonese taiwanese dim_sum dumplings hot_pot hotpot", "core": "korean",
    "indi": "indian south_indian pakistani bangladeshi curry pakora sri_lankan", "nepa": "nepalese tibetan", "asia": "asian noodle noodles cambodian indonesian malaysian filipino wok",
    "liba": "lebanese", "syri": "syrian", "orie": "arab arabic middle_eastern oriental palestinian persian iranian falafel iraqi afghan jordanian israeli egyptian",
    "turc": "turkish turc", "maro": "moroccan couscous tajine tunisian algerian maghreb", "grec": "greek gyros",
    "espa": "spanish tapas paella basque", "port": "portuguese", "mexi": "mexican tex-mex tacos burrito", "lati": "brazilian argentinian argentine peruvian colombian venezuelan latin_american chilean bolivian cuban south_american",
    "afri": "african ethiopian eritrean cameroonian senegalese west_african nigerian congolese malagasy ivorian rwandan", "rest": "romanian bulgarian polish georgian russian ukrainian balkan hungarian armenian azerbaijani caucasian moldovan serbian",
    "medi": "mediterranean", "burg": "burger hamburger american diner", "gril": "steak_house steak grill barbecue bbq meat argentinian churrasco", "pois": "seafood fish fish_and_chips oyster oysters",
    "frit": "friture fries chips fish_and_chips frites", "sand": "sandwich sandwiches bagel panini deli", "bols": "salad salads poke poke_bowl hawaiian healthy soup juice smoothie", "brun": "brunch breakfast",
    "cafe": "coffee_shop coffee", "the": "tea teahouse tea_shop bubble_tea", "douc": "cake waffle waffles pancake pancakes crepe crepes pastry pie dessert donut chocolate bakery", "glac": "ice_cream frozen_yogurt gelato",
    "gast": "fine_dining gastronomic", "keba": "kebab pita doner gyros", "poul": "chicken fried_chicken wings", "bio": "organic", "vinb": "wine wine_bar",
}
VERS = {}
for _c, _l in DE.items():
    for _v in _l.split(): VERS.setdefault(_v, []).append(_c)
NOM = [(re.compile(r"\b(?:" + r + r")\b"), c) for r, c in [
    ("pizz(?:a|as|eria|erias|erie|aiolo)", ["pizz"]), ("sushis?|sushiria", ["japo", "sush"]), ("ramen", ["japo", "rame"]), ("coffee|espresso|roasters?|torrefact\\w+", ["cafe"]), ("burgers?|hamburgers?", ["burg"]),
    ("wine ?(?:bar|house)|bars? a vins?|caves? a vins?|wijnbar|vinotheque|enoteca", ["vinb"]), ("thai|thailand\\w*", ["thai"]), ("salon de the|tea ?room", ["the"]), ("sandwich(?:s|es|erie)?|bagels?|broodjes\\w*", ["sand"]),
    ("pastas?|trattoria|osteria|ristorante|spaghetti", ["ital"]), ("brunch", ["brun"]), ("asian?|asie|noodles?|wok|street ?wok", ["asia"]), ("gelat[oi]|gelateria|glaciers?|ijssalon", ["glac"]), ("brasil|churrascaria", ["lati"]),
    ("tapas|bodega", ["espa"]), ("afri(?:ca|cain|caine|can)", ["afri"]), ("steak ?(?:house|huis)|steakhuis|grillades|rotisserie", ["gril"]), ("waffles?|gaufres?|crepes?|creperie|pannenkoeken\\w*", ["douc"]),
    ("liban(?:ais|aise)?|libanoo?|lebanon|lebanese|beyrouth", ["liba"]), ("mexican[oa]?|mexicain(?:e)?", ["mexi"]), ("indian|indien(?:ne)?|tandoori", ["indi"]), ("poke", ["bols"]), ("pitas?|kebab|durum|doner", ["keba"]),
    ("friterie|friture|frituur|fritkot|fritland|frites?", ["frit"]), ("chinois(?:e)?|chinese", ["chin"]), ("vietnam\\w*|pho", ["viet"]), ("coreen\\w*|korean", ["core"]), ("marocain\\w*|couscous|tajines?", ["maro"]), ("brasserie|taverne|bistrot?", ["bras"])]]
SPORT = {"billiards": "bill", "pool": "bill", "snooker": "bill", "darts": "flec", "table_soccer": "kick", "table_football": "kick"}


def _n(s):
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in unicodedata.normalize("NFD", (s or "").lower().replace("œ", "oe")) if unicodedata.category(c) != "Mn")).strip()


def cuisines(t):
    """Au plus quatre codes, dans l'ordre où la carte les donne ; le nom ne parle que si la carte se tait."""
    o = []
    for v in re.split(r"[;,/]", str(t.get("cuisine") or "").lower()):
        for c in VERS.get(re.sub(r"[\s-]+", "_", v.strip()), []):
            if c not in o: o.append(c)
    if not o:
        for r, cs in NOM:
            if r.search(_n(t.get("name"))): o += [c for c in cs if c not in o]
    return ",".join(o[:4])


def plus(t):
    """Les petites choses utiles, seulement quand elles sont affirmées."""
    o, oui = [], lambda k, *v: str(t.get(k) or "").lower() in (v or ("yes",))
    if oui("internet_access", "wlan", "yes", "wifi"): o.append("wifi")
    if oui("diet:halal", "yes", "only"): o.append("hala")
    if oui("diet:gluten_free", "yes", "only"): o.append("glut")
    if oui("reservation", "required"): o.append("reso")
    elif oui("reservation", "recommended"): o.append("resc")
    if oui("payment:cash", "only") or (oui("payment:cards", "no") and not oui("payment:maestro", "yes")): o.append("espe")
    elif oui("payment:cash", "no"): o.append("cart")
    for s in str(t.get("sport") or "").lower().split(";"):
        if SPORT.get(s.strip()) and SPORT[s.strip()] not in o: o.append(SPORT[s.strip()])
    if oui("live_music"): o.append("conc")
    if oui("lgbtq", "primary", "only"): o.append("lgbt")
    if oui("kids_area", "yes", "designated"): o.append("enfa")
    if oui("dog"): o.append("chie")
    return ",".join(o)


def depuis(t):
    """L'année d'ouverture, quand le lieu a une histoire."""
    m = re.match(r"(1[5-9]\d\d)(?:-\d\d)?(?:-\d\d)?$", str(t.get("start_date") or "").strip())
    return int(m[1]) if m else 0


def vege(t):
    return "v" if t.get("diet:vegan") in ("yes", "only") else "g" if t.get("diet:vegetarian") in ("yes", "only") else ""
