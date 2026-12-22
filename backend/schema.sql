-- Réunions
CREATE TABLE IF NOT EXISTS meetings (
    id          SERIAL PRIMARY KEY,
    title       VARCHAR(255) NOT NULL,
    meeting_date DATE,
    transcript  TEXT NOT NULL,
    summary     TEXT,
    status      VARCHAR(20) DEFAULT 'draft',   -- draft | validated
    created_at  TIMESTAMP DEFAULT NOW()
);

-- Décisions prises pendant la réunion
CREATE TABLE IF NOT EXISTS decisions (
    id          SERIAL PRIMARY KEY,
    meeting_id  INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    text        TEXT NOT NULL
);

-- Tâches à réaliser
CREATE TABLE IF NOT EXISTS tasks (
    id           SERIAL PRIMARY KEY,
    meeting_id   INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    description  TEXT NOT NULL,
    owner        VARCHAR(100),          -- NULL si non mentionné
    owner_email  VARCHAR(255),          -- pour les notifications n8n
    deadline     DATE,                  -- NULL si non mentionnée
    status       VARCHAR(20) DEFAULT 'todo',  -- todo | in_progress | done
    validated    BOOLEAN DEFAULT FALSE,
    created_at   TIMESTAMP DEFAULT NOW()
);
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS assignment VARCHAR(20) DEFAULT 'none';

ALTER TABLE tasks ADD COLUMN IF NOT EXISTS assignment VARCHAR(20) DEFAULT 'none';
