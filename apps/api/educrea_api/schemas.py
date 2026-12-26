from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=1024)


class UserOut(BaseModel):
    is_guest: bool
    is_admin: bool
    included_ai_authorized: bool
    id: UUID
    email: str
    model_config = ConfigDict(from_attributes=True)


class SessionOut(BaseModel):
    user: UserOut
    csrf_token: str


MAX_TAGS = 10
MAX_TAG_CHARS = 30


class ProjectCreate(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=5000)


class ProjectUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=5000)
    tags: list[str] | None = Field(default=None, max_length=50)

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        tags: dict[str, str] = {}
        for tag in value:
            tag = " ".join(tag.replace(",", " ").split())
            if len(tag) > MAX_TAG_CHARS:
                raise ValueError(f"Cada etiqueta puede tener {MAX_TAG_CHARS} caracteres como máximo")
            if tag:
                tags.setdefault(tag.casefold(), tag)
        if len(tags) > MAX_TAGS:
            raise ValueError(f"Un proyecto puede tener {MAX_TAGS} etiquetas como máximo")
        return list(tags.values())


class ProjectOut(BaseModel):
    id: UUID
    slug: str
    title: str
    description: str
    tags: list[str] = []
    kind: str = ""
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class FileCreate(BaseModel):
    path: str = Field(min_length=1, max_length=200)
    content: str = ""


class FileUpdate(BaseModel):
    content: str
    expected_version: int = Field(ge=1)


class FileOut(BaseModel):
    id: UUID
    project_id: UUID
    path: str
    content: str
    version: int
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class FileSummary(BaseModel):
    is_sample: bool = False
    id: UUID
    path: str
    version: int
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)

