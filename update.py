import json, os, sys, time, datetime as dt, urllib.request, urllib.parse, urllib.error

KEY = os.environ.get("API_FOOTBALL_KEY", "").strip()
BASE = "https://v3.football.api-sports.io"
SEASON = 2026  # sezonul 2026-27
# (id competiție, nume). Poți adăuga sau scoate competiții.
LEAGUES = [(39, "Premier League"), (140, "La Liga"), (135, "Serie A"), (78, "Bundesliga"),
           (61, "Ligue 1"), (2, "Champions League"), (3, "Europa League"),
           (848, "Conference League"), (283, "Liga 1"), (88, "Eredivisie")]
LAST = 10          # câte meciuri recente păstrează pentru fiecare echipă
DAYS_AHEAD = 7     # câte zile înainte arată în lista de meciuri
RES_DAYS = 10      # rezultatele din ultimele zile, pentru validarea biletelor
MAX_REQ = int(os.environ.get("MAX_REQ", "6000"))   # limită de cereri pe rulare
PAUSE = float(os.environ.get("PAUSE", "0.4"))      # secunde între cereri
CACHE, OUT = "data/cache.json", "docs/data.json"
DONE = {"FT", "AET", "PEN"}
MAP = {"Shots on Goal": "s", "Fouls": "f", "Corner Kicks": "c", "Offsides": "o",
       "Yellow Cards": "y", "Red Cards": "r", "Ball Possession": "pos"}
calls = 0


def api(path, **params):
    global calls
    for _ in range(4):
        if calls:
            time.sleep(PAUSE)
        calls += 1
        req = urllib.request.Request(BASE + path + "?" + urllib.parse.urlencode(params),
                                     headers={"x-apisports-key": KEY})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                d = json.load(r)
        except urllib.error.HTTPError as e:
            sys.exit("Eroare HTTP %s" % e.code)
        err = d.get("errors")
        if err:
            if "ratelimit" in str(err).lower():
                time.sleep(61)
                continue
            msg = "Eroare API: %s" % err
            if "plan" in str(err).lower() or "season" in str(err).lower():
                msg += "\nProbabil planul nu are acces la acest sezon. Verifică planul pe dashboard."
            sys.exit(msg)
        return d["response"]
    sys.exit("Prea multe cereri într-un minut. Încearcă mai târziu.")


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


def rec(f, as_home, st):
    h, a = f["teams"]["home"]["name"], f["teams"]["away"]["name"]
    gh, ga = f["goals"]["home"], f["goals"]["away"]
    ht = f["score"]["halftime"]
    me, op = (h, a) if as_home else (a, h)
    g, p = (gh, ga) if as_home else (ga, gh)
    hg, hp = (ht["home"], ht["away"]) if as_home else (ht["away"], ht["home"])
    m = {"t": "A" if as_home else "D", "g": g, "p": p}
    if hg is not None and hp is not None:
        m["hg"], m["hp"] = hg, hp
    x, y = st.get(me), st.get(op)
    if x and y:
        for k in ("c", "y", "r", "s", "f", "o"):
            m[k] = x.get(k, 0)
            m[k + "2"] = y.get(k, 0)
        if x.get("pos") is not None:
            m["pos"] = x["pos"]
    return m


def main():
    if not KEY:
        sys.exit("Lipsește secretul API_FOOTBALL_KEY")
    os.makedirs("data", exist_ok=True)
    os.makedirs("docs", exist_ok=True)
    cache = json.load(open(CACHE, encoding="utf-8")) if os.path.exists(CACHE) else {}
    fixtures = []
    for lid, label in LEAGUES:
        for f in api("/fixtures", league=lid, season=SEASON):
            f["_c"] = label
            fixtures.append(f)
    fin = [f for f in fixtures if f["fixture"]["status"]["short"] in DONE
           and f["goals"]["home"] is not None and f["goals"]["away"] is not None]
    fin.sort(key=lambda f: f["fixture"]["date"])
    byteam, need = {}, set()
    for f in fin:
        for n in (f["teams"]["home"]["name"], f["teams"]["away"]["name"]):
            byteam.setdefault(n, []).append(f)
    for n, L in byteam.items():
        for f in L[-LAST:]:
            need.add(f["fixture"]["id"])
    today = dt.date.today()
    cut = (today - dt.timedelta(days=RES_DAYS)).isoformat()
    for f in fin:
        if f["fixture"]["date"][:10] >= cut:
            need.add(f["fixture"]["id"])
    todo = [fid for fid in sorted(need) if str(fid) not in cache]
    print("Meciuri necesare: %d, de adus: %d" % (len(need), len(todo)))
    for fid in todo:
        if calls >= MAX_REQ:
            print("Limita de cereri atinsă; continuă la următoarea rulare.")
            break
        cache[str(fid)] = parse(api("/fixtures/statistics", fixture=fid))
        if len(cache) % 25 == 0:
            json.dump(cache, open(CACHE, "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(cache, open(CACHE, "w", encoding="utf-8"), ensure_ascii=False)

    teams = {}
    for n, L in byteam.items():
        out = []
        for f in L[-LAST:]:
            home = f["teams"]["home"]["name"] == n
            out.append(rec(f, home, cache.get(str(f["fixture"]["id"]), {})))
        teams[n] = out
    res = []
    for f in fin:
        d = f["fixture"]["date"][:10]
        if d >= cut:
            r = rec(f, True, cache.get(str(f["fixture"]["id"]), {}))
            r.update({"h": f["teams"]["home"]["name"], "a": f["teams"]["away"]["name"], "d": d})
            res.append(r)
    end = (today + dt.timedelta(days=DAYS_AHEAD)).isoformat()
    fx = []
    for f in fixtures:
        d = f["fixture"]["date"][:10]
        if f["fixture"]["status"]["short"] in ("NS", "TBD") and today.isoformat() <= d <= end:
            h, a = f["teams"]["home"]["name"], f["teams"]["away"]["name"]
            fx.append({"h": h, "a": a, "d": d, "c": f["_c"]})
            teams.setdefault(h, [])
            teams.setdefault(a, [])
    fx.sort(key=lambda x: x["d"])
    out = {"updated": dt.datetime.now(dt.timezone.utc).strftime("%d.%m.%Y %H:%M UTC"),
           "teams": [{"name": k, "m": v} for k, v in sorted(teams.items())], "fx": fx, "res": res}
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False)
    print("Echipe: %d, meciuri viitoare: %d, rezultate recente: %d, cereri: %d" % (len(teams), len(fx), len(res), calls))


if __name__ == "__main__":
    main()
