"""Service d'affectation : relie le nom détecté par l'IA à un compte MeetingMind."""
import os
import unicodedata

from sqlalchemy import text
from sqlalchemy.orm import Session

# Statuts possibles d'une affectation
AUTO = "auto"            # un seul compte correspond : email rempli automatiquement
MANUAL = "manual"        # email saisi ou modifié par un admin
AMBIGUOUS = "ambiguous"  # plusieurs comptes correspondent : on ne devine pas
UNKNOWN = "unknown"      # un nom a été détecté, mais aucun compte ne correspond
NONE = "none"            # aucun responsable dans la transcription


def normalize(value: str | None) -> str:
    """Minuscules, sans accents ni espaces superflus : « Rihab » == « rihab » == « RIHAB »."""
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(c for c in value if not unicodedata.combining(c))
    return " ".join(value.lower().split())


def _service_emails() -> set[str]:
    raw = os.getenv("SERVICE_ACCOUNT_EMAILS", "n8n@meetingmind.ma")
    return {e.strip().lower() for e in raw.split(",") if e.strip()}


def load_people(db: Session) -> list[dict]:
    """Comptes humains (les comptes de service comme n8n sont exclus)."""
    rows = db.execute(text("SELECT name, email FROM users")).mappings().all()
    excluded = _service_emails()
    return [dict(r) for r in rows if r["email"].lower() not in excluded]


def match_owner(owner: str | None, people: list[dict]) -> tuple[str | None, str]:
    """Renvoie (email, statut) pour le responsable détecté par l'IA."""
    if not owner or not owner.strip():
        return None, NONE

    target = normalize(owner)

    # 1) Nom complet identique (« Youssef Alami »)
    full = [p for p in people if normalize(p["name"]) == target]
    if len(full) == 1:
        return full[0]["email"], AUTO
    if len(full) > 1:
        return None, AMBIGUOUS

    # 2) Prénom identique (« Youssef » -> « Youssef Alami »)
    first = [p for p in people if normalize(p["name"]).split()[:1] == [target]]
    if len(first) == 1:
        return first[0]["email"], AUTO
    if len(first) > 1:
        return None, AMBIGUOUS

    # 3) Aucun compte (ex. « Sara et Youssef », personne extérieure)
    return None, UNKNOWN
