import os
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pymongo import MongoClient
from models import Missing, Conflict, ProjectionPending

class Repository:
    """PostgreSQL is authoritative; MongoDB stores immutable published snapshots."""
    def __init__(self):
        self.dsn = os.environ["DATABASE_URL"]
        self.mongo = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=2000,
                                 connectTimeoutMS=2000, socketTimeoutMS=3000)
        self.snapshots = self.mongo.bdui.snapshots

    def close(self):
        self.mongo.close()

    def connection(self):
        return psycopg.connect(self.dsn, connect_timeout=3, row_factory=dict_row)

    def create(self, slug, config):
        try:
            with self.connection() as conn:
                row = conn.execute("""INSERT INTO screens(slug,draft)
                    VALUES (%s,%s) RETURNING *""", (slug, Jsonb(config))).fetchone()
                return row
        except psycopg.errors.UniqueViolation as exc:
            raise Conflict("slug already exists") from exc

    def get(self, slug):
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM screens WHERE slug=%s", (slug,)).fetchone()
        if row is None:
            raise Missing(slug)
        return row

    def edit(self, slug, version, config):
        with self.connection() as conn:
            row = conn.execute("""UPDATE screens SET draft=%s, version=version+1
                WHERE slug=%s AND version=%s RETURNING *""",
                (Jsonb(config), slug, version)).fetchone()
            if row is None:
                exists = conn.execute("SELECT 1 FROM screens WHERE slug=%s", (slug,)).fetchone()
                if exists is None:
                    raise Missing(slug)
                raise Conflict("stale version")
        return row

    def publish(self, slug, version):
        with self.connection() as conn:
            row = conn.execute("""UPDATE screens SET version=version+1,
                published_version=version+1 WHERE slug=%s AND version=%s RETURNING *""",
                (slug, version)).fetchone()
            if row is None:
                exists = conn.execute("SELECT 1 FROM screens WHERE slug=%s", (slug,)).fetchone()
                if exists is None:
                    raise Missing(slug)
                raise Conflict("stale version")
            # The snapshot and intent to deliver commit atomically in PostgreSQL.
            conn.execute("""INSERT INTO outbox(slug,version,config)
                VALUES (%s,%s,%s)""", (slug, row["version"], Jsonb(row["draft"])))
        return row

    def sync_once(self):
        # shortcut: one worker holds a row lock during Mongo I/O; introduce leases
        # and a separate delivery queue if throughput or lock duration becomes a problem.
        with self.connection() as conn:
            row = conn.execute("""SELECT * FROM outbox WHERE delivered_at IS NULL
                ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED""").fetchone()
            if row is None:
                return False
            key = f"{row['slug']}:{row['version']}"
            self.snapshots.update_one({"_id": key}, {"$setOnInsert": {
                "slug": row["slug"], "version": row["version"], "config": row["config"]}}, upsert=True)
            conn.execute("UPDATE outbox SET delivered_at=now() WHERE id=%s", (row["id"],))
        return True

    def render(self, slug):
        row = self.get(slug)
        version = row["published_version"]
        if version is None:
            raise Missing("screen not published")
        doc = self.snapshots.find_one({"_id": f"{slug}:{version}"}, {"_id": 0})
        if doc is None:
            raise ProjectionPending("publication is not delivered yet")
        return doc
