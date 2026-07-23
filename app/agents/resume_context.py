"""加载求职者简历快照，供 MCP 工具与智能体使用。"""

from __future__ import annotations

import json
from typing import Any

from app.models import (
    User,
    JobSeeker,
    CandidateResume,
    WorkHistory,
    Education,
    ProjectHistory,
    Skill,
)
from app.service.job_seeker_service import ensure_job_seeker
from app.utils.exceptions import RegisterException


def _sex_label(sex: int | None) -> str:
    return {1: "男", 2: "女"}.get(int(sex or 0), "未知")


async def load_resume_snapshot(user_id: str) -> dict[str, Any]:
    uid = (user_id or "").strip()
    if not uid.isdigit():
        raise RegisterException(message="token错误")
    user = await User.get_or_none(id=int(uid), user_type=0)
    if not user:
        raise RegisterException(message="用户不存在")
    job_seeker = await ensure_job_seeker(user)
    if not job_seeker:
        raise RegisterException(message="当前账号不是求职者")

    resume = await CandidateResume.filter(job_seeker_id=job_seeker.id).first()
    resume_id = resume.id if resume else None

    async def _desc_list(model_cls: type) -> list[dict[str, Any]]:
        if not resume_id:
            return []
        rows = await model_cls.filter(candidate_resume_id=resume_id).order_by("id")
        return [{"id": r.id, "description": (r.description or "").strip()} for r in rows]

    return {
        "basic": {
            "display_name": (user.username or "").strip() or (job_seeker.real_name or "").strip(),
            "real_name": (job_seeker.real_name or "").strip(),
            "sex": _sex_label(job_seeker.sex),
            "age": job_seeker.age,
            "phone": (user.phone or "").strip(),
            "avatar": (user.avatar or "").strip(),
        },
        "job_intention": {
            "max_education": (resume.max_education or "").strip() if resume else "",
            "expected_position": (resume.expected_position or "").strip() if resume else "",
            "expected_city": (resume.expected_city or "").strip() if resume else "",
            "expected_salary": (resume.expected_salary or "").strip() if resume else "",
        },
        "work_histories": await _desc_list(WorkHistory),
        "educations": await _desc_list(Education),
        "project_histories": await _desc_list(ProjectHistory),
        "skills": await _desc_list(Skill),
    }


def resume_snapshot_to_text(snapshot: dict[str, Any]) -> str:
    """便于写入 LLM prompt 的文本摘要。"""
    return json.dumps(snapshot, ensure_ascii=False, indent=2)
