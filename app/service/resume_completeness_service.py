"""根据求职者「我的简历」各模块填写情况计算完善度（0–100）。"""

from __future__ import annotations

from app.models import (
    User,
    JobSeeker,
    CandidateResume,
    WorkHistory,
    Education,
    ProjectHistory,
    Skill,
    ResumeFile,
)


def _filled_str(value: str | None) -> bool:
    return bool((value or "").strip())


def _resume_status_label(rate: int) -> str:
    if rate >= 80:
        return "已完成"
    if rate >= 40:
        return "完善中"
    return "未完善"


async def compute_resume_completeness(
    user: User,
    job_seeker: JobSeeker | None,
    resume: CandidateResume | None,
) -> dict[str, int | str]:
    """
    权重合计 100，与「我的简历」页模块一致：
    头像、基本信息、求职期望、四类经历描述、简历附件。
    """
    score = 0

    if _filled_str(user.avatar):
        score += 8

    if job_seeker:
        if _filled_str(job_seeker.real_name):
            score += 8
        if job_seeker.sex in (1, 2):
            score += 5
        if job_seeker.age is not None and job_seeker.age > 0:
            score += 5
    if _filled_str(user.phone):
        score += 7

    resume_id = resume.id if resume else None
    if resume:
        if _filled_str(resume.max_education):
            score += 10
        if _filled_str(resume.expected_position):
            score += 12
        if _filled_str(resume.expected_city):
            score += 8
        if _filled_str(resume.expected_salary):
            score += 8

    if resume_id:

        async def _has_nonempty_desc(model_cls: type) -> bool:
            rows = await model_cls.filter(candidate_resume_id=resume_id).all()
            return any(_filled_str(getattr(r, "description", None)) for r in rows)

        if await _has_nonempty_desc(WorkHistory):
            score += 12
        if await _has_nonempty_desc(Education):
            score += 10
        if await _has_nonempty_desc(ProjectHistory):
            score += 7
        if await _has_nonempty_desc(Skill):
            score += 5

    if job_seeker:
        attach_exists = await ResumeFile.filter(job_seeker_id=job_seeker.id).exists()
        if attach_exists:
            score += 5

    rate = min(100, score)
    return {
        "resume_complete_rate": rate,
        "resume_status": _resume_status_label(rate),
    }
