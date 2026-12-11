"""
Drive one rented RunPod GPU pod from this machine, over HTTPS only.

    python runpod_job.py STATE.json create [--gpu "NVIDIA GeForce RTX 4090"] [--cloud SECURE|COMMUNITY] [--max-min 90]
    python runpod_job.py STATE.json wait                 # until the pod's proxy answers
    python runpod_job.py STATE.json put LOCAL REMOTE     # chunked upload into /w/REMOTE
    python runpod_job.py STATE.json run "CMD" [--wait]   # background job on the pod; --wait polls and prints the log
    python runpod_job.py STATE.json get REMOTE LOCAL     # chunked download
    python runpod_job.py STATE.json terminate            # delete the pod (always run this) and log the cost
    python runpod_job.py STATE.json status

The RunPod API key is never read here: requests to rest.runpod.io go through this environment's network proxy,
which adds the saved key. STATE.json (pod id, per-pod access token, timestamps, cost per hour) belongs in scratch, not
in the repository. Every pod also removes itself after --max-min minutes (srv.py), whatever happens here.
"""
from __future__ import annotations

import base64
import json
import os
import secrets
import sys
import time
import urllib.error
import urllib.request

API = "https://api.runpod.io/v2"      # REST v2 (v1 at rest.runpod.io was retired on 15 Nov 2026)
HERE = os.path.dirname(os.path.abspath(__file__))
IMAGE = "python:3.13-slim-bookworm"      # small; Python 3.13 matches the bpy 5.3.0 wheel used on the CPU here
CHUNK = 24 << 20          # below the proxy's request-size limit


def http(method, url, body=None, headers=None, timeout=120, raw=False):
    h = {"User-Agent": "launch-gpu/1.0", **(headers or {})}
    data = None
    if body is not None and not isinstance(body, (bytes, bytearray)):
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    elif body is not None:
        data = bytes(body)
        h["Content-Type"] = "application/octet-stream"
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                out = r.read()
                return out if raw else (json.loads(out) if out else {})
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")[:400]
            if e.code in (502, 503, 504, 524) and attempt < 4:
                time.sleep(3 * (attempt + 1))
                continue
            raise SystemExit(f"{method} {url} -> {e.code}: {msg}")
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if attempt < 4:
                time.sleep(3 * (attempt + 1))
                continue
            raise SystemExit(f"{method} {url} -> {e}")


def api(method, path, body=None):
    # the proxy replaces this placeholder with the saved key
    return http(method, API + path, body, {"Authorization": "Bearer placeholder"})


def load(p):
    return json.load(open(p)) if os.path.exists(p) else {}


def save(p, s):
    json.dump(s, open(p, "w"), indent=1)
    os.chmod(p, 0o600)


def pod(s, method, path, body=None, raw=False, timeout=120):
    url = f"https://{s['pod_id']}-8888.proxy.runpod.net{path}"
    return http(method, url, body, {"X-Token": s["token"]}, timeout=timeout, raw=raw)


def main():
    st_path, cmd, *rest = sys.argv[1:]
    s = load(st_path)
    if cmd == "create":
        opts = dict(zip(rest[::2], rest[1::2]))
        if s.get("pod_id") and not s.get("terminated"):
            raise SystemExit("a pod is already recorded in this state file; terminate it first")
        token = secrets.token_urlsafe(24)
        srv = base64.b64encode(open(os.path.join(HERE, "srv.py"), "rb").read()).decode()
        body = {
            "name": "launch-render",
            "image": IMAGE,
            "gpu": {"id": opts.get("--gpu", "NVIDIA GeForce RTX 4090"), "count": 1},
            "cloud": opts.get("--cloud", "COMMUNITY"),
            "disk": int(opts.get("--disk", "20")),
            "ports": ["8888/http"],
            "env": {"TOKEN": token, "SRV_B64": srv, "MAX_MIN": opts.get("--max-min", "90"),
                    "NVIDIA_DRIVER_CAPABILITIES": "compute,utility"},
            "entrypoint": ["bash", "-c"],
            "cmd": ["echo $SRV_B64 | base64 -d > /srv.py && exec python3 /srv.py"],
        }
        r = api("POST", "/pods", body)
        s = {"pod_id": r["id"], "token": token, "created": time.time(), "cost_per_hr": r.get("cost"),
             "gpu": body["gpu"]["id"], "cloud": body["cloud"],
             "create_response": {k: r.get(k) for k in ("id", "cost", "status", "dataCenterId", "gpu", "image", "cudaVersion")}}
        save(st_path, s)
        print(json.dumps(s["create_response"]))
    elif cmd == "wait":
        t0 = time.time()
        while True:
            try:
                req = urllib.request.Request(f"https://{s['pod_id']}-8888.proxy.runpod.net/ping", headers={"User-Agent": "launch-gpu/1.0"})
                if urllib.request.urlopen(req, timeout=20).read() == b"ok":
                    break
            except Exception:  # noqa: BLE001
                pass
            if time.time() - t0 > 900:
                raise SystemExit("pod did not answer within 15 min; terminate it")
            time.sleep(10)
        s["ready"] = time.time()
        save(st_path, s)
        print(f"ready after {s['ready'] - s['created']:.0f} s")
    elif cmd == "put":
        local, remote = rest
        size = os.path.getsize(local)
        t0 = time.time()
        with open(local, "rb") as f:
            off = 0
            while off < size:
                chunk = f.read(CHUNK)
                pod(s, "PUT", f"/f/{remote}?offset={off}", chunk, timeout=300)
                off += len(chunk)
                print(f"\r{remote}: {off / 1e6:.0f}/{size / 1e6:.0f} MB", end="", flush=True)
        got = pod(s, "GET", f"/size/{remote}")["size"]
        print(f"\n{remote}: {size} bytes in {time.time() - t0:.0f} s; pod has {got}")
        if got != size:
            raise SystemExit("size mismatch")
    elif cmd == "run":
        r = pod(s, "POST", "/run", {"cmd": rest[0]})
        print("job", r["id"])
        if "--wait" in rest:
            seen = 0
            while True:
                time.sleep(15)
                j = pod(s, "GET", f"/job/{r['id']}?tail=400")
                for line in j["log"][seen:] if len(j["log"]) > seen else j["log"][-3:]:
                    print(line)
                seen = len(j["log"])
                if j["done"]:
                    print("exit", j["code"])
                    if j["code"]:
                        sys.exit(j["code"])
                    break
    elif cmd == "job":
        print("\n".join(pod(s, "GET", f"/job/{rest[0]}?tail={rest[1] if len(rest) > 1 else 40}")["log"]))
    elif cmd == "get":
        remote, local = rest
        size = pod(s, "GET", f"/size/{remote}")["size"]
        os.makedirs(os.path.dirname(os.path.abspath(local)), exist_ok=True)
        with open(local, "wb") as f:
            off = 0
            while off < size:
                b = pod(s, "GET", f"/f/{remote}?offset={off}&n={CHUNK}", raw=True, timeout=300)
                f.write(b)
                off += len(b)
        print(f"{remote} -> {local} ({size / 1e6:.1f} MB)")
    elif cmd == "terminate":
        if not s.get("pod_id"):
            raise SystemExit("no pod recorded")
        api("DELETE", f"/pods/{s['pod_id']}")
        s["terminated"] = time.time()
        hrs = (s["terminated"] - s["created"]) / 3600
        s["billed_hours_upper_bound"] = round(hrs, 4)
        if s.get("cost_per_hr"):
            s["cost_upper_bound_usd"] = round(hrs * float(s["cost_per_hr"]), 3)
        save(st_path, s)
        print(json.dumps({k: s.get(k) for k in ("pod_id", "gpu", "cloud", "cost_per_hr", "billed_hours_upper_bound",
                                                "cost_upper_bound_usd")}))
    elif cmd == "status":
        print(json.dumps(api("GET", f"/pods/{s['pod_id']}"), indent=1)[:3000])
    elif cmd == "list":
        print(json.dumps(api("GET", "/pods"), indent=1)[:3000])
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
