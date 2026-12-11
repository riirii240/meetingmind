
from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# ---------- Réunions & extraction IA ----------
class TaskOut(BaseModel):
    description: str
    owner: Optional[str] = None       # None si personne n'est cité
    deadline: Optional[date] = None   # None si aucune date explicite


class ExtractionResult(BaseModel):
    summary: str
    decisions: list[str] = Field(default_factory=list)
    tasks: list[TaskOut] = Field(default_factory=list)


class MeetingIn(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    meeting_date: Optional[date] = None
    transcript: str = Field(min_length=1)


class TaskUpdate(BaseModel):
    description: str = Field(min_length=1)
    owner: Optional[str] = None
    owner_email: Optional[EmailStr] = None
    deadline: Optional[date] = None
    status: Literal["todo", "in_progress", "done"] = "todo"


# ---------- Authentification ----------
class UserCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: EmailStr
    role: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str


class StatusUpdate(BaseModel):
    status: Literal["todo", "in_progress", "done"]


class RoleUpdate(BaseModel):
    role: Literal["membre", "admin"]
