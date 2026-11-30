import json, os, sys, time, datetime as dt, urllib.request, urllib.error

TOKEN = os.environ.get("FOOTBALL_DATA_TOKEN", "").strip()
BASE = "https://api.football-data.org/v4"
# (cod competiție, nume). Dacă una nu e în planul gratuit, e sărită automat.
COMPS = [("PL", "Premier League"), ("PD", "La Liga"), ("SA", "Serie A"), ("BL1", "Bundesliga"),
         ("FL1", "Ligue 1"), ("CL", "Champions League"), ("PPL", "Primeira Liga"),
         ("DED", "Eredivisie"), ("ELC", "Championship")]
DAYS_AHEAD = 7   # câte zile înainte arată în lista de meciuri
PAUSE = 7        # secunde între cereri (planul gratuit are limită de 10 pe minut)
OUT = "docs/data.json"


def get(path):
    req = urllib.request.Request(BASE + path, headers={"X-Auth-Token": TOKEN})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return {"_error": e.code, "message": e.read().decode("utf-8", "ignore")[:200]}


def nm(t):
    return t.get("shortName") or t.get("name") or "?"


def main():
    if not TOKEN:
        sys.exit("Lipsește secretul FOOTBALL_DATA_TOKEN")
    os.makedirs("docs", exist_ok=True)
    teams, fx, ok = {}, [], 0
    today = dt.date.today().isoformat()
    end = (dt.date.today() + dt.timedelta(days=DAYS_AHEAD)).isoformat()
    for i, (code, label) in enumerate(COMPS):
        if i:
            time.sleep(PAUSE)
        d = get("/competitions/%s/matches" % code)
        if d.get("_error") == 429:
            time.sleep(65)
            d = get("/competitions/%s/matches" % code)
        if "_error" in d:
            print("%s: sărit (eroare %s) %s" % (label, d["_error"], d.get("message", "")))
            continue
        ok += 1
        n = 0
        for m in sorted(d.get("matches", []), key=lambda x: x["utcDate"]):
            h, a = nm(m["homeTeam"]), nm(m["awayTeam"])
            day = m["utcDate"][:10]
            sc = m.get("score", {})
            ft, ht = sc.get("fullTime", {}), sc.get("halfTime", {})
            if m["status"] == "FINISHED" and ft.get("home") is not None and ft.get("away") is not None:
                for me, g, p, hg, hp, t in ((h, ft["home"], ft["away"], ht.get("home"), ht.get("away"), "A"),
                                            (a, ft["away"], ft["home"], ht.get("away"), ht.get("home"), "D")):
                    rec = {"t": t, "g": g, "p": p}
                    if hg is not None and hp is not None:
                        rec["hg"], rec["hp"] = hg, hp
                    teams.setdefault(me, []).append(rec)
                n += 1
            elif m["status"] in ("SCHEDULED", "TIMED") and today <= day <= end:
                fx.append({"h": h, "a": a, "d": day})
                teams.setdefault(h, [])
                teams.setdefault(a, [])
        print("%s: %d meciuri jucate" % (label, n))
    if not ok:
        sys.exit("Nicio competiție nu a putut fi citită. Verifică secretul FOOTBALL_DATA_TOKEN.")
    fx.sort(key=lambda x: x["d"])
    out = {"updated": dt.datetime.now(dt.timezone.utc).strftime("%d.%m.%Y %H:%M UTC"),
           "teams": [{"name": k, "m": v} for k, v in sorted(teams.items())], "fx": fx}
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False)
    print("Echipe: %d, meciuri viitoare: %d" % (len(teams), len(fx)))


if __name__ == "__main__":
    main()
