"""Robot PronoHockey : récupère les données des ligues hors NHL et écrit data/<ligue>.json.

Lancé automatiquement par GitHub Actions (.github/workflows/robot.yml).
Format commun écrit pour chaque ligue :
  maj      : date de mise à jour (ISO)
  equipes  : {id: {nom, ab, mj, bp, bc, logo, rang}}
  joueurs  : [{id, nom, court, eq, eqAb, pos, D, mj, b, a, bless}]
  matchs   : [{id, date, etat (pre/in/post), detail, dom: {...}, ext: {...}}]
"""
import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

UA = {"User-Agent": "Mozilla/5.0 (PronoHockey; +https://tranainthomas25-spec.github.io/pronohockey/)"}


def get_json(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read().decode("utf-8"))


def jours(n=3):
    """Dates (Europe) d'aujourd'hui et des jours suivants, au format AAAA-MM-JJ."""
    t = datetime.now(timezone.utc) + timedelta(hours=1)
    return [(t + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(n)]


def saison_fin():
    """Année de fin de la saison en cours (2027 pour 2026-27)."""
    t = datetime.now(timezone.utc)
    return t.year + 1 if t.month >= 7 else t.year


def court(prenom, nom):
    return (prenom[:1] + ". " if prenom else "") + nom


# ---------------------------------------------------------------- Liiga (Finlande)
def liiga():
    base = "https://liiga.fi/api/v2/"
    s = saison_fin()
    stand = get_json(f"{base}standings/?season={s}")
    joueurs_brut = get_json(f"{base}players/stats/summed/{s}/{s}/runkosarja/true?dataType=basicStats")

    ab = {}
    for p in joueurs_brut:
        if p.get("teamShortName"):
            ab[str(p["teamId"])] = p["teamShortName"]

    equipes = {}
    for e in stand.get("season", []):
        i = str(e["internalId"])
        equipes[i] = {
            "nom": e["teamName"], "ab": ab.get(i, e["teamName"][:3].upper()),
            "mj": e.get("games", 0), "bp": e.get("goals", 0), "bc": e.get("goalsAgainst", 0),
            "logo": (e.get("teamLogos") or {}).get("darkBg") or "", "rang": e.get("ranking"),
        }

    joueurs = []
    for p in joueurs_brut:
        if p.get("goalkeeper") or p.get("removed") or not p.get("current", True):
            continue
        eq = str(p["teamId"])
        bless = "out" if p.get("injured") or p.get("suspended") else ""
        joueurs.append({
            "id": str(p["playerId"]), "nom": f'{p.get("firstName", "")} {p.get("lastName", "")}'.strip(),
            "court": court(p.get("firstName", ""), p.get("lastName", "")), "eq": eq,
            "eqAb": p.get("teamShortName") or equipes.get(eq, {}).get("ab", ""),
            "pos": "D" if p.get("role") == "P" else "F", "D": p.get("role") == "P",
            "mj": p.get("games", 0), "b": p.get("goals", 0), "a": p.get("assists", 0), "bless": bless,
        })

    matchs = []
    for d in jours(3):
        for g in get_json(f"{base}games?tournament=runkosarja&date={d}").get("games", []):
            def eqm(t):
                i = str(t["teamId"]).split(":")[0]
                e = equipes.get(i, {})
                return {"id": i, "ab": e.get("ab", t.get("teamName", "")[:3].upper()), "nom": t.get("teamName", ""),
                        "logo": (t.get("logos") or {}).get("darkBg") or e.get("logo", ""),
                        "score": t.get("goals", 0), "rec": f'{e["rang"]}e' if e.get("rang") else ""}
            dom, ext = eqm(g["homeTeam"]), eqm(g["awayTeam"])
            etat = "post" if g.get("ended") else "in" if g.get("started") else "pre"
            detail = "Terminé" if etat == "post" else "En cours" if etat == "in" else ""
            matchs.append({"id": str(g["id"]), "date": g["start"], "etat": etat, "detail": detail, "dom": dom, "ext": ext})
    return {"equipes": equipes, "joueurs": joueurs, "matchs": matchs}


LIGUES = {"liiga": liiga}


def main():
    os.makedirs("data", exist_ok=True)
    demandees = sys.argv[1:] or list(LIGUES)
    erreurs = 0
    for nom in demandees:
        try:
            d = LIGUES[nom]()
            d["maj"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            d["ligue"] = nom
            with open(f"data/{nom}.json", "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
            print(f"{nom}: {len(d['matchs'])} matchs, {len(d['joueurs'])} joueurs, {len(d['equipes'])} équipes")
        except Exception as e:  # une ligue en panne ne bloque pas les autres
            erreurs += 1
            print(f"{nom}: ERREUR {e!r}")
    if erreurs == len(demandees):
        sys.exit(1)


if __name__ == "__main__":
    main()
