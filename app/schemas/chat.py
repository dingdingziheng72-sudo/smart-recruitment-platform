from pydantic import BaseModel, Field


class ChatSendBody(BaseModel):
    content: str = Field(..., min_length=1, max_length=2000, description="消息正文")
    position_id: int | None = Field(None, description="关联职位 ID（可选）")
