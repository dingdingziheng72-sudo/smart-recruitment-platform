from typing import Literal

from pydantic import BaseModel, Field

IntentHint = Literal[
    "resume_enrich",
    "job_recommend",
    "self_intro",
    "general",
]


class AssistantMessageItem(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=4000)


class AssistantChatRequest(BaseModel):
    messages: list[AssistantMessageItem] = Field(
        default_factory=list,
        max_length=40,
        description="多轮对话历史（不含 system），按时间顺序",
    )
    intent_hint: IntentHint | None = Field(
        default=None,
        description="可选：强制指定智能体（resume_enrich/job_recommend/self_intro/general）",
    )
