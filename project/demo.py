import json
import os
import time
import urllib.request
import urllib.error
from pathlib import Path

BASE = "http://127.0.0.1:8000"
TOKEN = os.environ.get("ADMIN_TOKEN")
if not TOKEN:
    for line in Path(".env").read_text().splitlines():
        if line.startswith("ADMIN_TOKEN="):
            TOKEN = line.split("=", 1)[1].strip()
if not TOKEN:
    raise SystemExit("Set ADMIN_TOKEN")

def request(method, path, body=None, etag=None):
    headers = {"Authorization": "Bearer " + TOKEN}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if etag:
        headers["If-Match"] = etag
    req = urllib.request.Request(BASE + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=5) as response:
        return response.status, response.headers.get("ETag"), json.load(response)

payload = json.loads(Path("screen.json").read_text(encoding="utf-8"))
try:
    status, etag, body = request("POST", "/screens", payload)
except urllib.error.HTTPError as error:
    if error.code != 409:
        raise
    status, etag, body = request("GET", "/screens/home")
print("draft", status, etag)
status, etag, body = request("POST", "/screens/home/publish", etag=etag)
print("accepted", status, etag)
for _ in range(20):
    try:
        status, _, body = request("GET", "/render/home")
        print(json.dumps(body, ensure_ascii=False, indent=2))
        break
    except urllib.error.HTTPError as error:
        if error.code != 503:
            raise
        time.sleep(1)
else:
    raise SystemExit("Projection not ready: inspect worker logs")
