"""Trains the players for all games, over and over, until it is told to stop.

    python games/nonstop.py            start (the hub's Games tab and "Start training.cmd" do this)
    python games/nonstop.py --stop     finish what it is doing, save and stop. Takes a few seconds

Each round trains one game for some minutes. Then the new player and the best one so far play the same tries, with no viewers, with
normal ones and in the worst storm. Only a player that does better takes over, so games/players/<game>.json never gets worse.
Runs at the lowest priority, so everything else on the PC goes first, and keeps the PC from going to sleep.

Writes data/games/training.json (what the hub shows) and data/games/training.log."""
import ctypes
import json
import math
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLAYERS, HOME = HERE / "players", HERE.parent / "data/games"
STOP, STATE, LOG, LOCK = HOME / "stop", HOME / "training.json", HOME / "training.log", HOME / "training.lock"
ORDER = ["leaf-blower", "strimmer", "leaf-blower", "dropper"]  # the weakest gets the most time
MINUTES = 12
#         settings of a round, and the tries each crowd judges on
GAMES = {
    "dropper": (["--processes", "6", "--each", "64", "--steps", "128"], {"normal": 200, "busy": 200, "storm": 200}),
    "strimmer": (["--processes", "10", "--each", "8", "--steps", "192"], {"none": 14, "normal": 14, "storm": 14}),
    "leaf-blower": (["--processes", "12", "--each", "6", "--steps", "192", "--gamma", "0.99"], {"none": 14, "normal": 10, "storm": 8}),
}
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def verdict(results):
    """How much better the new player is, as a share of the old one's score, and how sure that is.
    `results` has (old scores, new scores) for each crowd, and every crowd counts the same."""
    gain = unsure = 0.0
    for old, new in results:
        usual = max(sum(old) / len(old), 1e-6)
        d = [(b - a) / usual for a, b in zip(old, new)]
        m = sum(d) / len(d)
        gain += m / len(results)
        unsure += sum((x - m) ** 2 for x in d) / max(1, len(d) - 1) / len(d) / len(results) ** 2
    return gain, math.sqrt(unsure)


def better(gain, unsure):
    return gain > 0.002 and gain > unsure


def much_worse(gain, unsure):
    return gain < -0.1 and gain < -2 * unsure


class Nonstop:
    def __init__(self):
        HOME.mkdir(parents=True, exist_ok=True)
        PLAYERS.mkdir(exist_ok=True)
        (HOME / "work").mkdir(exist_ok=True)
        try:
            self.state = json.loads(STATE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.state = {"rounds": 0, "games": {}}
        self.state.update(running=True, pid=os.getpid(), started=now(), game="", doing="Starting", problem="")

    def tell(self, doing=None, **more):
        if doing:
            more["doing"] = doing
        self.state.update(more, updated=now())
        part = STATE.with_suffix(".part")
        part.write_text(json.dumps(self.state, indent=1), encoding="utf-8")
        for _ in range(20):
            try:
                return os.replace(part, STATE)
            except PermissionError:  # the hub is reading it at this moment
                time.sleep(0.05)

    def log(self, text):
        if LOG.exists() and LOG.stat().st_size > 2_000_000:
            os.replace(LOG, LOG.with_suffix(".old.log"))
        with LOG.open("a", encoding="utf-8") as f:
            f.write(f"{now()}  {text}\n")

    def about(self, game):
        return self.state["games"].setdefault(game, {"minutes": 0.0, "decisions": 0, "rounds": 0, "better": 0, "scores": {}, "history": []})

    def round(self, game):
        settings, crowds = GAMES[game]
        best, work = PLAYERS / f"{game}.json", HOME / "work" / f"{game}.json"
        last, about = work.with_name(f"{game}-last.json"), self.about(game)
        start = next((p for p in (last, best) if p.exists() and p.with_suffix(".pt").exists()), None)
        self.tell("Practising", game=game, until=time.time() + MINUTES * 60)
        cmd = ["uv", "run", "--quiet", "--script", str(HERE / "train.py"), game, "--minutes", str(MINUTES), "--out", str(work), "--stop", str(STOP),
               "--seed", str(self.state["rounds"] * 50 + 1000), *settings]
        if start:
            cmd += ["--resume", str(start), "--rate", "2e-4"]
        began, rows, said = time.time(), 0, []
        step = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", creationflags=HIDDEN)
        for line in step.stdout:
            said = [*said[-12:], line.rstrip()]
            if "M decisions" in line:
                rows = float(line.split("M decisions")[0].split()[-1]) * 1e6
                self.tell(now=line.split("decisions", 1)[1].strip())
        if step.wait():
            raise RuntimeError("Practice stopped: " + " | ".join(s for s in said if s)[-600:])
        about["minutes"] = round(about["minutes"] + (time.time() - began) / 60, 1)
        about["decisions"] += int(rows)
        if STOP.exists():
            return
        self.tell("Comparing the new player with the best one", until=None)
        self.compare(game, best, last, crowds, about)

    def compare(self, game, best, last, crowds, about):
        seed = self.state["rounds"] + 1
        steps = {c: subprocess.Popen(["node", str(HERE / "judge.mjs"), game, str(best), str(last), "--crowd", c, "--tries", str(n), "--seed", str(seed)],
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", creationflags=HIDDEN) for c, n in crowds.items()}
        results = {}
        for c, p in steps.items():
            out, err = p.communicate(timeout=900)
            if p.returncode:
                raise RuntimeError(f"Comparing stopped: {err.strip()[-400:]}")
            d = json.loads(out)
            results[c] = (d["old"], d["new"])
        first = not next(iter(results.values()))[0]  # there was no player yet, or it was trained on other senses
        gain, unsure = (1.0, 0.0) if first else verdict(list(results.values()))
        won, mean = first or better(gain, unsure), lambda v: round(sum(v) / len(v), 4)
        about["rounds"] += 1
        if won:
            self.promote(game, last, best)
            about["better"] += 1
            about["better_at"] = now()
        elif much_worse(gain, unsure):  # it learned something bad, so the next round goes on from the best one
            for end in (".json", ".pt"):
                last.with_suffix(end).unlink(missing_ok=True)
        about["scores"] = {c: mean(new if won else old) for c, (old, new) in results.items()}
        about["history"] = [*about["history"], {"at": now(), "gain": round(gain, 4), "unsure": round(unsure, 4), "won": won, "scores": about["scores"]}][-400:]
        self.log(f"{game}: {gain:+.1%} give or take {unsure:.1%}, {'takes over' if won else 'the old one stays'}  "
                 + "  ".join(f"{c} {mean(o) if o else '-'} -> {mean(n)}" for c, (o, n) in results.items()))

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

    def wait(self, seconds):
        until = time.time() + seconds
        while time.time() < until and not STOP.exists():
            time.sleep(1)

    def run(self):
        failed = 0
        self.log("started")
        while not STOP.exists():
            game = ORDER[self.state["rounds"] % len(ORDER)]
            try:
                self.round(game)
                failed = 0
                self.tell(problem="")
            except Exception as e:  # one bad round must not end the night
                failed += 1
                self.log(f"{game}: {e}")
                self.tell("Waiting before trying again", problem=str(e)[-300:], until=None)
                self.wait(min(60 * 2 ** (failed - 1), 1800))
            if not STOP.exists():
                self.state["rounds"] += 1
        self.log("stopped")
        self.tell("Stopped", running=False, game="", until=None, now="")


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
    HOME.mkdir(parents=True, exist_ok=True)
    if "--stop" in sys.argv:
        held = lock()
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
    held = lock()
    if not held:
        print("Training is running already.")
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
