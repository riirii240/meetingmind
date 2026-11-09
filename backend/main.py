from fastapi import FastAPI, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from db import get_db

app = FastAPI(title="MeetingMind AI", version="0.1")


@app.get("/")
def root():
    return {"message": "MeetingMind API is running"}


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"api": "ok", "database": "ok"}


@app.get("/meetings")
def list_meetings(db: Session = Depends(get_db)):
    rows = db.execute(
        text("SELECT id, title, meeting_date, status FROM meetings ORDER BY created_at DESC")
    ).mappings().all()
    return list(rows)