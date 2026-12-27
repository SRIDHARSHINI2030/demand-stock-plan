"""Measures one Monday on this computer: seconds from the upload to the finished list, and the memory of the program.

python -m scripts.measure_monday data/online+retail+ii.zip demo

`demo` is the folder made by scripts.demo_files for the week of 22 August 2011.
"""
import pathlib
import sys
import tempfile
import time

import psutil
from fastapi.testclient import TestClient

from planner.reading import open_file
from web.app import create_app
from web.setup import set_up


def peak():
    """Most memory used so far, in MB."""
    memory = psutil.Process().memory_info()
    if hasattr(memory, "peak_wset"):
        return memory.peak_wset / 2**20
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def prepare(path, source):
    set_up(path, "past.xlsx", open_file(source), "2011-08-22", [("Buyer", "buyer", "only-for-measuring")])


def monday(path, folder):
    home = {"origin": "http://testserver"}
    with TestClient(create_app(path), headers=home) as client:
        client.post("/sign-in", data=dict(name="Buyer", password="only-for-measuring"))
        files = {kind: next(pathlib.Path(folder).glob(f"{kind}-*.xlsx")).read_bytes() for kind in ("sales", "stock")}
        begin = time.perf_counter()
        client.post("/week", files={kind: (f"{kind}.xlsx", raw) for kind, raw in files.items()})
        while client.get("/mondays/2011-08-29/state").json()["state"] == "working":
            time.sleep(0.05)
        ready = time.perf_counter() - begin
        begin = time.perf_counter()
        assert client.get("/mondays/2011-08-29").status_code == 200
        opened = (time.perf_counter() - begin) * 1000
        print(f"List ready after {ready:.1f} s, page opened in {opened:.0f} ms, most memory {peak():.0f} MB", flush=True)


if __name__ == "__main__":
    # The past is read in by a program of its own, so that its memory is not counted for the Monday.
    if sys.argv[1] == "--monday":
        monday(*sys.argv[2:])
    elif sys.argv[1] == "--prepare":
        prepare(*sys.argv[2:])
    else:
        import subprocess
        source, folder = sys.argv[1:]
        me = [sys.executable, "-m", "scripts.measure_monday"]
        print(f"{psutil.cpu_count()} processors, {psutil.virtual_memory().total / 2**30:.1f} GB of memory", flush=True)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
            for run in range(3):
                path = str(pathlib.Path(place) / f"{run}.db")
                subprocess.run([*me, "--prepare", path, source], check=True)
                subprocess.run([*me, "--monday", path, folder], check=True)
