#!/usr/bin/env python3
"""Z dane/*.json (pobierz.py) robi b/*.json (mapa w kwadratach 1°) i spis.json. Te pliki czyta zegarek; opis rekordów w README."""
import collections, glob, json, math, os, re, shutil, sys, zlib

TU = os.path.dirname(os.path.abspath(__file__))
K = math.radians(1) * 6371008.8


def metry(a, b):
    return math.hypot((a[0] - b[0]) * K, (a[1] - b[1]) * K * math.cos(math.radians(a[0])))


def kurs(a, b):
    return round(math.degrees(math.atan2((b[1] - a[1]) * math.cos(math.radians(a[0])), b[0] - a[0]))) % 360


def roznica(a, b):
    return abs((a - b + 180) % 360 - 180)


def limit(*tagi):
    for t in tagi:
        m = re.match(r"\s*(\d+)\s*(km/h)?\s*$", t.get("maxspeed", ""))
        if m:
            return int(m.group(1))
    return 0


def kierunek(g, od_konca=False):
    """Kierunek jazdy na pierwszych (albo ostatnich) co najmniej 20 m linii."""
    if od_konca:
        for a in reversed(g[:-1]):
            if metry(a, g[-1]) >= 20:
                return kurs(a, g[-1])
    else:
        for b in g[1:]:
            if metry(g[0], b) >= 20:
                return kurs(g[0], b)
    return kurs(g[0], g[-1])


def przy(punkt, drogi, poczatek):
    """Kierunek jazdy w bramce z drogi, która się w niej zaczyna (kończy); drogi mogą być narysowane pod prąd."""
    for d in drogi:
        a, b = d["pocz"], d["kon"]
        opcje = [(a[0], lambda: kierunek(a)), (b[-1], lambda: kierunek(b[::-1]))] if poczatek else \
                [(b[-1], lambda: kierunek(b, True)), (a[0], lambda: kierunek(a[::-1], True))]
        for p, k in opcje:
            if metry(p, punkt) < 30:
                return k()
    return None


def srednia(r):
    return "average" in (r["t"].get("enforcement"), r["t"].get("enforcement:maxspeed")) or r["t"].get("enforcement") == "average_speed"


def odcinek(r):
    od = [w["p"] for w in r["wezly"] if w["rola"] == "from"]
    do = [w["p"] for w in r["wezly"] if w["rola"] == "to"]
    urz = [w["p"] for w in r["wezly"] if w["rola"] == "device"]
    if bool(od) != bool(do) and urz:        # brakuje jednego końca: stoi tam najdalsze urządzenie
        d = max(urz, key=lambda p: metry(p, (od or do)[0]))
        od, do = od or [d], do or [d]
    if not od or not do or any(metry(l[0], x) > 60 for l in (od, do) for x in l):     # osobny punkt na każdym pasie jest w porządku
        return None, "nie ma jednego początku i końca"
    a, b = od[0], do[0]
    prosto = metry(a, b)
    if prosto < 200:
        return None, "za krótki"
    drogi = [d for d in r["drogi"] if d["rola"] in ("section", "")]
    suma = sum(d["m"] for d in drogi)
    m = round(suma if prosto * 0.98 <= suma <= prosto * 1.8 else prosto)
    ka, kb = przy(a, drogi, True), przy(b, drogi, False)
    ab = kurs(a, b)
    return [*(round(x * 1e5) for x in a), ab if ka is None else ka, *(round(x * 1e5) for x in b), ab if kb is None else kb, m, limit(r["t"])], \
        "ok" if ka is not None and kb is not None else "kierunek z linii prostej"


NIEZNANY, OBA = -1, -2
STRONY = dict(zip("N NNE NE ENE E ESE SE SSE S SSW SW WSW W WNW NW NNW".split(), (i * 22.5 for i in range(16))))


def wspolny(ks):
    """Z kierunków jazdy kilku wpisów: jeden, oba albo nieznany."""
    if not ks:
        return NIEZNANY
    obok = [k for k in ks if roznica(k, ks[0]) < 60]
    if len(obok) == len(ks):
        return ks[0]
    return OBA if all(roznica(k, ks[0]) > 120 for k in ks if k not in obok) else NIEZNANY


def kierunek_relacji(r, urzadzenie):
    """Z najkrótszego odcinka od 25 m między początkiem, fotoradarem i końcem: na zakręcie długi by mylił."""
    od = [w["p"] for w in r["wezly"] if w["rola"] == "from"][:1]
    do = [w["p"] for w in r["wezly"] if w["rola"] == "to"][:1]
    pary = [(x, y) for x, y in ((od, [urzadzenie]), ([urzadzenie], do), (od, do)) if x and y and metry(x[0], y[0]) >= 25]
    return kurs(*(z[0] for z in min(pary, key=lambda q: metry(q[0][0], q[1][0])))) if pary else None


def kierunek_z_tagu(kraj, t):
    """Tag direction mówi, w którą stronę patrzy fotoradar. Tam, gdzie da się to porównać z relacjami, w PL, CZ i DE
    w ok. 96% przypadków patrzy pod prąd jazdy. W Austrii bywa różnie, więc tam tagu nie używam."""
    w = t.get("direction", "").strip()
    if w in ("both", "forward;backward", "backward;forward"):
        return OBA
    if kraj == "AT":
        return NIEZNANY
    ks = []
    for x in w.split(";"):
        x = x.strip().upper()
        if x in STRONY:
            ks.append(STRONY[x])
        elif re.fullmatch(r"\d+(\.\d+)?", x):
            ks.append(float(x))
        else:
            return NIEZNANY
    return wspolny([round(k + 180) % 360 for k in ks])


# Według listy Autorevue (2024) odcinkowy pomiar obejmuje te tunele w obie strony, a w mapie go nie ma.
# Bramki są założone na wjeździe i wyjeździe z tunelu, więc prawdziwe mogą stać kawałek dalej.
# Bindermichl (A7) pomijam: pomiar obejmuje też sąsiedni tunel, więc końce byłyby złe.
TUNELE = [("A9", "Plabutsch"), ("S16", "Arlbergtunnel|Rosanna"), ("A22", "Kaiserm"), ("A2", "Ehrentaler"), ("B311", "Schmitten"), ("B311", "Schönberg")]


def tunele(d):
    for ref, nazwa in TUNELE:
        kraw = []
        for t in d.get("tunele", []):
            g = t["t"]
            if g.get("ref") != ref or "Galerie" in g.get("tunnel:name", "") or not re.search(nazwa, g.get("name", "") + g.get("tunnel:name", "")):
                continue
            kraw.append((tuple(t["pocz"][0]), tuple(t["kon"][-1]), t["m"], t["pocz"], t["kon"]))
            if g.get("oneway") != "yes":
                kraw.append((tuple(t["kon"][-1]), tuple(t["pocz"][0]), t["m"], t["kon"][::-1], t["pocz"][::-1]))
        pierwszy = 0
        for _ in range(2):       # dwie nitki albo jedna w obie strony
            def dalej(sciezka, byly):
                naj = sciezka
                for k in kraw:
                    if k[0] == sciezka[-1][1] and k[1] not in byly:
                        x = dalej(sciezka + [k], byly | {k[1]})
                        if sum(e[2] for e in x) > sum(e[2] for e in naj):
                            naj = x
                return naj
            naj = max((dalej([k], {k[0], k[1]}) for k in kraw), key=lambda x: sum(e[2] for e in x), default=[])
            m = sum(e[2] for e in naj)
            if m < 500 or m < pierwszy * 0.7:
                break
            pierwszy = pierwszy or m
            kraw = [k for k in kraw if k not in naj]
            a, b = naj[0], naj[-1]
            limity = [limit(t["t"]) for t in d["tunele"] if t["t"].get("ref") == ref and re.search(nazwa, t["t"].get("name", "") + t["t"].get("tunnel:name", ""))]
            yield [*(round(x * 1e5) for x in a[0]), kierunek(a[3]), *(round(x * 1e5) for x in b[1]), kierunek(b[4], True), m, collections.Counter(limity).most_common(1)[0][0]]


def fotoradary_kraju(kraj, d, bramki):
    kamery = {c["id"]: c for c in d["kamery"]}
    rel = collections.defaultdict(list)
    for r in d["relacje"]:
        if srednia(r):
            continue
        urz = {w["id"]: w["p"] for w in r["wezly"] if w["rola"] == "device"}
        if not urz:      # w Czechach relacje często nie wskazują fotoradaru: biorę najbliższy do 60 m
            blisko = min(((metry(w["p"], c["p"]), i) for w in r["wezly"] for i, c in kamery.items() if abs(c["p"][0] - w["p"][0]) < .001), default=(999, 0))
            if blisko[0] < 60:
                urz = {blisko[1]: kamery[blisko[1]]["p"]}
        for i, p in urz.items():
            rel[i].append((kierunek_relacji(r, p), limit(r["t"])))
            kamery.setdefault(i, {"p": p, "t": {}})
    for i, c in kamery.items():
        if i in bramki:
            continue
        k = wspolny([x[0] for x in rel[i] if x[0] is not None])
        if k == NIEZNANY:
            k = kierunek_z_tagu(kraj, c["t"])
        yield c["p"], limit(c["t"]) or max([x[1] for x in rel[i]] or [0]), k


def main():
    kwadraty = collections.defaultdict(dict)
    daty = []
    for plik in sorted(glob.glob(os.path.join(TU, "dane", "*.json"))):
        kraj = os.path.basename(plik)[:2]
        d = json.load(open(plik))
        daty.append(d["data"][:10])
        odcinki, licznik = [], collections.Counter()
        bramki = set()
        for r in d["relacje"]:
            if not srednia(r):
                continue
            bramki |= {w["id"] for w in r["wezly"]}
            o, powod = odcinek(r)
            licznik[powod] += 1
            if o and not any(metry([o[0] / 1e5, o[1] / 1e5], [x[0] / 1e5, x[1] / 1e5]) < 60 and roznica(o[2], x[2]) < 60 for x in odcinki):
                odcinki.append(o)
        fotoradary = [[round(p[0] * 1e5), round(p[1] * 1e5), l, k] for p, l, k in fotoradary_kraju(kraj, d, bramki)]
        for o in tunele(d):
            if not any(metry([o[0] / 1e5, o[1] / 1e5], [x[0] / 1e5, x[1] / 1e5]) < 1500 and roznica(o[2], x[2]) < 60 for x in odcinki):
                odcinki.append(o)
                licznik["z tunelu"] += 1
        print(kraj, "odcinki", len(odcinki), dict(licznik), "bez limitu", sum(o[7] == 0 for o in odcinki),
              "| fotoradary", len(fotoradary), "jeden kierunek", sum(f[3] >= 0 for f in fotoradary), "oba", sum(f[3] == OBA for f in fotoradary), "nieznany", sum(f[3] == NIEZNANY for f in fotoradary), "z limitem", sum(f[2] > 0 for f in fotoradary))
        for nazwa, lista in (("f", fotoradary), ("o", odcinki)):
            for x in lista:
                la, lo = x[0] / 1e5, x[1] / 1e5
                for k in {(math.floor(la + i), math.floor(lo + j)) for i in (-.045, 0, .045) for j in (-.07, 0, .07)}:
                    kwadraty[k].setdefault(kraj, {"f": [], "o": []})[nazwa].extend(x)
    cel = os.path.join(TU, "b")
    spis = os.path.join(TU, "spis.json")
    ile = sum(len(x["f"]) // 4 + len(x["o"]) // 8 for q in kwadraty.values() for x in q.values())
    if os.path.exists(spis) and ile < json.load(open(spis))["ile"] * 0.9:
        sys.exit(f"Tylko {ile} wpisów, dużo mniej niż poprzednio. Pobranie mogło być niepełne, nic nie zmieniam.")
    shutil.rmtree(cel, ignore_errors=True)
    os.makedirs(cel)
    k = []
    for (la, lo), dane in sorted(kwadraty.items()):
        t = json.dumps(dane, separators=(",", ":"))
        with open(os.path.join(cel, f"{la * 1000 + lo}.json"), "w") as f:
            f.write(t)
        k += [la * 1000 + lo, zlib.crc32(t.encode()) & 0x3FFFFFFF]
    r, m, d = min(daty).split("-")
    with open(spis, "w") as f:
        json.dump({"data": f"{d}.{m}.{r}", "nr": int(r + m + d), "ile": ile, "k": k}, f, separators=(",", ":"))
    w = [os.path.getsize(x) for x in glob.glob(cel + "/*.json")]
    print("kwadraty", len(w), "razem kB", sum(w) // 1000, "największy kB", max(w) // 1000, "wpisy", ile)


if __name__ == "__main__":
    main()
