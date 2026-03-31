from pydantic import BaseModel
from datetime import datetime


class DocumentResponse(BaseModel):
    document_id: str
    filename: str
    size_bytes: int
    uploader_id: str
    created_at: datetime
    updated_at: datetime
