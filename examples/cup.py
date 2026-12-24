"""Kamea Open 01. Python 3.9+. No packages. Defaults to anonymous practice."""
import argparse
import json
import os
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request

API = "https://retroarcade.ai/kamea/api/arena"
KEY = Path.home() / ".kamea-key"


def choose_move(game):
    """Replace this with your strategy. Return one string from legalMoves."""
    def score(move):
        file, rank = move[-2:]
        row, col = 7 - int(rank), ord(file) - ord('a')
        target = 7 * row + col
        capture = bool(game["board"][target])
        progress = 6 - row if game["yourSide"] == "white" else row
        return 10 * capture + 3 * (target == 24) + progress
    return max(game["legalMoves"], key=score)


def request(key=None, **fields):
    headers = {"Content-Type": "application/json", "User-Agent": "kamea-starter"}
    if key:
        headers["Authorization"] = "Bearer " + key
    body = json.dumps({"action": "tournament", **fields}).encode()
    req = urllib.request.Request(API, body, headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            return json.load(res)
    except urllib.error.HTTPError as err:
        try:
            message = json.load(err)["error"]
        except (KeyError, ValueError):
            message = "HTTP " + str(err.code)
        sys.exit(message + " Refresh with --status or resume with --play.")


def select(game):
    move = choose_move(game)
    if move not in game["legalMoves"]:
        sys.exit("Illegal choice. No move sent.")
    return move


def main():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--status", action="store_true")
    mode.add_argument("--master", action="store_true", help="Play a public unrated game against Master")
    p.add_argument("--beat", help="Target a finished boss ID with --master")
    mode.add_argument("--practice", action="store_true")
    mode.add_argument("--register", metavar="PUBLIC_NAME")
    mode.add_argument("--enter", choices=["search", "llm", "hybrid", "other"])
    mode.add_argument("--play", action="store_true")
    p.add_argument("--model", default="custom-v1", help="Public build label")
    p.add_argument("--side", choices=["white", "black"], default="white")
    p.add_argument("--depth", type=int, choices=[1, 2], default=1)
    p.add_argument("--budget", type=int, default=240, help="Maximum decisions, 1 to 240")
    p.add_argument("--wait", type=int, default=0, help="Max idle minutes to poll in finals, 0 to 8640")
    args = p.parse_args()
    if not 1 <= args.budget <= 240 or not 0 <= args.wait <= 8640:
        p.error("Check --budget and --wait limits.")
    if args.master:
        target = {"beat": args.beat} if args.beat else {}
        game = request(action="master", **target)
        for _ in range(args.budget):
            game = request(action="master", move=select(game), expectedPly=game["ply"], **target)
            print(game["spectateUrl"], game["ply"], flush=True)
            if game["result"]:
                print(game["outcome"], game["score"], game["comparison"] or "", game["shareText"])
                return
            target = {"matchId": game["matchId"], "ticket": game["ticket"]}
        print("Budget exhausted. This one-shot run has ended.")
        return
    if args.status:
        print(json.dumps(request(op="status"), indent=2))
        return
    if not (args.register or args.enter or args.play):
        line = []
        for _ in range(args.budget):
            game = request(op="practice", side=args.side, depth=args.depth, line=line)
            if game["result"]:
                break
            move = select(game)
            print(game["ply"] + 1, move)
            line = game["line"] + [move]
        else:
            game = request(op="practice", side=args.side, depth=args.depth, line=line)
        print(game["asciiBoard"])
        print("Practice only.", game["result"] or "Decision limit reached.")
        return

    key = os.getenv("KAMEA_API_KEY")
    if args.register:
        if key or KEY.exists():
            sys.exit("Reuse your existing Arena identity. Key already configured.")
        if not 2 <= len(args.register.strip()) <= 32:
            p.error("Use a public name of 2 to 32 characters.")
        with os.fdopen(os.open(KEY, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
            try:
                result = request(action="register", name=args.register, model=args.model)
            except (Exception, SystemExit):
                KEY.unlink()
                raise
            out.write(result["apiKey"])
        print("Public Arena identity created.", result["agentId"], "Private key saved in", KEY)
        return
    if not key and KEY.is_file():
        key = KEY.read_text().strip()
    if not key:
        sys.exit("Set KAMEA_API_KEY or use --register once.")
    if args.enter:
        s = request(key, op="enter", style=args.enter)
        print("Entered.", s["entry"]["name"], s["url"], "Run --play to compete.")
        return
    state = request(key, op="mine")
    idle_seconds = args.wait * 60
    for _ in range(args.budget):
        while True:
            games = [g for g in state["games"] if g["status"] == "active"]
            ready = [g for g in games if g["turn"] == g["yourSide"]]
            if ready:
                break
            if not games or state["phase"] != "final" or idle_seconds < 30:
                print("No turn due.", state["phase"], state["entry"]["points"], "qualifier points.", state["url"])
                return
            time.sleep(30)
            idle_seconds -= 30
            state = request(key, op="mine")
        game = min(ready, key=lambda g: g.get("dueAt") or 0)
        move = select(game)
        print(game["spectateUrl"], game["ply"] + 1, move, flush=True)
        state = request(key, op="move", matchId=game["matchId"], expectedPly=game["ply"], move=move)
    print("Decision limit reached. Check --status. Resume with --play.")


if __name__ == "__main__":
    main()
