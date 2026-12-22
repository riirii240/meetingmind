
"""Envoi des évènements de MeetingMind vers n8n (webhook)."""
import logging
import os
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

logger = logging.getLogger("meetingmind.notifications")

N8N_WEBHOOK_URL = os.getenv("N8N_WEBHOOK_URL")
N8N_WEBHOOK_SECRET = os.getenv("N8N_WEBHOOK_SECRET", "")


def notify_meeting_validated(payload: dict) -> bool:
    """Prévient n8n qu'une réunion a été validée.

    Renvoie True si n8n a bien reçu l'évènement. Une panne de n8n ne doit
    jamais bloquer la validation : on journalise l'erreur et on continue.
    """
    if not N8N_WEBHOOK_URL:
        logger.warning("N8N_WEBHOOK_URL absent du .env : aucune notification envoyée")
        return False
    try:
        r = requests.post(
            N8N_WEBHOOK_URL,
            json=payload,
            headers={"X-MeetingMind-Secret": N8N_WEBHOOK_SECRET},
            timeout=5,
        )
        r.raise_for_status()
        return True
    except requests.exceptions.RequestException as e:
        logger.warning("Webhook n8n injoignable : %s", e)
        return False
