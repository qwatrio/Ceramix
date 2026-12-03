-- Create catalog tables from app.catalog_models via Base.metadata.create_all on startup.
-- This migration records the added recipe/tech-card schema used by the API.
-- On an existing installation, run the app with: uvicorn app.server:app --reload
-- The lifespan calls create_all; it creates missing tables, but does not alter existing columns.

CREATE TABLE IF NOT EXISTS recipes (
    id UUID PRIMARY KEY,
    name VARCHAR(160) NOT NULL UNIQUE,
    description TEXT NOT NULL DEFAULT '',
    is_active BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS recipe_components (
    id UUID PRIMARY KEY,
    recipe_id UUID NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    raw_material_id UUID NOT NULL REFERENCES raw_materials(id),
    quantity DOUBLE PRECISION NOT NULL,
    UNIQUE (recipe_id, raw_material_id)
);

CREATE TABLE IF NOT EXISTS steps (
    id UUID PRIMARY KEY,
    name VARCHAR(120) NOT NULL UNIQUE,
    description TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS tech_cards (
    id UUID PRIMARY KEY,
    recipe_id UUID REFERENCES recipes(id),
    name VARCHAR(160) NOT NULL UNIQUE,
    status VARCHAR(30) NOT NULL DEFAULT 'draft',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS tech_card_step_lists (
    id UUID PRIMARY KEY,
    tech_card_id UUID NOT NULL REFERENCES tech_cards(id) ON DELETE CASCADE,
    step_id UUID NOT NULL REFERENCES steps(id),
    sequence INTEGER NOT NULL,
    instructions TEXT NOT NULL DEFAULT '',
    duration_minutes INTEGER NOT NULL DEFAULT 0,
    parameters JSONB NOT NULL DEFAULT '{}'::jsonb,
    UNIQUE (tech_card_id, sequence)
);

CREATE TABLE IF NOT EXISTS recipe_versions (
    id UUID PRIMARY KEY,
    recipe_id UUID NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    version_number INTEGER NOT NULL,
    snapshot JSONB NOT NULL,
    archived_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
