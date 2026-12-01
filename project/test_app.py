from copy import deepcopy
from fastapi.testclient import TestClient
from main import create_app
from models import Missing, Conflict, ProjectionPending

CONFIG = {"schema_version": 1, "blocks": [{"id": "title", "type": "heading", "text": "Hello"}]}
AUTH = {"Authorization": "Bearer test-token"}

class MemoryRepo:
    """A deterministic fake: API tests only, not a database transaction test."""
    def __init__(self):
        self.rows = {}
        self.snapshots = {}
        self.outbox = []
    def create(self, slug, config):
        if slug in self.rows:
            raise Conflict("duplicate slug")
        self.rows[slug] = {"slug": slug, "version": 1, "published_version": None, "draft": deepcopy(config)}
        return deepcopy(self.rows[slug])
    def get(self, slug):
        if slug not in self.rows:
            raise Missing(slug)
        return deepcopy(self.rows[slug])
    def check(self, slug, version):
        row = self.get(slug)
        if row["version"] != version:
            raise Conflict("stale version")
        return row
    def edit(self, slug, version, config):
        row = self.check(slug, version)
        row.update(draft=deepcopy(config), version=version+1)
        self.rows[slug] = row
        return deepcopy(row)
    def publish(self, slug, version):
        row = self.check(slug, version)
        row.update(version=version+1, published_version=version+1)
        self.rows[slug] = row
        self.outbox.append({"slug": slug, "version": row["version"], "config": deepcopy(row["draft"])})
        return deepcopy(row)
    def sync_once(self):
        if not self.outbox:
            return False
        doc = self.outbox.pop(0)
        self.snapshots.setdefault((doc["slug"],doc["version"]),doc)
        return True
    def render(self, slug):
        row = self.get(slug)
        if row["published_version"] is None:
            raise Missing("not published")
        doc = self.snapshots.get((slug,row["published_version"]))
        if doc is None:
            raise ProjectionPending("not delivered")
        return deepcopy(doc)

def client():
    repo = MemoryRepo()
    return TestClient(create_app(repo=repo, token="test-token")), repo

def create(c):
    return c.post("/screens", json={"slug":"home", "config":CONFIG}, headers=AUTH)

def test_authentication():
    c, _ = client()
    with c:
        assert c.get("/screens/home").status_code == 401
        assert c.get("/health/live").status_code == 200

def test_create_and_duplicate():
    c, _ = client()
    with c:
        result = create(c)
        assert result.status_code == 201
        assert result.headers["etag"] == '"1"'
        assert create(c).status_code == 409

def test_validation():
    c, _ = client()
    with c:
        broken = deepcopy(CONFIG)
        broken["blocks"].append(deepcopy(broken["blocks"][0]))
        assert c.post("/screens", json={"slug":"home", "config":broken}, headers=AUTH).status_code == 422
        broken = deepcopy(CONFIG)
        broken["schema_version"] = True
        assert c.post("/screens", json={"slug":"home", "config":broken}, headers=AUTH).status_code == 422
        broken = deepcopy(CONFIG)
        broken["blocks"][0]["type"] = "script"
        assert c.post("/screens", json={"slug":"home", "config":broken}, headers=AUTH).status_code == 422
        broken = deepcopy(CONFIG)
        broken["blocks"][0]["type"] = "button"
        assert c.post("/screens", json={"slug":"home", "config":broken}, headers=AUTH).status_code == 422

def test_optimistic_lock():
    c, _ = client()
    with c:
        create(c)
        assert c.put("/screens/home",json=CONFIG,headers=AUTH).status_code==428
        headers={**AUTH,"If-Match":'"1"'}
        assert c.put("/screens/home",json=CONFIG,headers=headers).status_code==200
        assert c.put("/screens/home",json=CONFIG,headers=headers).status_code==412

def test_publication_delivery_and_cache():
    c, repo = client()
    with c:
        create(c)
        assert c.get("/render/home").status_code==404
        result=c.post("/screens/home/publish",headers={**AUTH,"If-Match":'"1"'})
        assert result.status_code==202
        assert c.get("/render/home").status_code==503
        assert repo.sync_once()
        result=c.get("/render/home")
        assert result.status_code==200 and result.json()["version"]==2
        assert c.get("/render/home",headers={"If-None-Match":result.headers["etag"]}).status_code==304
        assert not repo.sync_once()

def test_edit_does_not_change_published_snapshot():
    c, repo=client()
    with c:
        create(c)
        c.post("/screens/home/publish",headers={**AUTH,"If-Match":'"1"'})
        repo.sync_once()
        changed=deepcopy(CONFIG)
        changed["blocks"][0]["text"]="Draft only"
        assert c.put("/screens/home",json=changed,headers={**AUTH,"If-Match":'"2"'}).status_code==200
        assert c.get("/render/home").json()["config"]["blocks"][0]["text"]=="Hello"

def test_missing_and_invalid_version():
    c, _=client()
    with c:
        assert c.get("/screens/missing",headers=AUTH).status_code==404
        assert c.put("/screens/home",json=CONFIG,headers={**AUTH,"If-Match":"no"}).status_code==400
