#!/usr/bin/env python3
"""Pobiera z OpenStreetMap (Overpass) fotoradary i odcinkowe pomiary PL, CZ, AT, DE do dane/. Tylko biblioteka standardowa."""
import json, math, os, sys, time, urllib.parse, urllib.request

SERWERY = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter"]
KRAJE = sys.argv[1:] or ["PL", "CZ", "AT", "DE"]
TU = os.path.dirname(os.path.abspath(__file__))


def pytaj(q):
    for proba in range(6):
        s = SERWERY[proba % len(SERWERY)]
        try:
            r = urllib.request.Request(s, urllib.parse.urlencode({"data": q}).encode(), {"User-Agent": "section-control-list/1.0"})
            o = json.load(urllib.request.urlopen(r, timeout=300))
            if "error" in o.get("remark", ""):
                raise RuntimeError(o["remark"])
            return o
        except Exception as e:
            print("  ponawiam:", s, e, file=sys.stderr)
            time.sleep(20 * (proba + 1))
    sys.exit("Overpass nie odpowiada")


def p(g):
    return [round(g["lat"], 6), round(g["lon"], 6)]


def metry(a, b):
    k = math.radians(1) * 6371008.8
    return math.hypot((a[0] - b[0]) * k, (a[1] - b[1]) * k * math.cos(math.radians(a[0])))


# Austriackie odcinkowe pomiary w tunelach, których brakuje w mapie jako pomiary (lista: Autorevue 2024). Tu pobieram same tunele.
TUNELE = "Plabutsch|Arlberg|Kaiserm|Ehrentaler|Bindermichl|Niedernhart|Schönberg|Schmitten"

for kraj in KRAJE:
    obszar = f'area["ISO3166-1"="{kraj}"][admin_level=2]->.a;'
    w = pytaj(f'[out:json][timeout:280];{obszar}node[highway=speed_camera](area.a);out;')
    kamery = [{"id": e["id"], "p": p(e), "t": e.get("tags", {})} for e in w["elements"]]
    time.sleep(5)
    w = pytaj(f'[out:json][timeout:280];{obszar}rel[type=enforcement][enforcement~"average_speed|maxspeed"](area.a);out geom;')
    relacje = []
    for e in w["elements"]:
        r = {"id": e["id"], "t": e.get("tags", {}), "wezly": [], "drogi": []}
        for m in e.get("members", []):
            if m["type"] == "node" and "lat" in m:
                r["wezly"].append({"rola": m["role"], "id": m["ref"], "p": p(m)})
            elif m["type"] == "way":
                g = [p(x) for x in m.get("geometry", []) if x]
                if len(g) > 1:       # do kierunku i długości wystarczą końce i suma
                    r["drogi"].append({"rola": m["role"], "id": m["ref"], "m": round(sum(metry(a, b) for a, b in zip(g, g[1:]))), "pocz": g[:4], "kon": g[-4:]})
        relacje.append(r)
    tunele = []
    if kraj == "AT":
        time.sleep(5)
        w2 = pytaj(f'[out:json][timeout:280];{obszar}way(area.a)[highway~"^(motorway|trunk|primary)$"][tunnel][~"name"~"{TUNELE}"];out tags geom;')
        for e in w2["elements"]:
            g = [p(x) for x in e.get("geometry", []) if x]
            tunele.append({"id": e["id"], "t": {k: v for k, v in e["tags"].items() if "name" in k or k in ("ref", "oneway", "maxspeed", "highway")},
                           "m": round(sum(metry(a, b) for a, b in zip(g, g[1:]))), "pocz": g[:4], "kon": g[-4:]})
        print("drogi w tunelach", len(tunele))
    os.makedirs(os.path.join(TU, "dane"), exist_ok=True)
    with open(os.path.join(TU, "dane", kraj + ".json"), "w") as f:
        json.dump({"data": w.get("osm3s", {}).get("timestamp_osm_base"), "kamery": kamery, "relacje": relacje, "tunele": tunele}, f, ensure_ascii=False, separators=(",", ":"))
    print(kraj, "kamery", len(kamery), "odcinki", sum(r["t"].get("enforcement") == "average_speed" for r in relacje), "relacje maxspeed", sum(r["t"].get("enforcement") == "maxspeed" for r in relacje))
    time.sleep(10)
