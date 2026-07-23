"""意图识别：规则优先，歧义时用 LLM 兜底。"""

from __future__ import annotations

import re

from app.agents.llm_client import chat_completion_text
from app.schemas.candidate_assistant import AssistantMessageItem

INTENT_RESUME_ENRICH = "resume_enrich"
INTENT_JOB_RECOMMEND = "job_recommend"
INTENT_SELF_INTRO = "self_intro"
INTENT_GENERAL = "general"

AGENT_LABELS = {
    INTENT_RESUME_ENRICH: "简历优化助手",
    INTENT_JOB_RECOMMEND: "岗位推荐助手",
    INTENT_SELF_INTRO: "自我介绍助手",
    INTENT_GENERAL: "求职助手",
}

_RESUME_PATTERNS = [
    r"简历", r"工作经历", r"教育经历", r"项目经验", r"技能", r"完善", r"优化",
    r"润色", r"补充", r"扩写", r"描述", r"写经历", r"写项目",
]
_JOB_PATTERNS = [
    r"推荐.{0,6}岗", r"岗位推荐", r"推荐职位", r"找工作", r"职位推荐", r"适合.{0,4}岗",
    r"匹配岗位", r"投递建议", r"什么工作", r"哪些公司",
]
_INTRO_PATTERNS = [
    r"自我介绍", r"自我评价", r"个人介绍", r"自述", r"开场白", r"介绍自己",
]


def _score_patterns(text: str, patterns: list[str]) -> int:
    return sum(1 for p in patterns if re.search(p, text, re.I))


def rule_detect_intent(user_text: str) -> str | None:
    t = (user_text or "").strip()
    if not t:
        return INTENT_GENERAL
    scores = {
        INTENT_RESUME_ENRICH: _score_patterns(t, _RESUME_PATTERNS),
        INTENT_JOB_RECOMMEND: _score_patterns(t, _JOB_PATTERNS),
        INTENT_SELF_INTRO: _score_patterns(t, _INTRO_PATTERNS),
    }
    best = max(scores, key=scores.get)
    best_score = scores[best]
    if best_score == 0:
        return None
    second = sorted(scores.values(), reverse=True)[1]
    if best_score >= 2 or (best_score >= 1 and second == 0):
        return best
    return None


async def llm_detect_intent(user_text: str) -> str:
    system = """你是意图分类器。根据用户最后一句话，只输出以下之一（不要解释）：
resume_enrich — 完善/生成/优化简历各模块内容
job_recommend — 推荐匹配的招聘岗位
self_intro — 生成自我介绍或自我评价
general — 其他求职咨询"""
    raw = await chat_completion_text(system_prompt=system, user_prompt=user_text[:500])
    token = (raw or "").strip().lower().split()[0] if raw else ""
    for intent in (
        INTENT_RESUME_ENRICH,
        INTENT_JOB_RECOMMEND,
        INTENT_SELF_INTRO,
        INTENT_GENERAL,
    ):
        if intent in token:
            return intent
    return INTENT_GENERAL


async def detect_intent(
    messages: list[AssistantMessageItem],
    *,
    intent_hint: str | None = None,
) -> str:
    if intent_hint:
        hint = intent_hint.strip().lower()
        if hint in AGENT_LABELS:
            return hint

    last_user = ""
    for m in reversed(messages):
        if m.role == "user":
            last_user = m.content
            break

    ruled = rule_detect_intent(last_user)
    if ruled:
        return ruled
    if len(last_user) >= 4:
        return await llm_detect_intent(last_user)
    return INTENT_GENERAL
