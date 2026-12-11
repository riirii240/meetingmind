from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from db import get_db
from llm import extract_meeting
from schemas import MeetingIn, TaskUpdate

app = FastAPI(title="MeetingMind AI", version="0.3")


@app.get("/")
def root():
    return {"message": "MeetingMind API is running"}


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"api": "ok", "database": "ok"}


@app.post("/meetings")
def create_meeting(meeting: MeetingIn, db: Session = Depends(get_db)):
    try:
        result = extract_meeting(meeting.transcript, meeting.meeting_date)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Erreur LLM : {e}")

    meeting_id = db.execute(
        text("""INSERT INTO meetings (title, meeting_date, transcript, summary)
                VALUES (:title, :date, :transcript, :summary) RETURNING id"""),
        {"title": meeting.title, "date": meeting.meeting_date,
         "transcript": meeting.transcript, "summary": result.summary},
    ).scalar()

    for d in result.decisions:
        db.execute(
            text("INSERT INTO decisions (meeting_id, text) VALUES (:mid, :t)"),
            {"mid": meeting_id, "t": d},
        )

    for t in result.tasks:
        db.execute(
            text("""INSERT INTO tasks (meeting_id, description, owner, deadline)
                    VALUES (:mid, :desc, :owner, :deadline)"""),
            {"mid": meeting_id, "desc": t.description,
             "owner": t.owner, "deadline": t.deadline},
        )

    db.commit()
    return {"meeting_id": meeting_id, **result.model_dump()}


@app.get("/meetings")
def list_meetings(db: Session = Depends(get_db)):
    rows = db.execute(
        text("SELECT id, title, meeting_date, status FROM meetings ORDER BY created_at DESC")
    ).mappings().all()
    return list(rows)


@app.get("/meetings/{meeting_id}")
def get_meeting(meeting_id: int, db: Session = Depends(get_db)):
    meeting = db.execute(
        text("SELECT * FROM meetings WHERE id = :id"), {"id": meeting_id}
    ).mappings().first()
    if not meeting:
        raise HTTPException(status_code=404, detail="Réunion introuvable")
    decisions = db.execute(
        text("SELECT id, text FROM decisions WHERE meeting_id = :id"), {"id": meeting_id}
    ).mappings().all()
    tasks = db.execute(
        text("SELECT * FROM tasks WHERE meeting_id = :id ORDER BY id"), {"id": meeting_id}
    ).mappings().all()
    return {**meeting, "decisions": list(decisions), "tasks": list(tasks)}


@app.get("/tasks")
def list_tasks(db: Session = Depends(get_db)):
    rows = db.execute(text("""
        SELECT t.*, m.title AS meeting_title
        FROM tasks t JOIN meetings m ON m.id = t.meeting_id
        ORDER BY t.deadline NULLS LAST, t.id
    """)).mappings().all()
    return list(rows)


@app.put("/tasks/{task_id}")
def update_task(task_id: int, task: TaskUpdate, db: Session = Depends(get_db)):
    res = db.execute(
        text("""UPDATE tasks
                SET description = :d, owner = :o, owner_email = :e,
                    deadline = :dl, status = :s
                WHERE id = :id"""),
        {"d": task.description, "o": task.owner, "e": task.owner_email,
         "dl": task.deadline, "s": task.status, "id": task_id},
    )
    if res.rowcount == 0:
        raise HTTPException(status_code=404, detail="Tâche introuvable")
    db.commit()
    return {"ok": True}


@app.post("/meetings/{meeting_id}/validate")
def validate_meeting(meeting_id: int, db: Session = Depends(get_db)):
    res = db.execute(
        text("UPDATE meetings SET status = 'validated' WHERE id = :id"), {"id": meeting_id}
    )
    if res.rowcount == 0:
        raise HTTPException(status_code=404, detail="Réunion introuvable")
    db.execute(
        text("UPDATE tasks SET validated = TRUE WHERE meeting_id = :id"), {"id": meeting_id}
    )
    db.commit()
    return {"ok": True, "meeting_id": meeting_id}
