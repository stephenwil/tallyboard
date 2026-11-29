#!/usr/bin/env python3
"""Tallyboard demo: a throwaway board with a simulated two-machine render job.

    ./examples/demo.sh                 # open the printed URL and watch for ~30 s
    ./examples/demo.sh --host 0.0.0.0  # view it from another machine
    ./examples/demo.sh --exit-after 45 # stop by itself (used for recording)

Nothing outside a temporary directory is touched. State, the fake repo and the
server all live under it, and it is deleted on exit (unless --keep is given).
Python 3 stdlib only.

What you will see:
  * "workstation" renders 12 turntable frames. Each tile turns done as its PNG
    lands on disk (file watching: the demo never reports these items itself),
    while a watched worker process shows as running.
  * A handoff to "gpu-node", which reports 4 close-ups over HTTP and uploads
    the images, credited to that machine on the Machines strip.
  * Two earlier runs of the same spec, so the duration bars have a comparison.
"""
import argparse
import json
import math
import os
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
import zlib

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TALLY = [sys.executable, os.path.join(REPO, "bin", "tally")]
WORKER_TAG = "tally-demo-blender"


# ---- a tiny stdlib PNG renderer: a lit sphere on a soft background -------------------
def _hsv(h, s, v):
    i = int(h * 6) % 6
    f = h * 6 - int(h * 6)
    p, q, t = v * (1 - s), v * (1 - f * s), v * (1 - (1 - f) * s)
    return [(v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q)][i]


def render_png(path, hue, size=160, angle=0.0):
    """Write a small 'render': a shaded sphere, light direction set by angle."""
    lx, ly, lz = math.cos(angle) * 0.6, -0.55, 0.6
    n = math.sqrt(lx * lx + ly * ly + lz * lz)
    lx, ly, lz = lx / n, ly / n, lz / n
    base = _hsv(hue, 0.65, 1.0)
    rows = []
    r0 = size * 0.36
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            dx, dy = (x - size / 2) / r0, (y - size * 0.47) / r0
            d2 = dx * dx + dy * dy
            if d2 <= 1.0:
                dz = math.sqrt(1 - d2)
                diff = max(0.0, dx * lx + dy * ly + dz * lz)
                spec = max(0.0, dz * 0.9 + diff * 0.1) ** 24 * 0.8 * diff
                c = [min(1.0, ch * (0.18 + 0.82 * diff) + spec) for ch in base]
            else:
                g = 0.10 + 0.10 * (1 - y / size)
                shadow = max(0.0, 1 - math.hypot(dx * 0.8, (y - size * 0.86) / (r0 * 0.25))) * 0.06
                c = [g * 0.9 - shadow, g - shadow, g * 1.15 - shadow]
            row += bytes(int(max(0.0, min(1.0, ch)) * 255) for ch in c)
        rows.append(bytes(row))

    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(b"".join(rows), 6)) + chunk(b"IEND", b""))
    tmp = path + ".part"
    with open(tmp, "wb") as fh:
        fh.write(png)
    os.replace(tmp, path)  # appear atomically, like a renderer finishing a frame
    return len(png)


# ---- helpers --------------------------------------------------------------------------
def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Remote:
    """What a script on the remote machine would do: plain JSON POSTs."""

    def __init__(self, base, run_id, host):
        self.base, self.run, self.host = base, run_id, host

    def post(self, op, payload):
        payload = dict(payload, host=self.host) if op in ("item", "worker") else payload
        req = urllib.request.Request(f"{self.base}/api/runs/{self.run}/{op}", json.dumps(payload).encode(),
                                     {"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read())

    def upload(self, item, path):
        from urllib.parse import quote
        with open(path, "rb") as fh:
            req = urllib.request.Request(
                f"{self.base}/api/runs/{self.run}/upload?item={quote(item)}&name={quote(os.path.basename(path))}",
                fh.read(), {"Content-Type": "image/png"}, method="POST")
        urllib.request.urlopen(req, timeout=10).read()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--host", default="127.0.0.1", help="bind address (0.0.0.0 to view remotely)")
    ap.add_argument("--port", type=int, default=0, help="port (default: a free one)")
    ap.add_argument("--speed", type=float, default=1.0, help=">1 runs the simulation faster")
    ap.add_argument("--exit-after", type=float, default=0, help="stop N seconds after the job ends")
    ap.add_argument("--keep", action="store_true", help="keep the temp directory")
    args = ap.parse_args()

    tmp = tempfile.mkdtemp(prefix="tallyboard-demo-")
    home, work = os.path.join(tmp, "state"), os.path.join(tmp, "studio-repo")
    port = args.port or free_port()
    shown = "localhost" if args.host in ("127.0.0.1", "localhost") else (
        socket.gethostname() if args.host == "0.0.0.0" else args.host)
    base = f"http://127.0.0.1:{port}"
    url = f"http://{shown}:{port}/"
    env = dict(os.environ, TALLYBOARD_HOME=home, TALLYBOARD_HOSTNAME="workstation",
               TALLYBOARD_NO_TAILSCALE="1", TALLYBOARD_URL=url, TALLYBOARD_THREAD="agent-thread-7f3a")
    for k in ("TALLYBOARD_SERVER", "JOBBOARD_SERVER", "TALLYBOARD_TOKEN", "JOBBOARD_TOKEN"):
        env.pop(k, None)
    procs = []

    def cleanup(*_):
        for p in procs:
            if p.poll() is None:
                p.terminate()
        for p in procs:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
        if args.keep:
            print(f"\nkept {tmp}")
        else:
            shutil.rmtree(tmp, ignore_errors=True)
        sys.exit(0)

    signal.signal(signal.SIGINT, cleanup)
    signal.signal(signal.SIGTERM, cleanup)

    def tally(*a):
        return subprocess.run(TALLY + list(a), env=env, check=True, capture_output=True,
                              text=True).stdout.strip()

    def pause(sec):
        time.sleep(sec / max(0.05, args.speed))

    # A fake repo with a committed, repeatable job spec.
    sets = {"Set A": ["orbit", "dolly", "crane", "pan", "tilt", "spin"],
            "Set B": ["hero", "macro", "wide", "rim", "silhouette", "studio"]}
    for s, shots in sets.items():
        os.makedirs(os.path.join(work, "scenes", s))
        os.makedirs(os.path.join(work, "renders", s))
        for i, shot in enumerate(shots, 1):
            open(os.path.join(work, "scenes", s, f"{i:02d}_{shot}.blend"), "w").close()
    os.makedirs(os.path.join(work, ".tallyboard"))
    spec = os.path.join(work, ".tallyboard", "turntables.json")
    with open(spec, "w") as fh:
        json.dump({
            "name": "hero-turntables",
            "title": "Hero turntables: Cycles batch",
            "item_sources": [{"glob": "scenes/*/*.blend", "id": "{parent}/{stem}", "group": "{parent}",
                              "label": "{stem}", "output": "renders/{parent}/{stem}.png"}],
            "workers": [{"name": "blender", "pgrep": WORKER_TAG, "groups": list(sets)}],
        }, fh, indent=2)

    server = subprocess.Popen(TALLY + ["serve", "--host", args.host, "--port", str(port), "--interval", "1"],
                              env=env, stdout=open(os.path.join(tmp, "server.log"), "w"),
                              stderr=subprocess.STDOUT)
    procs.append(server)
    for _ in range(50):
        try:
            urllib.request.urlopen(base + "/api/health", timeout=1).read()
            break
        except OSError:
            time.sleep(0.1)
    else:
        print("server did not start; see", os.path.join(tmp, "server.log"))
        cleanup()

    # Label the fake repo neutrally (the real path is a temp dir).
    where = ["--repo", "/home/you/studio-repo", "--cwd", work]

    # History: two earlier attempts of the same spec, so durations can be compared.
    all_ids = [f"{s}/{i:02d}_{shot}" for s, shots in sets.items() for i, shot in enumerate(shots, 1)]
    for ago in (5 * 60 + 12, 4 * 60 + 31):
        old = tally("start", "--spec", spec, *where, "--since", str(time.time() - ago))
        tally("item", old, *all_ids, "done", "-m", "rendered")

    print(f"\n  Tallyboard demo running at  {url}\n  (Ctrl-C to stop; temp dir {tmp})\n", flush=True)
    pause(2.5)

    # The live run: an agent registers the spec and a watched worker starts.
    worker = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)", WORKER_TAG])
    procs.append(worker)
    run = tally("start", "--spec", spec, *where)
    remote_ids = ["closeup-1", "closeup-2", "closeup-3", "closeup-4"]
    tally("item", run, *remote_ids, "queued", "--group", "GPU close-ups", "--host", "gpu-node")
    tally("log", run, "Agent registered spec hero-turntables (attempt #3)")
    pause(2)
    h = tally("handoff", run, "--target", "gpu-node", "--what", "4 Cycles GPU close-ups (OptiX, 512 spp)")
    gpu = Remote(base, run, "gpu-node")
    pause(1.5)
    gpu.post("handoff", {"handoff_id": h, "status": "running", "thread": "child-thread-c91e",
                         "note": "child agent started on gpu-node"})

    # Interleave: local frames land on disk (watched); gpu-node reports over HTTP.
    local = [(s, i, shot) for s, shots in sets.items() for i, shot in enumerate(shots, 1)]
    hues = [0.58, 0.62, 0.66, 0.70, 0.54, 0.50, 0.08, 0.04, 0.12, 0.95, 0.90, 0.16]
    remote_step = {1: 0, 4: 1, 7: 2, 10: 3}
    for k, (s, i, shot) in enumerate(local):
        pause(1.25)
        render_png(os.path.join(work, "renders", s, f"{i:02d}_{shot}.png"), hues[k], angle=k * 0.5)
        if k in remote_step:
            j = remote_step[k]
            rid = remote_ids[j]
            gpu.post("item", {"id": rid, "status": "running"})
            png = os.path.join(tmp, f"{rid}.png")
            size = render_png(png, 0.78 + 0.05 * j, size=192, angle=1.0 + j)
            pause(0.6)
            gpu.upload(rid, png)
            gpu.post("item", {"id": rid, "status": "done", "note": f"{38 + 7 * j} s, {size // 1024} KB"})
            if j == len(remote_ids) - 1:
                gpu.post("handoff", {"handoff_id": h, "status": "done", "note": "4/4 close-ups uploaded"})
                gpu.post("log", {"msg": "gpu-node: all close-ups rendered and uploaded"})
        if k == 6:
            tally("log", run, "Set A complete; starting Set B")
    pause(1.5)
    worker.terminate()
    worker.wait()
    print("  job finished; board stays up" + (f" for {args.exit_after:.0f} s" if args.exit_after else "")
          + ". Ctrl-C to stop.", flush=True)

    if args.exit_after:
        time.sleep(args.exit_after)
        cleanup()
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    main()
