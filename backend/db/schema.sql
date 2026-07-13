-- PPE Detection System — Postgres schema
-- Run once after creating database and user:
--   psql -U user_ppe -d ppe_detection -f backend/db/schema.sql

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Users (from data/users.json)
CREATE TABLE users (
    id              TEXT PRIMARY KEY,
    email           TEXT NOT NULL,
    username        TEXT NOT NULL,
    name            TEXT NOT NULL DEFAULT '',
    password_hash   TEXT NOT NULL,
    role            TEXT NOT NULL,
    scope_type      TEXT NOT NULL DEFAULT 'camera',
    scope_ids       JSONB NOT NULL DEFAULT '[]'::jsonb,
    active          BOOLEAN NOT NULL DEFAULT TRUE,
    must_reset_password BOOLEAN NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
-- One email may have multiple role rows (see users.json); index by id only.

-- Locations (from data/locations.json)
CREATE TABLE locations (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE UNIQUE INDEX ux_locations_name ON locations (LOWER(name));

CREATE TABLE location_areas (
    id              TEXT PRIMARY KEY,
    location_id     TEXT NOT NULL REFERENCES locations(id) ON DELETE CASCADE,
    name            TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_location_areas_location_id ON location_areas(location_id);

-- Cameras (from data/camera_policies.json cameras[])
CREATE TABLE cameras (
    id                      TEXT PRIMARY KEY,
    name                    TEXT NOT NULL,
    source                  TEXT NOT NULL,
    location_name           TEXT NOT NULL DEFAULT '',
    violations_since        TEXT NOT NULL DEFAULT '',
    detail_violations_since TEXT NOT NULL DEFAULT '',
    hidden_violation_images JSONB NOT NULL DEFAULT '[]'::jsonb,
    email_alerts            BOOLEAN NOT NULL DEFAULT TRUE,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_cameras_location_name ON cameras (LOWER(location_name));

-- Camera zone assignments (from camera_policies.json zone_configs[])
CREATE TABLE camera_zone_assignments (
    id                  TEXT PRIMARY KEY,
    camera_id           TEXT NOT NULL REFERENCES cameras(id) ON DELETE CASCADE,
    location_area_id    TEXT NOT NULL REFERENCES location_areas(id) ON DELETE RESTRICT,
    rule                TEXT NOT NULL DEFAULT 'ppe',
    rules               JSONB NOT NULL DEFAULT '["ppe"]'::jsonb,
    bounds              JSONB NOT NULL DEFAULT '[0,0,1,1]'::jsonb,
    detection_areas     JSONB NOT NULL DEFAULT '[]'::jsonb,
    zones_saved         BOOLEAN NOT NULL DEFAULT FALSE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (camera_id)
);
CREATE INDEX idx_cza_location_area_id ON camera_zone_assignments(location_area_id);

-- Camera detail prefs (from data/camera_detail_prefs.json)
CREATE TABLE camera_detail_prefs (
    camera_id               TEXT PRIMARY KEY REFERENCES cameras(id) ON DELETE CASCADE,
    detail_violations_since TEXT NOT NULL DEFAULT '',
    hidden_violation_images JSONB NOT NULL DEFAULT '[]'::jsonb,
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Saved dashboard filters (from data/saved_filters.json)
CREATE TABLE saved_filters (
    id          TEXT PRIMARY KEY,
    user_email  TEXT NOT NULL,
    label       TEXT NOT NULL,
    criteria    JSONB NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_saved_filters_user_email ON saved_filters (LOWER(user_email));

-- Alert escalations (from data/alert_escalations.json)
CREATE TABLE alert_escalations (
    id              TEXT PRIMARY KEY,
    image_basename  TEXT NOT NULL,
    violation_id    TEXT,
    camera_id       TEXT,
    delay_sec       INTEGER NOT NULL DEFAULT 120,
    status          TEXT NOT NULL DEFAULT 'active',
    levels          JSONB NOT NULL,
    created_at      DOUBLE PRECISION NOT NULL,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_alert_esc_image ON alert_escalations(image_basename);
CREATE INDEX idx_alert_esc_status ON alert_escalations(status);

CREATE TABLE alert_ack_tokens (
    token       TEXT PRIMARY KEY,
    esc_id      TEXT NOT NULL REFERENCES alert_escalations(id) ON DELETE CASCADE,
    level       INTEGER NOT NULL,
    email       TEXT NOT NULL DEFAULT '',
    created_at  DOUBLE PRECISION NOT NULL
);
CREATE INDEX idx_alert_ack_tokens_esc_id ON alert_ack_tokens(esc_id);

-- Violations (from violations/violations.db)
CREATE TABLE violations (
    id                  TEXT PRIMARY KEY,
    datetime            TEXT NOT NULL,
    image               TEXT NOT NULL UNIQUE,
    no_helmet           BOOLEAN NOT NULL DEFAULT FALSE,
    no_vest             BOOLEAN NOT NULL DEFAULT FALSE,
    no_glasses          BOOLEAN NOT NULL DEFAULT FALSE,
    no_mask             BOOLEAN NOT NULL DEFAULT FALSE,
    person_detected     BOOLEAN NOT NULL DEFAULT FALSE,
    vehicle_detected    BOOLEAN NOT NULL DEFAULT FALSE,
    location            TEXT NOT NULL DEFAULT '',
    camera_id           TEXT NOT NULL DEFAULT '',
    camera_name         TEXT NOT NULL DEFAULT '',
    zone_name           TEXT NOT NULL DEFAULT '',
    area_rule           TEXT NOT NULL DEFAULT '',
    violation_summary   TEXT NOT NULL DEFAULT '',
    clip                TEXT NOT NULL DEFAULT '',
    process_category    TEXT NOT NULL DEFAULT 'unsafe_act',
    image_raw           TEXT NOT NULL DEFAULT '',
    image_mime          TEXT NOT NULL DEFAULT 'image/jpeg',
    image_blob          BYTEA,
    image_raw_blob      BYTEA,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_violations_datetime ON violations(datetime DESC);
CREATE INDEX idx_violations_location ON violations(location);
CREATE INDEX idx_violations_camera_id ON violations(camera_id);
CREATE INDEX idx_violations_process_category ON violations(process_category);
