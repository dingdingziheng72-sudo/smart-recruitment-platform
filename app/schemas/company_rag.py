from typing import Literal

from pydantic import BaseModel, Field


class RagChatMessageItem(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=4000)


class CompanyRagChatRequest(BaseModel):
    messages: list[RagChatMessageItem] = Field(default_factory=list, max_length=30)
