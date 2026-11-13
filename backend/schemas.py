from datetime import date
from typing import Optional
from pydantic import BaseModel, Field


class TaskOut(BaseModel):
    description: str
    owner: Optional[str] = None
    deadline: Optional[date] = None


class ExtractionResult(BaseModel):
    summary: str
    decisions: list[str] = Field(default_factory=list)
    tasks: list[TaskOut] = Field(default_factory=list)


class MeetingIn(BaseModel):
    title: str
    meeting_date: Optional[date] = None
    transcript: str


class TaskUpdate(BaseModel):
    description: str
    owner: Optional[str] = None
    owner_email: Optional[str] = None
    deadline: Optional[date] = None
    status: str = "todo"   # todo | in_progress | done