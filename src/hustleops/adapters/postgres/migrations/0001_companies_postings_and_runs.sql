-- The first tables: who is watched, what was collected, and the runs that collected it.
--
-- A file of this folder is applied once, in the order of its number, and is never
-- changed afterwards: a change of the schema is a new file (ADR-0023).

-- a company of the watchlist, by the name its owner gives it
CREATE TABLE company (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL UNIQUE,
    added_at timestamptz NOT NULL
);

-- how a company is read: a connector and the settings it was given. A company that
-- changes its connector or its settings gets a new source, and keeps the old one.
CREATE TABLE source (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id bigint NOT NULL REFERENCES company (id),
    connector text NOT NULL,
    settings jsonb NOT NULL,
    added_at timestamptz NOT NULL,
    UNIQUE (company_id, connector, settings)
);

-- one run of collection; finished_at stays empty for a run that was cut short
CREATE TABLE run (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    started_at timestamptz NOT NULL,
    finished_at timestamptz,
    CHECK (finished_at IS NULL OR finished_at >= started_at)
);

-- what a run did with one source: the figures of its answer, or the error that
-- stood in its place and its reason
CREATE TABLE run_source (
    run_id bigint NOT NULL REFERENCES run (id),
    source_id bigint NOT NULL REFERENCES source (id),
    at timestamptz NOT NULL,
    read integer CHECK (read >= 0),
    new integer CHECK (new >= 0),
    changed integer CHECK (changed >= 0),
    gone integer CHECK (gone >= 0),
    back integer CHECK (back >= 0),
    error text,
    reason text,
    PRIMARY KEY (run_id, source_id),
    -- an answer has its five figures and no error; a failure has an error, a reason
    -- and no figure
    CHECK (
        (
            error IS NULL
            AND reason IS NULL
            AND read IS NOT NULL
            AND new IS NOT NULL
            AND changed IS NOT NULL
            AND gone IS NOT NULL
            AND back IS NOT NULL
        )
        OR (
            error IS NOT NULL
            AND reason IS NOT NULL
            AND read IS NULL
            AND new IS NULL
            AND changed IS NULL
            AND gone IS NULL
            AND back IS NULL
        )
    )
);

-- the runs of a source, the last first: how long it has not answered
CREATE INDEX run_source_by_source ON run_source (source_id, run_id DESC);

-- a posting: the same one from a run to the next, by its source and the identifier
-- the source gives it
CREATE TABLE posting (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_id bigint NOT NULL REFERENCES source (id),
    external_id text NOT NULL,
    first_seen_at timestamptz NOT NULL,
    last_seen_at timestamptz NOT NULL,
    -- when an answer of the source came without it; empty while the source shows it
    gone_at timestamptz,
    UNIQUE (source_id, external_id),
    CHECK (last_seen_at >= first_seen_at)
);

-- every content a posting had: a content that changes is a new row, and no row is
-- rewritten except for the last time it was seen
CREATE TABLE posting_version (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    posting_id bigint NOT NULL REFERENCES posting (id),
    number integer NOT NULL CHECK (number >= 1),
    -- the run that first read this content
    run_id bigint NOT NULL REFERENCES run (id),
    content_hash text NOT NULL,
    title text NOT NULL,
    place text,
    url text NOT NULL,
    text text NOT NULL,
    published_at timestamptz,
    updated_at timestamptz,
    -- the answer of the source for this posting, as it came
    raw jsonb NOT NULL,
    first_seen_at timestamptz NOT NULL,
    last_seen_at timestamptz NOT NULL,
    UNIQUE (posting_id, number),
    CHECK (last_seen_at >= first_seen_at)
);
