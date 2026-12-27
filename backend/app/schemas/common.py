from datetime import datetime
import uuid
from pydantic import BaseModel, ConfigDict


class HealthResponse(BaseModel):
    api_status: str
    database_status: str
    version: str


class MessageResponse(BaseModel):
    message: str


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor_user_id: uuid.UUID | None
    action: str
    object_type: str
    object_id: str
    timestamp: datetime
    previous_hash: str
    entry_hash: str
