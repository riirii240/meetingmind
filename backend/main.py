import time
from contextlib import asynccontextmanager
from datetime import date, timedelta

from fastapi import Depends, FastAPI, HTTPException, Query, status
from sqlalchemy import text
from sqlalchemy.orm import Session

import models  # noqa: F401  (enregistre la table users)
from assignment import MANUAL, NONE, load_people, match_owner
from auth import router as auth_router
from db import Base, engine, get_db
from llm import MODEL, extract_meeting
from models import User
from notifications import notify_meeting_validated
from schemas import MeetingIn, RoleUpdate, StatusUpdate, TaskUpdate, UserResponse
from security import get_current_user, require_admin


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)  # crée la table users si besoin
    yield


app = FastAPI(title="MeetingMind AI", version="0.8", lifespan=lifespan)
app.include_router(auth_router)


@app.get("/")
def root():
    return {"message": "MeetingMind API is running"}


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"api": "ok", "database": "ok"}


# ---------- Réunions ----------
# Analyse : tout utilisateur connecté. Consultation / correction / validation : admin.
@app.post("/meetings", status_code=status.HTTP_201_CREATED,
          dependencies=[Depends(get_current_user)])
def create_meeting(meeting: MeetingIn, db: Session = Depends(get_db)):
    t0 = time.perf_counter()
    try:
        result = extract_meeting(meeting.transcript, meeting.meeting_date)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Erreur LLM : {e}")
    latency_ms = int((time.perf_counter() - t0) * 1000)

    meeting_id = db.execute(
        text("""INSERT INTO meetings (title, meeting_date, transcript, summary, model, latency_ms)
                VALUES (:title, :date, :transcript, :summary, :model, :lat) RETURNING id"""),
        {"title": meeting.title, "date": meeting.meeting_date,
         "transcript": meeting.transcript, "summary": result.summary,
         "model": MODEL, "lat": latency_ms},
    ).scalar()

    for d in result.decisions:
        db.execute(text("INSERT INTO decisions (meeting_id, text) VALUES (:mid, :t)"),
                   {"mid": meeting_id, "t": d})

    # Affectation automatique : nom détecté par l'IA -> compte MeetingMind
    people = load_people(db)
    tasks_out = []
    for t in result.tasks:
        email, assignment = match_owner(t.owner, people)
        db.execute(
            text("""INSERT INTO tasks (meeting_id, description, owner, owner_email, deadline, assignment)
                    VALUES (:mid, :desc, :owner, :email, :deadline, :assignment)"""),
            {"mid": meeting_id, "desc": t.description, "owner": t.owner,
             "email": email, "deadline": t.deadline, "assignment": assignment},
        )
        tasks_out.append({**t.model_dump(), "owner_email": email, "assignment": assignment})

    db.commit()
    counts = {}
    for t in tasks_out:
        counts[t["assignment"]] = counts.get(t["assignment"], 0) + 1
    return {"meeting_id": meeting_id, "model": MODEL, "latency_ms": latency_ms,
            "summary": result.summary, "decisions": result.decisions,
            "tasks": tasks_out, "assignment_summary": counts}


@app.get("/meetings", dependencies=[Depends(require_admin)])
def list_meetings(db: Session = Depends(get_db)):
    rows = db.execute(
        text("""SELECT id, title, meeting_date, status, model, latency_ms
                FROM meetings ORDER BY created_at DESC""")
    ).mappings().all()
    return list(rows)


@app.get("/meetings/{meeting_id}", dependencies=[Depends(require_admin)])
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


@app.post("/meetings/{meeting_id}/validate")
def validate_meeting(meeting_id: int,
                     admin: User = Depends(require_admin),
                     db: Session = Depends(get_db)):
    res = db.execute(text("UPDATE meetings SET status = 'validated' WHERE id = :id"),
                     {"id": meeting_id})
    if res.rowcount == 0:
        raise HTTPException(status_code=404, detail="Réunion introuvable")
    db.execute(text("UPDATE tasks SET validated = TRUE WHERE meeting_id = :id"),
               {"id": meeting_id})
    db.commit()

    # Évènement envoyé à n8n (workflow « envoi des tâches par email »)
    meeting = db.execute(
        text("SELECT id, title, meeting_date, summary FROM meetings WHERE id = :id"),
        {"id": meeting_id},
    ).mappings().first()
    decisions = db.execute(
        text("SELECT text FROM decisions WHERE meeting_id = :id"), {"id": meeting_id}
    ).scalars().all()
    tasks = db.execute(
        text("""SELECT id, description, owner, owner_email, deadline, status
                FROM tasks WHERE meeting_id = :id ORDER BY id"""),
        {"id": meeting_id},
    ).mappings().all()

    payload = {
        "event": "meeting.validated",
        "validated_by": admin.name,
        "meeting": {**meeting, "meeting_date": str(meeting["meeting_date"] or "")},
        "decisions": list(decisions),
        "tasks": [{**t, "deadline": str(t["deadline"]) if t["deadline"] else None}
                  for t in tasks],
    }
    notified = notify_meeting_validated(payload)
    return {"ok": True, "meeting_id": meeting_id, "notified": notified}


# ---------- Suppression (admin uniquement) ----------
@app.delete("/meetings/{meeting_id}", dependencies=[Depends(require_admin)])
def delete_meeting(meeting_id: int, db: Session = Depends(get_db)):
    res = db.execute(text("DELETE FROM meetings WHERE id = :id"), {"id": meeting_id})
    if res.rowcount == 0:
        raise HTTPException(status_code=404, detail="Réunion introuvable")
    db.commit()
    return {"ok": True, "deleted": meeting_id}


# ---------- Tâches ----------
@app.get("/tasks", dependencies=[Depends(require_admin)])
def list_tasks(db: Session = Depends(get_db)):
    rows = db.execute(text("""
        SELECT t.*, m.title AS meeting_title
        FROM tasks t JOIN meetings m ON m.id = t.meeting_id
        ORDER BY t.deadline NULLS LAST, t.id
    """)).mappings().all()
    return list(rows)


@app.put("/tasks/{task_id}", dependencies=[Depends(require_admin)])
def update_task(task_id: int, task: TaskUpdate, db: Session = Depends(get_db)):
    current = db.execute(text("SELECT owner, owner_email, assignment FROM tasks WHERE id = :id"),
                         {"id": task_id}).mappings().first()
    if current is None:
        raise HTTPException(status_code=404, detail="Tâche introuvable")

    email = str(task.owner_email).lower() if task.owner_email else None
    if email:
        # Email saisi par l'admin : on garde le statut s'il n'a pas changé
        unchanged = email == (current["owner_email"] or "").lower()
        assignment = current["assignment"] if unchanged else MANUAL
    else:
        # Pas d'email : on retente l'affectation à partir du nom
        email, assignment = match_owner(task.owner, load_people(db)) if task.owner else (None, NONE)

    db.execute(
        text("""UPDATE tasks
                SET description = :d, owner = :o, owner_email = :e,
                    deadline = :dl, status = :s, assignment = :a
                WHERE id = :id"""),
        {"d": task.description, "o": task.owner, "e": email,
         "dl": task.deadline, "s": task.status, "a": assignment, "id": task_id},
    )
    db.commit()
    return {"ok": True, "owner_email": email, "assignment": assignment}


# ---------- Statistiques ----------
@app.get("/stats", dependencies=[Depends(require_admin)])
def stats(db: Session = Depends(get_db)):
    m = db.execute(text("""
        SELECT COUNT(*) AS total,
               COUNT(*) FILTER (WHERE status = 'validated') AS validated,
               AVG(latency_ms) AS avg_latency_ms
        FROM meetings
    """)).mappings().first()

    t = db.execute(text("""
        SELECT COUNT(*) AS total,
               COUNT(*) FILTER (WHERE status = 'todo') AS todo,
               COUNT(*) FILTER (WHERE status = 'in_progress') AS in_progress,
               COUNT(*) FILTER (WHERE status = 'done') AS done,
               COUNT(*) FILTER (WHERE deadline < CURRENT_DATE AND status <> 'done') AS overdue,
               COUNT(*) FILTER (WHERE owner IS NULL) AS no_owner,
               COUNT(*) FILTER (WHERE deadline IS NULL) AS no_deadline
        FROM tasks
    """)).mappings().first()

    by_owner = db.execute(text("""
        SELECT COALESCE(owner, 'Non attribué') AS owner, COUNT(*) AS n
        FROM tasks GROUP BY 1 ORDER BY n DESC
    """)).mappings().all()

    avg = m["avg_latency_ms"]
    return {
        "meetings": {"total": m["total"], "validated": m["validated"],
                     "avg_latency_ms": float(avg) if avg is not None else None},
        "tasks": {k: int(v or 0) for k, v in dict(t).items()},
        "by_owner": [dict(r) for r in by_owner],
    }


# ---------- Rappels d'échéance (appelé par n8n chaque jour) ----------
@app.get("/tasks/reminders", dependencies=[Depends(require_admin)])
def task_reminders(days: int = Query(2, ge=0, le=30,
                                     description="Échéances dans les N prochains jours"),
                   db: Session = Depends(get_db)):
    """Tâches validées, non terminées, avec un email, en retard ou proches de l'échéance."""
    today = date.today()
    rows = db.execute(text("""
        SELECT t.id, t.description, t.owner, t.owner_email, t.deadline, t.status,
               m.title AS meeting_title
        FROM tasks t JOIN meetings m ON m.id = t.meeting_id
        WHERE t.validated = TRUE
          AND t.status <> 'done'
          AND t.owner_email IS NOT NULL
          AND t.deadline IS NOT NULL
          AND t.deadline <= :limit
        ORDER BY t.deadline
    """), {"limit": today + timedelta(days=days)}).mappings().all()

    reminders = []
    for r in rows:
        d = r["deadline"] if isinstance(r["deadline"], date) else date.fromisoformat(str(r["deadline"]))
        reminders.append({**r, "deadline": d.isoformat(), "days_left": (d - today).days})
    return reminders


# ---------- Espace membre : mes tâches ----------
def _owner_params(user: User) -> dict:
    return {"email": user.email.lower()}


# Une tâche appartient à un membre uniquement par son email (renseigné par
# l'affectation automatique ou par un admin). Le nom seul ne suffit pas :
# n'importe qui pourrait créer un compte avec le prénom d'un autre.
MY_TASK_FILTER = "LOWER(t.owner_email) = :email"


@app.get("/tasks/me")
def my_tasks(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Tâches attribuées à l'utilisateur (par email, prénom ou nom complet)."""
    rows = db.execute(text(f"""
        SELECT t.id, t.description, t.owner, t.deadline, t.status,
               m.title AS meeting_title, m.meeting_date
        FROM tasks t JOIN meetings m ON m.id = t.meeting_id
        WHERE {MY_TASK_FILTER}
        ORDER BY t.deadline NULLS LAST, t.id
    """), _owner_params(user)).mappings().all()
    return list(rows)


@app.patch("/tasks/{task_id}/status")
def update_task_status(task_id: int, body: StatusUpdate,
                       user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)):
    task = db.execute(text("SELECT id FROM tasks t WHERE t.id = :id"),
                      {"id": task_id}).first()
    if task is None:
        raise HTTPException(status_code=404, detail="Tâche introuvable")
    if user.role != "admin":
        mine = db.execute(text(f"SELECT id FROM tasks t WHERE t.id = :id AND {MY_TASK_FILTER}"),
                          {"id": task_id, **_owner_params(user)}).first()
        if mine is None:
            raise HTTPException(status_code=403, detail="Cette tâche ne t'est pas attribuée")
    db.execute(text("UPDATE tasks SET status = :s WHERE id = :id"),
               {"s": body.status, "id": task_id})
    db.commit()
    return {"ok": True, "task_id": task_id, "status": body.status}


# ---------- Gestion des utilisateurs (admin) ----------
@app.get("/users", response_model=list[UserResponse], dependencies=[Depends(require_admin)])
def list_users(db: Session = Depends(get_db)):
    return db.query(User).order_by(User.id).all()


@app.patch("/users/{user_id}/role", response_model=UserResponse)
def change_role(user_id: int, body: RoleUpdate,
                admin: User = Depends(require_admin),
                db: Session = Depends(get_db)):
    if user_id == admin.id and body.role != "admin":
        raise HTTPException(status_code=400,
                            detail="Tu ne peux pas retirer ton propre rôle d'administrateur")
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable")
    target.role = body.role
    db.commit()
    db.refresh(target)
    return target
