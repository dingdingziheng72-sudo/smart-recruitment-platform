from app.models import CandidateResume, JobSeeker, User


async def sync_candidate_resume_phone(user: User, job_seeker: JobSeeker) -> None:
    """
    将主表 User.phone 同步到 CandidateResume.phone（简历侧仅存副本，权威数据在 User）。
    """
    resume = await CandidateResume.filter(job_seeker_id=job_seeker.id).first()
    phone = user.phone or ""
    if not resume:
        await CandidateResume.create(job_seeker=job_seeker, phone=phone)
        return
    if resume.phone != phone:
        resume.phone = phone
        await resume.save(update_fields=["phone"])


async def ensure_job_seeker(user: User) -> JobSeeker | None:
    """
    确保求职者在 job_seeker 表中存在关联记录，并同步 CandidateResume.phone <- User.phone。
    非求职者账号返回 None。
    """
    if user.user_type != 0:
        return None
    job_seeker = await JobSeeker.get_or_none(user_id=user.id)
    if not job_seeker:
        job_seeker = await JobSeeker.create(user=user)
    await sync_candidate_resume_phone(user, job_seeker)
    return job_seeker
