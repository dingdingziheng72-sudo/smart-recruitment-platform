"""企业与求职者 MongoDB 聊天。"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.core.mongodb import get_mongo_db, is_mongo_ready


def _db():
    if not is_mongo_ready():
        raise RegisterException(
            message="MongoDB 未连接成功，请检查账号密码并重启后端（.env 中 MONGODB_USER/MONGODB_PASSWORD）"
        )
    try:
        return get_mongo_db()
    except RuntimeError as e:
        raise RegisterException(message=str(e)) from e
from app.models import User, JobSeeker, Company, CompanyTeamMember, CompanyPosition
from app.schemas.chat import ChatSendBody
from app.service.company_team_service import CompanyTeamContext, _require_company_approved
from app.utils.exceptions import RegisterException, LoginException
from app.utils.response_util import success_response

SESSIONS = "chat_sessions"
MESSAGES = "chat_messages"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _session_id(company_id: int, candidate_user_id: int) -> str:
    return f"co{company_id}_ca{candidate_user_id}"


def _fmt_dt(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    return str(value)


def _ts_ms(value: Any) -> int:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return int(value.timestamp() * 1000)
    return 0


async def _candidate_display(user: User | None, js: JobSeeker | None) -> tuple[str, str]:
    if js and (js.real_name or "").strip():
        name = js.real_name.strip()
    elif user:
        name = (user.username or "").strip() or user.phone or "求职者"
    else:
        name = "求职者"
    avatar = (user.avatar if user else "") or ""
    return name, avatar


async def _company_user_display(user: User, membership: CompanyTeamMember | None) -> str:
    if membership and (membership.member_name or "").strip():
        return membership.member_name.strip()
    return (user.username or "").strip() or user.phone or "HR"


async def _resolve_company_for_user(company_user_id: int) -> tuple[Company, User]:
    user = await User.get_or_none(id=company_user_id, user_type=1)
    if not user:
        raise RegisterException(message="企业用户不存在")
    company = await Company.get_or_none(user_id=user.id)
    if company:
        return company, user
    membership = await CompanyTeamMember.get_or_none(user_id=user.id)
    if not membership:
        raise RegisterException(message="无法找到该 HR 所属企业")
    company = await Company.get_or_none(id=membership.company_id)
    if not company:
        raise RegisterException(message="企业不存在")
    return company, user


async def _ensure_session_doc(
    *,
    company_id: int,
    company_user_id: int,
    candidate_user_id: int,
    position_id: int | None = None,
) -> dict[str, Any]:
    db = _db()
    sid = _session_id(company_id, candidate_user_id)
    existing = await db[SESSIONS].find_one({"_id": sid})
    if existing:
        if position_id and not existing.get("position_id"):
            await db[SESSIONS].update_one(
                {"_id": sid},
                {"$set": {"position_id": position_id, "updated_at": _utcnow()}},
            )
        return await db[SESSIONS].find_one({"_id": sid}) or existing

    company = await Company.get_or_none(id=company_id)
    cand_user = await User.get_or_none(id=candidate_user_id, user_type=0)
    js = await JobSeeker.get_or_none(user_id=candidate_user_id) if cand_user else None
    hr_user = await User.get_or_none(id=company_user_id, user_type=1)
    membership = await CompanyTeamMember.get_or_none(company_id=company_id, user_id=company_user_id)

    cand_name, _ = await _candidate_display(cand_user, js)
    hr_name = await _company_user_display(hr_user, membership) if hr_user else "HR"
    company_name = (company.company_name if company else "") or ""

    now = _utcnow()
    doc = {
        "_id": sid,
        "company_id": company_id,
        "company_user_id": company_user_id,
        "candidate_user_id": candidate_user_id,
        "position_id": position_id,
        "company_name": company_name,
        "candidate_name": cand_name,
        "company_user_name": hr_name,
        "last_message": "",
        "last_message_at": now,
        "unread_company": 0,
        "unread_candidate": 0,
        "created_at": now,
        "updated_at": now,
    }
    await db[SESSIONS].insert_one(doc)
    return doc


def _session_to_company_item(doc: dict[str, Any]) -> dict[str, Any]:
    return {
        "sessionId": doc["_id"],
        "candidateUserId": doc.get("candidate_user_id"),
        "name": doc.get("candidate_name") or "求职者",
        "avatar": "",
        "lastMessage": doc.get("last_message") or "暂无消息",
        "time": _fmt_dt(doc.get("last_message_at")),
        "timestamp": _ts_ms(doc.get("last_message_at")),
        "unread": int(doc.get("unread_company") or 0),
        "position": "",
        "positionId": doc.get("position_id"),
        "companyName": doc.get("company_name") or "",
    }


def _session_to_candidate_item(doc: dict[str, Any], *, job_title: str = "") -> dict[str, Any]:
    return {
        "sessionId": doc["_id"],
        "hrId": doc.get("company_user_id"),
        "companyId": doc.get("company_id"),
        "hrName": doc.get("company_user_name") or "HR",
        "hrAvatar": "",
        "company": doc.get("company_name") or "",
        "position": "招聘负责人",
        "lastMessage": doc.get("last_message") or "暂无消息",
        "time": _ts_ms(doc.get("last_message_at")),
        "unread": int(doc.get("unread_candidate") or 0),
        "online": False,
        "jobId": doc.get("position_id"),
        "jobTitle": job_title,
    }


async def _message_item(msg: dict[str, Any], *, viewer: str) -> dict[str, Any]:
    sender_type = msg.get("sender_type") or ""
    is_self = (viewer == "company" and sender_type == "company") or (
        viewer == "candidate" and sender_type == "candidate"
    )
    return {
        "id": str(msg.get("_id", "")),
        "sessionId": msg.get("session_id"),
        "senderUserId": msg.get("sender_user_id"),
        "senderType": sender_type,
        "content": msg.get("content") or "",
        "createdAt": _fmt_dt(msg.get("created_at")),
        "timestamp": _ts_ms(msg.get("created_at")),
        "isSelf": is_self,
        "type": "sent" if is_self else "received",
    }


async def list_company_conversations(ctx: CompanyTeamContext, *, keyword: str = "") -> Any:
    _require_company_approved(ctx.company)
    db = _db()
    cursor = db[SESSIONS].find({"company_id": ctx.company.id}).sort("last_message_at", -1)
    items = []
    kw = (keyword or "").strip().lower()
    async for doc in cursor:
        item = _session_to_company_item(doc)
        if kw:
            blob = f"{item['name']} {item['lastMessage']}".lower()
            if kw not in blob:
                continue
        items.append(item)
    return success_response(data={"list": items}, message="ok")


async def list_candidate_conversations(current_user: str, *, keyword: str = "") -> Any:
    user = await User.get_or_none(id=int(current_user), user_type=0)
    if not user:
        raise LoginException(message="用户不存在")
    db = _db()
    cursor = db[SESSIONS].find({"candidate_user_id": user.id}).sort("last_message_at", -1)
    items = []
    kw = (keyword or "").strip().lower()
    async for doc in cursor:
        job_title = ""
        pid = doc.get("position_id")
        if pid:
            pos = await CompanyPosition.get_or_none(id=int(pid))
            if pos:
                job_title = pos.title or ""
        item = _session_to_candidate_item(doc, job_title=job_title)
        if kw:
            blob = f"{item['hrName']} {item['company']} {item['lastMessage']}".lower()
            if kw not in blob:
                continue
        items.append(item)
    return success_response(data={"list": items}, message="ok")


async def get_company_messages(ctx: CompanyTeamContext, candidate_user_id: int) -> Any:
    _require_company_approved(ctx.company)
    sid = _session_id(ctx.company.id, candidate_user_id)
    db = _db()
    session = await db[SESSIONS].find_one({"_id": sid})
    cand_user = await User.get_or_none(id=candidate_user_id, user_type=0)
    if not cand_user:
        raise RegisterException(message="求职者不存在")
    js = await JobSeeker.get_or_none(user_id=candidate_user_id)
    cand_name, cand_avatar = await _candidate_display(cand_user, js)

    peer = {
        "userId": candidate_user_id,
        "name": (session or {}).get("candidate_name") or cand_name,
        "avatar": cand_avatar,
        "position": "求职者",
    }
    messages = []
    if session:
        cursor = db[MESSAGES].find({"session_id": sid}).sort("created_at", 1).limit(200)
        async for msg in cursor:
            messages.append(await _message_item(msg, viewer="company"))
        await db[SESSIONS].update_one({"_id": sid}, {"$set": {"unread_company": 0}})

    return success_response(
        data={"sessionId": sid, "peer": peer, "messages": messages},
        message="ok",
    )


async def get_candidate_messages(current_user: str, company_user_id: int) -> Any:
    user = await User.get_or_none(id=int(current_user), user_type=0)
    if not user:
        raise LoginException(message="用户不存在")
    company, hr_user = await _resolve_company_for_user(company_user_id)
    sid = _session_id(company.id, user.id)
    db = _db()
    session = await db[SESSIONS].find_one({"_id": sid})
    membership = await CompanyTeamMember.get_or_none(company_id=company.id, user_id=hr_user.id)
    hr_name = await _company_user_display(hr_user, membership)

    job_title = ""
    salary_min = salary_max = salary_month = None
    position_id = (session or {}).get("position_id")
    if position_id:
        pos = await CompanyPosition.get_or_none(id=int(position_id))
        if pos:
            job_title = pos.title or ""
            salary_min, salary_max, salary_month = pos.salary_min, pos.salary_max, pos.salary_month

    peer = {
        "hrId": company_user_id,
        "hrName": (session or {}).get("company_user_name") or hr_name,
        "hrAvatar": hr_user.avatar or "",
        "companyId": company.id,
        "company": (session or {}).get("company_name") or company.company_name or "",
        "position": "招聘负责人",
        "jobId": position_id,
        "jobTitle": job_title,
        "salaryMin": salary_min,
        "salaryMax": salary_max,
        "salaryMonth": salary_month,
    }
    messages = []
    if session:
        cursor = db[MESSAGES].find({"session_id": sid}).sort("created_at", 1).limit(200)
        async for msg in cursor:
            messages.append(await _message_item(msg, viewer="candidate"))
        await db[SESSIONS].update_one({"_id": sid}, {"$set": {"unread_candidate": 0}})

    return success_response(
        data={"sessionId": sid, "peer": peer, "messages": messages},
        message="ok",
    )


async def _insert_message(
    *,
    session_id: str,
    sender_user_id: int,
    sender_type: str,
    content: str,
) -> dict[str, Any]:
    db = _db()
    now = _utcnow()
    msg = {
        "session_id": session_id,
        "sender_user_id": sender_user_id,
        "sender_type": sender_type,
        "content": content.strip(),
        "created_at": now,
    }
    result = await db[MESSAGES].insert_one(msg)
    msg["_id"] = result.inserted_id
    inc: dict[str, Any] = {
        "last_message": content.strip()[:500],
        "last_message_at": now,
        "updated_at": now,
    }
    update: dict[str, Any] = {"$set": inc}
    if sender_type == "company":
        update["$inc"] = {"unread_candidate": 1}
    else:
        update["$inc"] = {"unread_company": 1}
    await db[SESSIONS].update_one({"_id": session_id}, update)
    return msg


async def send_company_message(
    ctx: CompanyTeamContext,
    candidate_user_id: int,
    body: ChatSendBody,
) -> Any:
    _require_company_approved(ctx.company)
    cand = await User.get_or_none(id=candidate_user_id, user_type=0)
    if not cand:
        raise RegisterException(message="求职者不存在")
    await _ensure_session_doc(
        company_id=ctx.company.id,
        company_user_id=ctx.user.id,
        candidate_user_id=candidate_user_id,
        position_id=body.position_id,
    )
    sid = _session_id(ctx.company.id, candidate_user_id)
    msg = await _insert_message(
        session_id=sid,
        sender_user_id=ctx.user.id,
        sender_type="company",
        content=body.content,
    )
    item = await _message_item(msg, viewer="company")
    return success_response(data=item, message="发送成功")


async def send_candidate_message(
    current_user: str,
    company_user_id: int,
    body: ChatSendBody,
) -> Any:
    user = await User.get_or_none(id=int(current_user), user_type=0)
    if not user:
        raise LoginException(message="用户不存在")
    company, hr_user = await _resolve_company_for_user(company_user_id)
    await _ensure_session_doc(
        company_id=company.id,
        company_user_id=hr_user.id,
        candidate_user_id=user.id,
        position_id=body.position_id,
    )
    sid = _session_id(company.id, user.id)
    msg = await _insert_message(
        session_id=sid,
        sender_user_id=user.id,
        sender_type="candidate",
        content=body.content,
    )
    item = await _message_item(msg, viewer="candidate")
    return success_response(data=item, message="发送成功")
