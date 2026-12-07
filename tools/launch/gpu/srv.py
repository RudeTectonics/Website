"""
A small file-and-job server that runs ON the rented GPU pod, reached through the provider's HTTPS proxy.

Every request needs the header X-Token equal to the TOKEN environment variable (a random value made per pod by
runpod_job.py and never stored). Endpoints:
  PUT  /f/NAME?offset=N     write the body into /w/NAME at byte offset N (chunked uploads; the proxy caps bodies)
  GET  /f/NAME?offset=N&n=M  read up to M bytes of /w/NAME from offset N (chunked downloads)
  GET  /size/NAME            file size, or 404
  POST /run                  body {"cmd": "..."}: run with bash in /w in the background; returns {"id": n}
  GET  /job/ID?tail=N        {"done": bool, "code": int|null, "log": last N lines}
  GET  /ping                 "ok"
Standard library only.
"""
import json
import os
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

W = "/w"
TOKEN = os.environ["TOKEN"]
JOBS = {}
os.makedirs(W, exist_ok=True)


def safe(name):
    p = os.path.realpath(os.path.join(W, name))
    if not p.startswith(W + "/"):
        raise ValueError("bad path")
    return p


class H(BaseHTTPRequestHandler):
    def send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def auth(self):
        if self.headers.get("X-Token") != TOKEN:
            self.send(403, {"error": "token"})
            return False
        return True

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/ping":
            return self.send(200, "ok", "text/plain")
        if not self.auth():
            return
        try:
            if u.path.startswith("/f/"):
                p = safe(u.path[3:])
                with open(p, "rb") as f:
                    f.seek(int(q.get("offset", 0)))
                    return self.send(200, f.read(int(q.get("n", 32 << 20))), "application/octet-stream")
            if u.path.startswith("/size/"):
                p = safe(u.path[6:])
                return self.send(200, {"size": os.path.getsize(p)}) if os.path.exists(p) else self.send(404, {})
            if u.path.startswith("/job/"):
                j = JOBS[int(u.path[5:])]
                with open(j["log"], "rb") as f:
                    lines = f.read().decode(errors="replace").splitlines()[-int(q.get("tail", 40)):]
                code = j["proc"].poll()
                return self.send(200, {"done": code is not None, "code": code, "log": lines})
        except Exception as e:  # noqa: BLE001
            return self.send(500, {"error": str(e)})
        self.send(404, {})

    def do_PUT(self):
        if not self.auth():
            return
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        p = safe(u.path[3:])
        os.makedirs(os.path.dirname(p), exist_ok=True)
        n = int(self.headers["Content-Length"])
        data = self.rfile.read(n)
        mode = "r+b" if os.path.exists(p) else "wb"
        with open(p, mode) as f:
            f.seek(int(q.get("offset", 0)))
            f.write(data)
        self.send(200, {"written": len(data)})

    def do_POST(self):
        if not self.auth():
            return
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        jid = len(JOBS) + 1
        log = os.path.join(W, f"job{jid}.log")
        proc = subprocess.Popen(["bash", "-c", body["cmd"]], cwd=W, stdout=open(log, "wb"), stderr=subprocess.STDOUT)
        JOBS[jid] = {"proc": proc, "log": log}
        self.send(200, {"id": jid})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    # a hard stop: if the pod is still alive after MAX_MIN minutes, remove it (RunPod injects RUNPOD_POD_ID and a
    # pod-scoped key for runpodctl). The client also terminates it; this is the safety net.
    mx = int(os.environ.get("MAX_MIN", "90"))
    def stop():
        subprocess.call("runpodctl remove pod $RUNPOD_POD_ID || runpodctl stop pod $RUNPOD_POD_ID", shell=True)
        os._exit(0)          # without runpodctl: end the container's main process, so the pod stops computing
    threading.Timer(mx * 60, stop).start()
    ThreadingHTTPServer(("0.0.0.0", 8888), H).serve_forever()
