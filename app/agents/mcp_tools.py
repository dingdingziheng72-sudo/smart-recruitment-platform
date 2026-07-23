"""
MCP 风格工具：供多智能体编排器调用（读简历、搜岗位等）。
"""

from __future__ import annotations

import json
from typing import Any

from tortoise.expressions import Q

from app.agents.resume_context import load_resume_snapshot, resume_snapshot_to_text
from app.models import Company, CompanyPosition
from app.models.company import CompanyCertificationStatusEnum
from app.models.company_position import CompanyPositionStatusEnum
from app.service.candidate_job_service import _job_card

# 工具元数据（可供后续对接标准 MCP Server）
MCP_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "get_resume_snapshot",
        "description": "获取当前求职者完整简历快照（基本信息、经历、技能、求职期望）",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "search_matching_jobs",
        "description": "根据技能特长与求职期望，从在招职位库检索匹配岗位",
        "parameters": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "返回条数，默认 8"},
            },
        },
    },
]


def _extract_keywords(snapshot: dict[str, Any]) -> str:
    parts: list[str] = []
    intention = snapshot.get("job_intention") or {}
    if intention.get("expected_position"):
        parts.append(intention["expected_position"])
    for sk in snapshot.get("skills") or []:
        d = (sk.get("description") or "").strip()
        if d:
            parts.append(d)
    for wh in snapshot.get("work_histories") or []:
        d = (wh.get("description") or "").strip()
        if d and len(d) <= 32:
            parts.append(d)
    return " ".join(parts[:8]).strip()


async def tool_get_resume_snapshot(user_id: str) -> dict[str, Any]:
    snap = await load_resume_snapshot(user_id)
    return {"snapshot": snap, "text": resume_snapshot_to_text(snap)}


async def tool_search_matching_jobs(
    user_id: str,
    *,
    limit: int = 8,
) -> dict[str, Any]:
    snap = await load_resume_snapshot(user_id)
    kw = _extract_keywords(snap) or "开发"
    limit = min(max(1, limit), 20)

    filters = Q(is_deleted=False, status=CompanyPositionStatusEnum.ACTIVE)
    filters &= Q(title__icontains=kw) | Q(department__icontains=kw) | Q(tags__icontains=kw)
    q = (
        CompanyPosition.filter(filters)
        .filter(company__certification_status=CompanyCertificationStatusEnum.APPROVED)
        .order_by("-published_at", "-id")
    )
    rows = await q.limit(limit * 3).prefetch_related("company")
    items: list[dict[str, Any]] = []
    for row in rows:
        company = row.company
        if not company:
            continue
        card = _job_card(row, company)
        card["matchReason"] = f"关键词匹配：{kw}"
        items.append(card)
        if len(items) >= limit:
            break

    if len(items) < limit:
        q2 = (
            CompanyPosition.filter(
                is_deleted=False,
                status=CompanyPositionStatusEnum.ACTIVE,
                company__certification_status=CompanyCertificationStatusEnum.APPROVED,
            )
            .order_by("-published_at", "-id")
        )
        extra = await q2.limit(limit).prefetch_related("company")
        seen = {i["id"] for i in items}
        for row in extra:
            if row.id in seen:
                continue
            if row.company:
                items.append(_job_card(row, row.company))
            if len(items) >= limit:
                break

    return {"keyword": kw, "jobs": items, "total": len(items)}


async def run_mcp_tool(user_id: str, tool_name: str, arguments: dict | None = None) -> Any:
    args = arguments or {}
    if tool_name == "get_resume_snapshot":
        return await tool_get_resume_snapshot(user_id)
    if tool_name == "search_matching_jobs":
        return await tool_search_matching_jobs(user_id, limit=int(args.get("limit") or 8))
    raise ValueError(f"未知 MCP 工具: {tool_name}")
