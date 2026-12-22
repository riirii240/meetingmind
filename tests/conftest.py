"""Configuration pytest : base SQLite temporaire et LLM simulé (aucun appel à Groq)."""
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "eval"))

# Variables d'environnement AVANT d'importer l'application
_DB = Path(tempfile.mkdtemp()) / "test.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_DB}"
os.environ["JWT_SECRET_KEY"] = "cle-de-test-uniquement-0123456789abcdef0123456789"
os.environ["GROQ_API_KEY"] = "test"
os.environ["N8N_WEBHOOK_URL"] = ""
os.environ["SERVICE_ACCOUNT_EMAILS"] = "n8n@meetingmind.ma"

# Tables métier (équivalent SQLite de backend/schema.sql)
with sqlite3.connect(_DB) as c:
    c.executescript("""
    CREATE TABLE meetings (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
        meeting_date DATE, transcript TEXT NOT NULL, summary TEXT, status TEXT DEFAULT 'draft',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, model TEXT, latency_ms INTEGER);
    CREATE TABLE decisions (id INTEGER PRIMARY KEY AUTOINCREMENT,
        meeting_id INTEGER REFERENCES meetings(id) ON DELETE CASCADE, text TEXT NOT NULL);
    CREATE TABLE tasks (id INTEGER PRIMARY KEY AUTOINCREMENT,
        meeting_id INTEGER REFERENCES meetings(id) ON DELETE CASCADE, description TEXT NOT NULL,
        owner TEXT, owner_email TEXT, deadline DATE, status TEXT DEFAULT 'todo',
        validated BOOLEAN DEFAULT 0, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        assignment TEXT DEFAULT 'none');
    """)

import main  # noqa: E402
from schemas import ExtractionResult, TaskOut  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


def fake_extract(transcript, meeting_date=None):
    """LLM simulé : renvoie toujours le même résultat."""
    return ExtractionResult(
        summary="Résumé de test",
        decisions=["Utiliser Groq"],
        tasks=[
            TaskOut(description="Préparer les slides", owner="Rihab", deadline="2026-11-25"),
            TaskOut(description="Corriger le bug", owner="TAHA", deadline="2020-01-01"),
            TaskOut(description="Envoyer les données", owner="Karim"),
            TaskOut(description="Relire le rapport"),
        ],
    )


@pytest.fixture(scope="session")
def client():
    main.extract_meeting = fake_extract           # aucun appel réseau au LLM
    main.notify_meeting_validated = lambda payload: True  # pas d'appel à n8n
    with TestClient(main.app) as c:
        yield c


def _account(client, name, email, password="motdepasse1"):
    client.post("/auth/register", json={"name": name, "email": email, "password": password})
    r = client.post("/auth/login", data={"username": email, "password": password})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def admin_headers(client):
    headers = _account(client, "Taha Hakim", "taha@test.ma")
    from db import SessionLocal
    from models import User
    with SessionLocal() as db:  # promotion admin (équivalent de create_admin.py)
        db.query(User).filter(User.email == "taha@test.ma").update({"role": "admin"})
        db.commit()
    return headers


@pytest.fixture(scope="session")
def member_headers(client):
    return _account(client, "Rihab Zitouni", "rihab@test.ma")
