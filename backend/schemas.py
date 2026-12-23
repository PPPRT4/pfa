from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, StringConstraints


class UserCreate(BaseModel):
    username: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    email: EmailStr
    password: str = Field(min_length=8)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class NoteUpdate(BaseModel):
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=800)]


class NoteCreate(NoteUpdate):
    title: str | None = None
    request_id: UUID | None = None


class PromptRequest(BaseModel):
    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class NoteSource(BaseModel):
    type: Literal["note"]
    noteId: int
    revision: int
    title: str
    evidence: str


class MessageSource(BaseModel):
    type: Literal["message"]
    evidence: str


class ChatResponse(BaseModel):
    answer: str
    status: Literal["supported", "partial", "insufficient"]
    sources: list[NoteSource | MessageSource]
