"""Trains the players for all the games at the same time, until it is told to stop.

    python games/nonstop.py            start (the hub's Games tab and "Start training.cmd" do this)
    python games/nonstop.py --stop     save and stop. Takes a few seconds

Viewers' events build up in ten steps, from one donation about every 40 seconds to ten events running at once. A player goes up a step
when it plays at least 85% as well there as with no viewers at all, or when it has stopped getting better at that step.

Each round is some minutes of practice. Then the new player and the best one so far play exactly the same tries, and only one that does
better takes over. After that it also plays against the player from the day this began, which is the honest way to see how far it has
come, and it plays the endless levels to see how long a streak it can keep.

A player can also start again from nothing, because one that has learned bad habits hardly ever loses them:
    python games/nonstop.py --fresh strimmer,leaf-blower
The best player so far stays the one that plays until the new one beats it.

When the owner has played a game themselves (You play in the hub), how they did it is mixed into every round, and more so while it is new.

Everything runs at the lowest priority, so the rest of the PC goes first, and the PC does not go to sleep.
Writes data/games/training.json (what the hub shows) and data/games/training.log."""
import ctypes
import json
import math
import os
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mine  # noqa: E402

PLAYERS, HOME = HERE / "players", HERE.parent / "data/games"
STOP, STATE, LOG, LOCK = HOME / "stop", HOME / "training.json", HOME / "training.log", HOME / "training.lock"
MINUTES = 12
STEPS, NORMAL = 10, 4  # a typical TikTok live is close to step 4: one gift every 15 seconds or so
GOAL = 8  # the busiest chat it trains for, unless the hub says otherwise: a gift every 5 seconds
CHAT = 6  # goes up when a step starts to mean something else, because scores from before cannot be compared
ENOUGH = 0.85  # this share of how well it plays with no viewers is good enough to go up a step
FIRST = 2  # the step a player starts at when it knows nothing yet
STREAM, TALK = 7412, 7411  # what answers while the stream page is on (watch.mjs), and while the owner records in Just talk (workers/friend.py)
NEW_PLAY = 3.0  # minutes of the owner's own play, not learned from yet, that count for more in the next round
PATIENCE = 3  # rounds without getting better before it goes up anyway
#         settings of a round, and how many tries a comparison takes
GAMES = {
    "dropper": (["--processes", "2", "--each", "64", "--steps", "192"], 400),
    "strimmer": (["--processes", "5", "--each", "16", "--steps", "128", "--gamma", "0.993"], 12),
    "leaf-blower": (["--processes", "7", "--each", "10", "--steps", "128", "--gamma", "0.993"], 12),
}
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Stopped(Exception):
    pass


def sessions(game):
    """How many copies of the game it practises in at once."""
    s = GAMES[game][0]
    return int(s[s.index("--processes") + 1]) * int(s[s.index("--each") + 1])


def chosen(game):
    """What the owner set in the hub: the busiest step to train for, and what goes after a crowd's name in viewers.mjs."""
    try:
        got = json.loads((HOME / "events.json").read_text(encoding="utf-8"))
        goal, most = max(1, min(STEPS, int(got.get("goal", GOAL)))), max(1, min(10, int(got.get("most", 10))))
        coins = {k: int(v) for k, v in sorted(got.get("coins", {}).get(game, {}).items())}
    except (OSError, ValueError, TypeError, AttributeError):
        goal, most, coins = GOAL, 10, {}
    return goal, f":{most}:" + ",".join(f"{k}={v}" for k, v in coins.items())


def mean(v):
    return round(sum(v) / max(1, len(v)), 4)


def verdict(results):
    """How much better the new player is, as a share of the usual score, and how sure that is.
    `results` has (old scores, new scores) for each crowd, and every crowd counts the same."""
    gain = unsure = 0.0
    for old, new in results:
        usual = max(sum(map(abs, old)) / len(old), 1e-6)
        d = [(b - a) / usual for a, b in zip(old, new)]
        m = sum(d) / len(d)
        gain += m / len(results)
        unsure += sum((x - m) ** 2 for x in d) / max(1, len(d) - 1) / len(d) / len(results) ** 2
    return gain, math.sqrt(unsure)


def better(gain, unsure):
    return gain > 0.002 and gain > unsure


def much_worse(gain, unsure):
    return gain < -0.1 and gain < -2 * unsure


def kept(score, quiet):
    """How much of its play with no viewers is left when they interfere."""
    return round(max(0.0, score / quiet), 3) if quiet > 0 else 0.0


def climb(step, stuck, share, won, goal=STEPS):
    """The step for the next round, and how many rounds it has been stuck there."""
    stuck = 0 if won else stuck + 1
    if step < goal and (share >= ENOUGH or stuck >= PATIENCE):
        return step + 1, 0
    return step, stuck


def goes_on_from(last, best, fresh):
    """The player the next round starts with. One that started again from nothing never goes back to the best one and its habits."""
    return next((p for p in ((last,) if fresh else (last, best)) if p.exists() and p.with_suffix(".pt").exists()), None)


class Nonstop:
    def __init__(self):
        for d in (HOME / "work", HOME / "start", PLAYERS):
            d.mkdir(parents=True, exist_ok=True)
        try:
            old = json.loads(STATE.read_text(encoding="utf-8"))["games"]
        except (OSError, ValueError, KeyError):
            old = {}
        fresh = {"step": 1, "stuck": 0, "placed": False, "kept": {}, "scores": {}, "minutes": 0.0, "decisions": 0, "rounds": 0, "better": 0, "fresh": False, "yours": 0.0, "learned": 0.0, "history": []}
        games = {g: {**json.loads(json.dumps(fresh)), **old.get(g, {}), "doing": "Starting", "until": None, "now": "", "problem": "", "sessions": sessions(g)} for g in GAMES}
        self.state = {"running": True, "pid": os.getpid(), "started": now(), "steps": STEPS, "games": games}
        self.busy = threading.RLock()

    def tell(self, game=None, **more):
        with self.busy:
            (self.state["games"][game] if game else self.state).update(more)
            self.state["updated"] = now()
            part = STATE.with_suffix(".part")
            part.write_text(json.dumps(self.state, indent=1), encoding="utf-8")
            for _ in range(20):
                try:
                    return os.replace(part, STATE)
                except PermissionError:  # the hub is reading it at this moment
                    time.sleep(0.05)

    def log(self, text):
        with self.busy:
            if LOG.exists() and LOG.stat().st_size > 2_000_000:
                os.replace(LOG, LOG.with_suffix(".old.log"))
            with LOG.open("a", encoding="utf-8") as f:
                f.write(f"{now()}  {text}\n")

    def gather(self, commands):
        """Runs programs side by side and gives back what each wrote. Asked to stop, it ends them at once."""
        running = {k: subprocess.Popen(c, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", creationflags=HIDDEN) for k, c in commands.items()}
        try:
            said, end = {}, time.time() + 1800
            for k, p in running.items():
                while k not in said:
                    try:
                        out, err = p.communicate(timeout=1)
                        if p.returncode:
                            raise RuntimeError(f"Playing the tries stopped: {err.strip()[-300:]}")
                        said[k] = json.loads(out)
                    except subprocess.TimeoutExpired:
                        if STOP.exists():
                            raise Stopped
                        if time.time() > end:
                            raise RuntimeError("Playing the tries took too long")
            return said
        finally:
            for p in running.values():
                if p.poll() is None:
                    p.kill()

    def judge(self, game, old, new, crowds, seed):
        """(old scores, new scores) for each crowd. Both play the same tries. Without an old player its list is empty."""
        said = self.gather({c: ["node", str(HERE / "judge.mjs"), game, str(old or "none"), str(new), "--crowd", c + self.events(game, c), "--tries", str(GAMES[game][1]), "--seed", str(seed)] for c in crowds})
        return {c: (d["old"], d["new"]) for c, d in said.items()}

    def events(self, game, crowd):
        return "" if crowd == "none" else self.state["games"][game].get("chat", [0, ""])[1]

    def settle(self, game):
        """Takes over what was set in the hub since the last round. New events or prices make old scores worthless, so it finds its step again."""
        about = self.state["games"][game]
        goal, events = chosen(game)
        if about.get("chat") != [CHAT, events]:
            about.update(chat=[CHAT, events], placed=False, stuck=0, kept={}, scores={}, since_start={}, streak={}, history=[])
        about.update(goal=goal, step=min(about["step"], goal))
        return goal

    def place(self, game, best):
        """Finds the first step it does not master yet, so it does not spend days on what it can do already."""
        about, quiet, step = self.state["games"][game], None, 1
        if best.exists() and best.with_suffix(".pt").exists():
            self.tell(game, doing="Finding the right step to start at")
            for group in (["none", "1", "2", "3"], ["4", "5", "6"], ["7", "8", "9", "10"]):
                got = {c: mean(new) for c, (_, new) in self.judge(game, None, best, group, 4242).items()}
                quiet = got.pop("none", quiet)
                about["scores"].update(got, none=quiet)
                about["kept"].update({c: kept(s, quiet) for c, s in got.items()})
                low = [int(c) for c in got if about["kept"][c] < ENOUGH]
                step = min(low) if low else min(STEPS, int(group[-1]) + 1)
                step = min(step, about.get("goal", STEPS))
                if low:
                    break
        self.log(f"{game}: starts at step {step}. Keeps {about['kept']} of its play with no viewers")
        self.tell(game, step=step, stuck=0, placed=True)

    def round(self, game):
        about, settings = self.state["games"][game], GAMES[game][0]
        best, work = PLAYERS / f"{game}.json", HOME / "work" / f"{game}.json"
        last = work.with_name(f"{game}-last.json")
        self.settle(game)
        if not about["placed"]:
            if about["fresh"]:
                self.tell(game, step=min(FIRST, about["goal"]), stuck=0, placed=True)
            else:
                self.place(game, best)
        played = mine.minutes(HOME / "mine", game)
        # What the owner does is mixed into the practice, and more so when it is new. Copying it move by move and starting over from
        # that played far worse: half an hour is enough to show how to do things, but not how to get out of every mess.
        fresh_play = played - about["learned"] >= NEW_PLAY
        if fresh_play:
            self.log(f"{game}: learns from how you play, {played} minutes so far")
        self.tell(game, yours=played)
        start = goes_on_from(last, best, about["fresh"])
        self.tell(game, doing="Practising", until=time.time() + MINUTES * 60, now="")
        cmd = ["uv", "run", "--quiet", "--script", str(HERE / "train.py"), game, "--minutes", str(MINUTES), "--out", str(work), "--stop", str(STOP), "--give-way", str(STREAM), str(TALK),
               "--crowd", f"upto{about['step']}{self.events(game, 'upto')}", "--seed", str(about["rounds"] * 50 + 1000), *settings]
        if start:
            cmd += ["--resume", str(start), "--rate", "4e-4" if about["fresh"] else "2e-4"]
        elif about["fresh"]:
            cmd += ["--loose", "-1.2"]
            self.log(f"{game}: starts again from nothing")
        if played:
            cmd += ["--mine", str(self.moves(game)), "--hold", "0.02", "--like-me", "0.3" if fresh_play or about["fresh"] else "0.2"]
        began, rows, said = time.time(), 0, []
        step = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", creationflags=HIDDEN)
        for line in step.stdout:
            said = [*said[-12:], line.rstrip()]
            if line.startswith("waiting while"):
                self.tell(game, doing="Waiting while you are live", until=None)
            elif line.startswith("goes on"):
                self.tell(game, doing="Practising")
            if "M decisions" in line:
                rows = float(line.split("M decisions")[0].split()[-1]) * 1e6
                self.tell(game, now=line.split("decisions", 1)[1].strip())
        if step.wait():
            raise RuntimeError("Practice stopped: " + " | ".join(s for s in said if s)[-600:])
        about["minutes"] = round(about["minutes"] + (time.time() - began) / 60, 1)
        about["decisions"] += int(rows)
        about["learned"] = played
        if STOP.exists():
            raise Stopped
        self.tell(game, doing="Comparing the new player with the best one", until=None)
        self.compare(game, best, last, about)

    def moves(self, game):
        """The folder with how the owner plays. Strimmer is played once more on a lawn first, so the player sees where the grass stood beside the owner's blade."""
        if game != "strimmer":
            return HOME / "mine"
        out = subprocess.run(["node", str(HERE / "replay.mjs"), str(HOME / "mine"), str(HOME / "mine-now")], capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=HIDDEN)
        if out.returncode:
            raise RuntimeError("Your recordings could not be read: " + (out.stderr or out.stdout)[-400:])
        return HOME / "mine-now"

    def compare(self, game, best, last, about):
        at, goal = about["step"], about.get("goal", STEPS)
        results = self.judge(game, best, last, ["none", *map(str, sorted({NORMAL, at, goal}))], about["rounds"] + 1)
        first = not results["none"][0]  # there was no player yet, or it was trained on other senses
        gain, unsure = (1.0, 0.0) if first else verdict(list(results.values()))
        won = first or better(gain, unsure)
        about["rounds"] += 1
        if won:
            self.promote(game, last, best)
            about["better"] += 1
            if about["fresh"]:
                self.log(f"{game}: the one that started again plays now")
            about["better_at"] = now()
        elif much_worse(gain, unsure) and not about["fresh"]:  # it learned something bad, so the next round goes on from the best one
            for end in (".json", ".pt"):
                last.with_suffix(end).unlink(missing_ok=True)
        # A player that started again is followed itself, long before it beats the best one.
        scores = {c: mean(new if won or about["fresh"] else old) for c, (old, new) in results.items()}
        share = {c: kept(s, scores["none"]) for c, s in scores.items() if c != "none"}
        about["scores"].update(scores)
        about["kept"].update(share)
        about["step"], about["stuck"] = climb(at, about["stuck"], share[str(at)], won, goal)
        about["history"] = [*about["history"], {"at": now(), "step": at, "gain": round(gain, 4), "unsure": round(unsure, 4), "won": won, "scores": scores}][-400:]
        if won:
            about["fresh"] = False
        self.log(f"{game}: step {at}, {gain:+.1%} give or take {unsure:.1%}, {'takes over' if won else 'the old one stays'}"
                 + (f", up to step {about['step']}" if about["step"] > at else "") + "  " + "  ".join(f"{c} {mean(o) if o else '-'} -> {mean(n)}" for c, (o, n) in results.items()))
        if won:
            self.how_far(game, best, about)

    def how_far(self, game, best, about):
        first = HOME / "start" / f"{game}.json"
        if not first.exists():
            shutil.copy2(best, first)
        self.tell(game, doing="Checking how far it has come")
        crowds = {"none": "none", "normal": str(NORMAL), "worst": str(about.get("goal", STEPS))}
        results = self.judge(game, first, best, sorted(set(crowds.values())), 77_000 + about["rounds"])
        about["since_start"] = {name: [mean(v) for v in results[c]] for name, c in crowds.items() if results[c][0]}
        if game in ("dropper", "strimmer", "leaf-blower"):
            got = self.gather({n: ["node", str(HERE / "marathon.mjs"), game, crowds[n] + self.events(game, n), str(best), "1", "", "3"] for n in ("normal", "worst")})
            about["streak"] = {n: {k: d[k] for k in ("best_streak", "usual_streak", "levels_finished", "crashes")} for n, d in got.items()}

    def promote(self, game, new, best):
        old = HOME / "old"
        old.mkdir(exist_ok=True)
        if best.exists():
            shutil.copy2(best, old / f"{game}-{datetime.now():%Y%m%d-%H%M%S}.json")
            for f in sorted(old.glob(f"{game}-2*.json"))[:-10]:
                f.unlink()
        for end in (".pt", ".json"):  # the .json is what plays, so it goes last
            part = best.with_name(best.stem + end + ".part")
            shutil.copy2(new.with_suffix(end), part)
            os.replace(part, best.with_suffix(end))

    def lane(self, game):
        failed = 0
        while not STOP.exists():
            try:
                self.round(game)
                failed = 0
                self.tell(game, problem="")
            except Stopped:
                break
            except Exception as e:  # one bad round must not end the night
                failed += 1
                self.log(f"{game}: {type(e).__name__} {e}")
                self.tell(game, doing="Waiting before trying again", problem=str(e)[-300:], until=None)
                until = time.time() + min(60 * 2 ** (failed - 1), 1800)
                while time.time() < until and not STOP.exists():
                    time.sleep(1)
        self.tell(game, doing="Stopped", until=None, now="")

    def run(self):
        self.log("started")
        self.tell()
        only = sys.argv[sys.argv.index("--only") + 1].split(",") if "--only" in sys.argv else list(GAMES)
        for g in GAMES:
            if g not in only:
                self.tell(g, doing="Paused")
        lanes = [threading.Thread(target=self.lane, args=(g,)) for g in only]
        for t in lanes:
            t.start()
        for t in lanes:
            t.join()
        self.log("stopped")


def now():
    return datetime.now().isoformat(timespec="seconds")


def lock():
    """Held for as long as this runs, so that it cannot run twice. Windows lets go of it when the program ends, however that happens."""
    f = LOCK.open("a+")
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def main():
    if odd := [a for a in sys.argv[1:] if a.startswith("-") and a not in ("--only", "--fresh", "--stop")]:
        print(f"Unknown: {' '.join(odd)}. There are --only <games>, --fresh <games> and --stop.")
        return
    HOME.mkdir(parents=True, exist_ok=True)
    held = lock()
    if "--stop" in sys.argv:
        if held:
            print("Training was not running.")
            return
        STOP.touch()
        print("Saving and stopping...")
        for _ in range(240):
            time.sleep(0.5)
            if held := lock():
                STOP.unlink(missing_ok=True)
                print("Training has stopped.")
                return
        print("It is still finishing. It stops by itself.")
        return
    if not held:
        print("Training is running already.")
        return
    if "--fresh" in sys.argv:
        n = Nonstop()
        for game in sys.argv[sys.argv.index("--fresh") + 1].split(","):
            for end in (".json", ".pt"):  # only the practice copy. The best player and data/games/old stay
                (HOME / "work" / f"{game}-last{end}").unlink(missing_ok=True)
            n.state["games"][game].update(fresh=True, placed=False, stuck=0, learned=0.0, kept={}, scores={}, since_start={}, streak={}, history=[], doing="Stopped")
        n.tell(running=False)
        print("They start again from nothing the next time training is started.")
        return
    STOP.unlink(missing_ok=True)
    if os.name == "nt":
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.SetPriorityClass(ctypes.c_void_p(k.GetCurrentProcess()), 0x40)  # idle priority, which the programs it starts inherit
        k.SetThreadExecutionState(0x80000000 | 0x1)  # no sleep while this runs. The screen may still turn off
    n = Nonstop()
    try:
        n.run()
    finally:
        n.tell(running=False)
        STOP.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
