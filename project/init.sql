CREATE TABLE screens (
    slug text PRIMARY KEY,
    version bigint NOT NULL DEFAULT 1 CHECK(version > 0),
    published_version bigint,
    draft jsonb NOT NULL,
    CHECK(published_version IS NULL OR published_version <= version)
);
CREATE TABLE outbox (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    slug text NOT NULL REFERENCES screens(slug),
    version bigint NOT NULL,
    config jsonb NOT NULL,
    delivered_at timestamptz,
    UNIQUE(slug,version)
);
CREATE INDEX outbox_pending ON outbox(id) WHERE delivered_at IS NULL;
