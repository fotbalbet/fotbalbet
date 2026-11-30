import json, os, sys, time, datetime as dt, urllib.request, urllib.parse

KEY = os.environ.get("API_FOOTBALL_KEY", "").strip()
BASE = "https://v3.football.api-sports.io"
# (id competiție, sezon). Sezonul 2026 = sezonul 2026-27.
LEAGUES = [(39, 2026),   # Premier League
           (140, 2026),  # La Liga
           (135, 2026),  # Serie A
           (78, 2026),   # Bundesliga
           (61, 2026),   # Ligue 1
           (2, 2026),    # Champions League
           (3, 2026),    # Europa League
           (848, 2026)]  # Conference League
DAYS_AHEAD = 7         # câte zile înainte arată în lista de meciuri
BUDGET = int(os.environ.get("BUDGET", "85"))   # câte meciuri noi cu statistici ia pe rulare
PAUSE = float(os.environ.get("PAUSE", "6.5"))  # secunde între cereri (planul gratuit are limită pe minut)
CACHE, OUT = "data/cache.json", "docs/data.json"
DONE = {"FT", "AET", "PEN"}
MAP = {"Shots on Goal": "s", "Fouls": "f", "Corner Kicks": "c", "Offsides": "o",
       "Yellow Cards": "y", "Red Cards": "r", "Ball Possession": "pos"}
calls = 0


def api(path, **params):
    global calls
    if calls:
        time.sleep(PAUSE)
    calls += 1
    url = BASE + path + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"x-apisports-key": KEY})
    with urllib.request.urlopen(req, timeout=60) as r:
        d = json.load(r)
    if d.get("errors"):
        msg = "Eroare API: %s" % d["errors"]
        if "plan" in str(d["errors"]).lower() or "season" in str(d["errors"]).lower():
            msg += "\nProbabil planul gratuit nu are acces la sezonul curent."
        sys.exit(msg)
    return d["response"]


def num(v):
    if v is None:
        return 0
    if isinstance(v, str):
        v = v.replace("%", "")
    try:
        return int(float(v))
    except ValueError:
        return 0


def parse(resp):
    out = {}
    for e in resp:
        o = {}
        for s in e["statistics"]:
            k = MAP.get(s["type"])
            if k:
                o[k] = num(s["value"])
        out[e["team"]["name"]] = o
    return out


def main():
    if not KEY:
        sys.exit("Lipsește cheia API_FOOTBALL_KEY")
    os.makedirs("data", exist_ok=True)
    os.makedirs("docs", exist_ok=True)
    cache = json.load(open(CACHE, encoding="utf-8")) if os.path.exists(CACHE) else {}
    fixtures = []
    for lid, season in LEAGUES:
        fixtures += api("/fixtures", league=lid, season=season)
    left = BUDGET
    for f in sorted(fixtures, key=lambda x: x["fixture"]["date"], reverse=True):  # întâi cele mai recente
        fid = str(f["fixture"]["id"])
        if f["fixture"]["status"]["short"] not in DONE or fid in cache or left <= 0:
            continue
        left -= 1
        st = parse(api("/fixtures/statistics", fixture=fid))
        ht = f["score"]["halftime"]
        cache[fid] = {"d": f["fixture"]["date"][:10], "h": f["teams"]["home"]["name"],
                      "a": f["teams"]["away"]["name"], "gh": f["goals"]["home"], "ga": f["goals"]["away"],
                      "hh": ht["home"], "ha": ht["away"], "st": st}
        json.dump(cache, open(CACHE, "w", encoding="utf-8"), ensure_ascii=False)

    teams = {}
    for e in sorted(cache.values(), key=lambda x: x["d"]):
        if e["gh"] is None or e["ga"] is None:
            continue
        for side, tt in (("h", "A"), ("a", "D")):
            o = "a" if side == "h" else "h"
            me, op = e[side], e[o]
            m = {"t": tt, "g": e["g" + side], "p": e["g" + o], "hg": e["h" + side], "hp": e["h" + o]}
            a, b = e["st"].get(me), e["st"].get(op)
            if a and b:
                for k in ("c", "y", "r", "s", "f", "o"):
                    m[k] = a.get(k, 0)
                    m[k + "2"] = b.get(k, 0)
                m["pos"] = a.get("pos")
            teams.setdefault(me, []).append({k: v for k, v in m.items() if v is not None})

    today = dt.date.today().isoformat()
    end = (dt.date.today() + dt.timedelta(days=DAYS_AHEAD)).isoformat()
    fx = []
    for f in fixtures:
        d = f["fixture"]["date"][:10]
        if f["fixture"]["status"]["short"] in ("NS", "TBD") and today <= d <= end:
            h, a = f["teams"]["home"]["name"], f["teams"]["away"]["name"]
            fx.append({"h": h, "a": a, "d": d})
            teams.setdefault(h, [])
            teams.setdefault(a, [])
    fx.sort(key=lambda x: x["d"])
    out = {"updated": dt.datetime.now(dt.timezone.utc).strftime("%d.%m.%Y %H:%M UTC"),
           "teams": [{"name": n, "m": m} for n, m in sorted(teams.items())], "fx": fx}
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False)
    print("Meciuri în arhivă: %d, meciuri viitoare: %d, cereri folosite: %d" % (len(cache), len(fx), calls))


if __name__ == "__main__":
    main()
