#!/usr/bin/env python3
"""
Pull rosters from ESPN Fantasy Baseball league 7179 (public — no auth needed).

Requires: pip install requests

Usage:
    python espn_rosters.py                  # print every team
    python espn_rosters.py --team 11        # just Nick's team
    python espn_rosters.py --json out.json  # dump clean structured data to a file

If the league is ever set to private, paste your SWID and ESPN_S2 cookie values
below (grab them from your browser's cookies on fantasy.espn.com) and they'll be
sent automatically.
"""

import argparse
import json
import requests

LEAGUE_ID = 7179
SEASON = 2026

# Only needed if the league becomes private. Leave blank for public.
SWID = ""        # e.g. "{XXXXXXXX-XXXX-XXXX-XXXX-XXXXXXXXXXXX}"
ESPN_S2 = ""     # long opaque string

# Team ID -> owner (from your league)
OWNERS = {
    1: "Jack",
    2: "Gram",
    3: "Gus",
    4: "Jordan",
    6: "Gabe",    # you typed "Gave" — assumed a typo; fix if not
    7: "Matt",
    8: "Johnny",
    9: "John",
    10: "Ty",
    11: "Nick",
}

# ESPN lineupSlotId -> where the player is slotted right now
SLOT = {
    0: "C", 1: "1B", 2: "2B", 3: "3B", 4: "SS", 5: "OF",
    6: "2B/SS", 7: "1B/3B", 8: "LF", 9: "CF", 10: "RF",
    11: "DH", 12: "UTIL", 13: "P", 14: "SP", 15: "RP",
    16: "BE", 17: "IL", 19: "IF",
}

# ESPN player defaultPositionId -> primary position
POS = {
    1: "SP", 2: "C", 3: "1B", 4: "2B", 5: "3B", 6: "SS",
    7: "OF", 8: "OF", 9: "OF", 10: "DH", 11: "RP",
}

# ESPN proTeamId -> MLB abbreviation
MLB = {
    0: "FA", 1: "BAL", 2: "BOS", 3: "LAA", 4: "CWS", 5: "CLE",
    6: "DET", 7: "KC", 8: "MIL", 9: "MIN", 10: "NYY", 11: "ATH",
    12: "SEA", 13: "TEX", 14: "TOR", 15: "ATL", 16: "CHC", 17: "CIN",
    18: "HOU", 19: "LAD", 20: "WSH", 21: "NYM", 22: "PHI", 23: "PIT",
    24: "STL", 25: "SD", 26: "SF", 27: "COL", 28: "MIA", 29: "ARI", 30: "TB",
}

BASE = (
    "https://lm-api-reads.fantasy.espn.com/apis/v3/games/flb"
    f"/seasons/{SEASON}/segments/0/leagues/{LEAGUE_ID}"
)


def fetch():
    # mRoster = rosters, mTeam = records/standings.
    # (Tip: to shrink the payload you can send an X-Fantasy-Filter header to limit
    #  stat splits, but locally the full response parses fine, so we keep it simple.)
    cookies = {"SWID": SWID, "espn_s2": ESPN_S2} if SWID and ESPN_S2 else {}
    r = requests.get(
        BASE,
        params={"view": ["mRoster", "mTeam"]},
        cookies=cookies,
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=30,
    )
    r.raise_for_status()
    return r.json()


def parse(data):
    teams = {}
    for t in data.get("teams", []):
        tid = t["id"]
        rec = t.get("record", {}).get("overall", {})
        record = f"{rec.get('wins', 0)}-{rec.get('losses', 0)}"
        if rec.get("ties"):
            record += f"-{rec['ties']}"

        players = []
        for e in t.get("roster", {}).get("entries", []):
            p = e["playerPoolEntry"]["player"]
            players.append({
                "name": p.get("fullName", "?"),
                "pos": POS.get(p.get("defaultPositionId"), "?"),
                "slot": SLOT.get(e.get("lineupSlotId"), "?"),
                "mlb": MLB.get(p.get("proTeamId"), "?"),
                "injury": p.get("injuryStatus", "ACTIVE"),
                "playerId": p.get("id"),
            })
        teams[tid] = {
            "owner": OWNERS.get(tid, f"Team {tid}"),
            "record": record,
            "players": players,
        }
    return teams


def show(teams, only=None):
    for tid in sorted(teams):
        if only and tid != only:
            continue
        info = teams[tid]
        print(f"\n=== {info['owner']} (team {tid}) — {info['record']} — "
              f"{len(info['players'])} players ===")
        # Active slots first, then bench, then IL.
        rank = lambda pl: {"BE": 1, "IL": 2}.get(pl["slot"], 0)
        for pl in sorted(info["players"], key=lambda x: (rank(x), x["slot"])):
            healthy = pl["injury"] in ("ACTIVE", "NORMAL")
            tag = "" if healthy else f"  [{pl['injury']}]"
            print(f"  {pl['slot']:>5}  {pl['name']:<22} {pl['pos']:<3} {pl['mlb']}{tag}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--team", type=int, help="only show this team id (e.g. 11 = Nick)")
    ap.add_argument("--json", metavar="FILE", help="write clean JSON to this file")
    args = ap.parse_args()

    data = fetch()
    teams = parse(data)

    if args.json:
        with open(args.json, "w") as f:
            json.dump(teams, f, indent=2)
        print(f"wrote {args.json}")

    show(teams, only=args.team)


if __name__ == "__main__":
    main()
