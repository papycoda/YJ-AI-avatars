from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class AvatarMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filename: str
    content_type: str
    size_bytes: int = Field(ge=0)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    created_at: datetime
    updated_at: datetime


class AvatarList(BaseModel):
    items: list[AvatarMetadata]


class HealthResponse(BaseModel):
    status: str
    storage_backend: str
