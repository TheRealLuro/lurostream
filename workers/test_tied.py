import subprocess
import sys
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
STARTS = f"""
import subprocess, sys, time
sys.path.insert(0, {str(HERE)!r})
from tied import tied
child = tied(subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"]))
print(child.pid, flush=True)
"""


def alive(pid):
    return str(pid) in subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout


@pytest.mark.skipif(sys.platform != "win32", reason="for Windows")
@pytest.mark.parametrize("end", ["raise SystemExit(1)", "1 / 0", "time.sleep(60)"])
def test_what_it_started_ends_with_it_however_it_ends(end):
    p = subprocess.Popen([sys.executable, "-c", STARTS + end], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    pid = int(p.stdout.readline())
    if "sleep" in end:
        assert alive(pid)
        p.kill()  # the hard way, like from the task manager
    p.wait(10)
    for _ in range(30):
        if not alive(pid):
            return
        time.sleep(0.1)
    raise AssertionError("it stayed behind")
