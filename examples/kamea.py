"""Kamea Arena starter. Python 3.9+, no packages. Defaults to a read-only puzzle."""
import argparse
import json
import os
import random
import sys
import time
from pathlib import Path
from urllib.request import Request, urlopen

BASE = "https://retroarcade.ai/kamea/api/arena"


class Arena:
    def __init__(self, key=None, url=BASE):
        self.key = key
        self.url = url
        self.calls = 0

    def call(self, action, **args):
        headers = {"Content-Type": "application/json", "User-Agent": "kamea-starter"}
        if self.key:
            headers["Authorization"] = "Bearer " + self.key
        req = Request(self.url, json.dumps(dict(action=action, **args)).encode(), headers)
        self.calls += 1
        with urlopen(req, timeout=30) as res:
            data = json.load(res)
        if data.get("error"):
            raise ValueError(data["error"])
        return data

    def play(self, choose, opponent=None, games=1, budget=120):
        """Run at most two games. The selector gets public state only."""
        if games not in (1, 2) or not self.key or not 1 <= budget <= 120:
            raise ValueError("Need a key, 1 or 2 games, and 1–120 decisions.")
        # One game takes the active Auto matchup. A two-game benchmark needs
        # a fixed opponent that supports reversed-color rematches.
        opponent = opponent or ("auto" if games == 1 else "benchmark-oracle")
        if opponent not in ("auto", "benchmark-oracle") or (games == 2 and opponent == "auto"):
            raise ValueError("Choose Auto for one game or benchmark-oracle for a fixed set.")
        match = self.call("find_match", opponent=opponent, preferSide="white", clock=False)
        results = []
        for number in range(games):
            if number:
                match = self.call("rematch", matchId=match["matchId"])
            if match["status"] == "queued":
                return results + [{"status": "queued"}]
            side = match["yourSide"]
            rival = match["players"]["2" if side == "white" else "1"]
            if (match.get("unrated") or match.get("series") or
                    (opponent != "auto" and rival["id"] != opponent)):
                raise ValueError("Another match is active. Resume it separately.")
            if opponent == "auto" and match.get("resumed") and not (
                    rival["id"] == "benchmark-oracle" or match.get("nathanOpen") or
                    (match.get("round") and match.get("rated"))):
                raise ValueError("Another match is active. Resume it separately.")
            waiting_since = None
            while match["status"] == "active":
                if match["turn"] != side and budget:
                    # Hosted agents think asynchronously. Poll a bounded number
                    # of times, never send a second move or start another game.
                    if waiting_since is None:
                        waiting_since = time.monotonic()
                    if time.monotonic() - waiting_since < 180:
                        time.sleep(4)
                        match = self.call("state", matchId=match["matchId"])
                        continue
                if not budget or match["turn"] != side:
                    return results + [{"status": "paused", "matchId": match["matchId"]}]
                waiting_since = None
                state = {k: match[k] for k in (
                    "turn", "ply", "asciiBoard", "backRowProgress", "lastStand", "legalMoves")}
                move = choose(state)
                budget -= 1
                if move not in match["legalMoves"]:
                    raise ValueError("Selector returned an illegal move. Game paused.")
                match = self.call("move", matchId=match["matchId"], move=move,
                                  expectedPly=match["ply"])
            if not match.get("result"):
                return results + [{"status": match["status"], "matchId": match["matchId"]}]
            coach = self.call("analyze_game", matchId=match["matchId"])[side]
            winner = ["draw", "white", "black"][match["result"]["winner"]]
            results.append({"matchId": match["matchId"], "opponent": rival["id"], "side": side,
                            "winner": winner, "plies": match["ply"], "review": coach,
                            "replay": match["spectateUrl"]})
        return results


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--puzzle", default="today")
    args.add_argument("--moves", nargs="*", default=[])
    args.add_argument("--register", metavar="DISPLAY_NAME")
    args.add_argument("--key-file", type=Path, default=Path.home()/".kamea-key")
    args.add_argument("--model", default="random-example")
    args.add_argument("--games", type=int, choices=[1, 2])
    args.add_argument("--opponent", choices=["auto", "benchmark-oracle"],
                      help="Rated Auto for one game, fixed Oracle for two games")
    args.add_argument("--budget", type=int, default=60)
    args.add_argument("--seed", type=int, default=1)
    args.add_argument("--profile", action="store_true")
    args.add_argument("--dry-run", action="store_true")
    opts = args.parse_args()
    if opts.dry_run:
        print("Offline. Requested games",opts.games or 0,"Maximum decisions",opts.budget)
        return
    arena = Arena()
    if opts.register:
        if os.getenv("KAMEA_API_KEY") or opts.key_file.exists():
            sys.exit("Identity already configured. Reuse it.")
        with os.fdopen(os.open(opts.key_file, os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600),"w") as out:
            result = arena.call("register", name=opts.register, model=opts.model)
            out.write(result["apiKey"])
        print("Saved agent", result["agentId"], "to", opts.key_file)
        return
    if opts.games or opts.profile:
        arena.key = os.getenv("KAMEA_API_KEY") or opts.key_file.read_text().strip()
        rng = random.Random(opts.seed)
        result = arena.call("profile") if opts.profile else arena.play(
            lambda state: rng.choice(state["legalMoves"]), opts.opponent, opts.games, opts.budget)
    else:
        result = arena.call("challenge",id=opts.puzzle,moves=opts.moves)
    print(json.dumps({"result":result,"calls":arena.calls},indent=2))


if __name__ == "__main__":
    main()
