"""
企业营业执照 OCR（本地 Ollama）与填报信息比对。
不匹配则标记 rejected（企业端展示原因 + OCR 识别明细）；用户「重新申请」后再删号。
"""

from __future__ import annotations

import asyncio
import base64
import json
import re
import unicodedata
from typing import Any

import httpx

from app.config.setting import settings
from app.core.company_cert_constants import COMPANY_CERT_OCR_QUEUE
from app.core.logging import logger
from app.models import Company, CompanyQualification
from app.models.company import CompanyCertificationStatusEnum
from app.service.company_service import save_company_ocr_for_manual_review

__all__ = [
    "COMPANY_CERT_OCR_QUEUE",
    "build_license_compare_detail",
    "process_company_certification_ocr",
]

_USCC_PATTERN = re.compile(r"[0-9A-HJ-NPQRTUWXY]{18}")
_CHINESE_RE = re.compile(r"[\u4e00-\u9fff]")


def _norm(s: str) -> str:
    if not s:
        return ""
    t = unicodedata.normalize("NFKC", str(s))
    return re.sub(r"\s+", "", t)


def _compact_uscc_chars(text: str) -> str:
    """去掉空格、标点，便于从 OCR 碎片中拼出 18 位信用代码。"""
    return re.sub(r"[^0-9A-HJ-NPQRTUWXY]", "", (text or "").upper())


def _extract_uscc(ocr_text: str) -> str | None:
    compact = _compact_uscc_chars(ocr_text)
    m = _USCC_PATTERN.search(compact)
    if m:
        return m.group(0)
    m = _USCC_PATTERN.search((ocr_text or "").upper())
    return m.group(0) if m else None


def _strip_company_suffix(name: str) -> str:
    n = _norm(name)
    for suf in ("有限责任公司", "股份有限公司", "有限公司"):
        if n.endswith(suf):
            return n[: -len(suf)]
    return n


def _subsequence_in(haystack: str, needle: str) -> bool:
    """OCR 漏字时：needle 各字符按顺序出现在 haystack 中即视为可能匹配。"""
    if not needle or not haystack:
        return False
    i = 0
    for ch in needle:
        j = haystack.find(ch, i)
        if j < 0:
            return False
        i = j + 1
    return True


def _ocr_contains_field(needle: str, ocr_n: str, *, min_subseq_len: int = 3) -> bool:
    n = _norm(needle)
    if not n:
        return True
    if n in ocr_n:
        return True
    if len(n) >= min_subseq_len and _subsequence_in(ocr_n, n):
        return True
    return False


def _extract_name_from_license(raw: str) -> str:
    text = unicodedata.normalize("NFKC", raw or "")
    patterns = [
        r"(?:名\s*称|企业名称|公司名称|名\s*称)[：:\s]*([^\n\r]{2,60})",
        r"名称\s*([^\n\r]{4,40})",
    ]
    for pat in patterns:
        m = re.search(pat, text)
        if m:
            seg = re.sub(r"\s+", "", m.group(1).strip())
            if len(seg) >= 4 and _CHINESE_RE.search(seg):
                return seg[:60]
    return ""


def _extract_legal_from_license(raw: str) -> str:
    text = unicodedata.normalize("NFKC", raw or "")
    m = re.search(
        r"(?:法定代表人|法人代表|负责人|法定代表)[：:\s]*([\u4e00-\u9fff·•]{2,12})",
        text,
    )
    if m:
        return re.sub(r"[^\u4e00-\u9fff]", "", m.group(1).strip())
    return ""


def _ocr_preview(raw: str, limit: int = 400) -> str:
    s = (raw or "").strip().replace("\r\n", "\n")
    if len(s) <= limit:
        return s
    return s[:limit] + "…"


def build_license_compare_detail(company: Company, ocr_text: str) -> dict[str, Any]:
    """生成 OCR 比对明细，供企业端/管理端展示。"""
    ocr_n = _norm(ocr_text)
    raw = (ocr_text or "").strip()
    uscc_db = (company.unified_social_credit_code or "").strip().upper()
    uscc_ocr = _extract_uscc(raw) or ""
    name_db = (company.company_name or "").strip()
    legal_db = (company.legal_person or "").strip()

    name_from_ocr = _extract_name_from_license(raw)
    legal_from_ocr = _extract_legal_from_license(raw)
    chinese_count = len(_CHINESE_RE.findall(raw))

    uscc_ok = bool(uscc_ocr) and _norm(uscc_ocr).upper() == _norm(uscc_db).upper()

    name_ok = _ocr_contains_field(name_db, ocr_n, min_subseq_len=6)
    if not name_ok and name_from_ocr:
        name_ok = _norm(name_db) == _norm(name_from_ocr) or _ocr_contains_field(
            name_from_ocr, _norm(name_db), min_subseq_len=4
        )
    if not name_ok and name_db:
        core_db = _strip_company_suffix(name_db)
        core_ocr = _strip_company_suffix(name_from_ocr) if name_from_ocr else ocr_n
        if len(core_db) >= 4:
            name_ok = core_db in core_ocr or _subsequence_in(core_ocr, core_db)

    legal_ok = _ocr_contains_field(legal_db, ocr_n, min_subseq_len=2)
    if not legal_ok and legal_from_ocr:
        legal_ok = _norm(legal_db) == _norm(legal_from_ocr)

    ocr_quality_hint = ""
    if len(raw) < 30:
        ocr_quality_hint = "OCR 几乎未返回文字，请上传更清晰、正向的营业执照照片（或更换 OCR 模型）。"
    elif chinese_count < 5:
        ocr_quality_hint = (
            f"OCR 中文过少（约 {chinese_count} 字），可能是模型未正确识别图片，"
            "请展开下方「识别全文」核对，或确认 ollama_ocr_model 支持中文证照。"
        )

    def _name_recognized_display() -> str:
        if uscc_ok and name_ok:
            return "（全文匹配）"
        parts = []
        if name_from_ocr:
            parts.append(f"字段提取: {name_from_ocr}")
        parts.append(f"全文片段: {_ocr_preview(raw, 120)}")
        return "；".join(parts) if parts else "（未在 OCR 全文中找到企业名称）"

    def _legal_recognized_display() -> str:
        if legal_ok:
            return "（全文匹配）"
        if legal_from_ocr:
            return f"字段提取: {legal_from_ocr}"
        return f"全文片段: {_ocr_preview(raw, 80)}"

    checks = [
        {
            "field": "统一社会信用代码",
            "submitted": uscc_db,
            "recognized": uscc_ocr or f"（未识别到18位；去标点拼接后仍无匹配。片段: {_compact_uscc_chars(raw)[:24]}…）",
            "passed": uscc_ok,
        },
        {
            "field": "企业名称",
            "submitted": name_db,
            "recognized": _name_recognized_display(),
            "passed": name_ok,
            "hint": "匹配：全文包含 / 从「名称」字段提取 / 去掉「有限公司」等后缀后比对",
        },
        {
            "field": "法人代表",
            "submitted": legal_db,
            "recognized": _legal_recognized_display(),
            "passed": legal_ok,
            "hint": "匹配：全文包含 / 从「法定代表人」字段提取",
        },
    ]

    issues: list[str] = []
    if ocr_quality_hint:
        issues.append(ocr_quality_hint)
    for c in checks:
        if not c["passed"]:
            issues.append(f"{c['field']}与营业执照识别结果不一致")

    return {
        "passed": uscc_ok and name_ok and legal_ok,
        "summary": "；".join(issues) if issues else "",
        "ocr_quality_hint": ocr_quality_hint,
        "submitted": {
            "company_name": name_db,
            "unified_social_credit_code": uscc_db,
            "legal_person": legal_db,
        },
        "recognized": {
            "unified_social_credit_code": uscc_ocr,
            "company_name_extracted": name_from_ocr,
            "legal_person_extracted": legal_from_ocr,
            "chinese_char_count": chinese_count,
            "raw_text": raw,
            "raw_text_length": len(raw),
        },
        "checks": checks,
    }


def _format_ocr_error(exc: BaseException) -> str:
    """部分异常 str() 为空（如超时/Cancelled），需拼出可读说明。"""
    name = type(exc).__name__
    msg = str(exc).strip()
    if isinstance(exc, httpx.HTTPStatusError):
        body = ""
        try:
            body = (exc.response.text or "")[:300]
        except Exception:
            pass
        status = exc.response.status_code
        hint = f"HTTP {status}"
        if status == 404:
            hint += "（模型未找到，请执行 ollama pull deepseek-ocr）"
        if body:
            return f"{hint}: {body}" if not msg else f"{msg} ({hint})"
        return msg or hint
    if isinstance(exc, httpx.ConnectError):
        return (
            msg
            or f"无法连接 Ollama（{settings.ollama_base_url}），请确认已执行 ollama serve"
        )
    if isinstance(exc, httpx.TimeoutException):
        return (
            msg
            or f"Ollama 请求超时（>{settings.ollama_ocr_timeout_seconds}s），"
            "首跑模型较慢可增大 ollama_ocr_timeout_seconds 或稍后重试"
        )
    if isinstance(exc, asyncio.CancelledError):
        return "OCR 后台任务被中断（可能因服务重启），请在管理端重新触发 OCR"
    return msg or f"{name}（无详细消息，请查看后端日志）"


def _build_ocr_engine_error_detail(reason: str, *, error_type: str = "") -> dict[str, Any]:
    return {
        "passed": False,
        "summary": reason,
        "ocr_quality_hint": (
            "请在本机确认：① 已执行 ollama serve；② 已拉取模型 "
            f"ollama pull {settings.ollama_ocr_model}；"
            f"③ 服务地址 {settings.ollama_base_url} 可访问。"
        ),
        "error_type": error_type,
        "checks": [],
    }


async def _download_image(url: str) -> bytes:
    async with httpx.AsyncClient(timeout=60.0, verify=True) as client:
        r = await client.get(url)
        r.raise_for_status()
        return r.content


def _parse_ollama_chat_content(data: dict[str, Any]) -> str:
    msg = data.get("message")
    content = ""
    if isinstance(msg, dict):
        content = msg.get("content") or ""
    if not content and isinstance(data.get("response"), str):
        content = data["response"]
    if isinstance(content, list):
        parts = []
        for p in content:
            if isinstance(p, dict) and p.get("type") == "text":
                parts.append(p.get("text", ""))
            elif isinstance(p, str):
                parts.append(p)
        content = "\n".join(parts)
    return str(content).strip()


async def _ollama_list_model_names(client: httpx.AsyncClient, base: str) -> list[str]:
    r = await client.get(f"{base}/api/tags", timeout=10.0)
    r.raise_for_status()
    models = r.json().get("models") or []
    names: list[str] = []
    for m in models:
        if isinstance(m, dict) and m.get("name"):
            names.append(str(m["name"]))
    return names


def _resolve_ollama_model(requested: str, available: list[str]) -> str:
    if not available:
        return requested
    if requested in available:
        return requested
    base = requested.split(":")[0]
    for name in available:
        if name == base or name.startswith(f"{base}:"):
            return name
    return requested


async def _ollama_ocr(image_bytes: bytes) -> str:
    """
    调用 Ollama Chat API 识别营业执照。
    deepseek-ocr 对提示词敏感，使用官方推荐句式。
    """
    base = settings.ollama_base_url.rstrip("/")
    b64 = base64.b64encode(image_bytes).decode("ascii")
    # 官方示例：图片 + Extract the text in the image.
    prompt = (
        "Extract the text in the image.\n"
        "Output all Chinese and digits from this Chinese business license, "
        "including unified social credit code, company name, and legal representative."
    )
    read_timeout = float(settings.ollama_ocr_timeout_seconds)
    timeout = httpx.Timeout(connect=15.0, read=read_timeout, write=60.0, pool=10.0)

    from app.core.ollama_http import ollama_async_client

    async with ollama_async_client(timeout=timeout) as client:
        try:
            available = await _ollama_list_model_names(client, base)
        except Exception as e:
            raise RuntimeError(_format_ocr_error(e)) from e

        model = _resolve_ollama_model(settings.ollama_ocr_model, available)
        if available and model not in available and not any(
            n.startswith(model.split(":")[0]) for n in available
        ):
            raise RuntimeError(
                f"Ollama 未安装模型 {settings.ollama_ocr_model}，"
                f"请执行: ollama pull deepseek-ocr（当前已有: {', '.join(available[:5])}）"
            )

        payload = {
            "model": model,
            "messages": [{"role": "user", "content": prompt, "images": [b64]}],
            "stream": False,
        }
        logger.info("Ollama OCR 请求 model=%s base=%s", model, base)
        r = await client.post(f"{base}/api/chat", json=payload)
        try:
            r.raise_for_status()
        except httpx.HTTPStatusError as e:
            raise RuntimeError(_format_ocr_error(e)) from e
        data = r.json()
        if data.get("error"):
            raise RuntimeError(str(data["error"]))

    content = _parse_ollama_chat_content(data)
    if not content:
        raise RuntimeError(
            "Ollama 返回为空，请确认 deepseek-ocr 版本 ≥0.13、图片清晰，或换用提示词重试"
        )
    return content


async def process_company_certification_ocr(company_id: int) -> None:
    company = await Company.get_or_none(id=company_id)
    if not company:
        logger.warning(f"OCR 任务：企业记录不存在 company_id={company_id}")
        return

    if company.certification_status != CompanyCertificationStatusEnum.PENDING:
        logger.info(f"OCR 任务跳过：company_id={company_id} 状态为 {company.certification_status}")
        return

    qual = await CompanyQualification.get_or_none(user_id=company.user_id)
    if not qual or not qual.business_license_url:
        detail = _build_ocr_engine_error_detail("未找到营业执照文件，无法 OCR")
        await save_company_ocr_for_manual_review(
            company, auto_passed=False, ocr_compare_detail=detail
        )
        return

    try:
        img = await _download_image(qual.business_license_url)
    except Exception as e:
        logger.exception(f"下载营业执照失败 company_id={company_id}: {e}")
        msg = f"营业执照图片下载失败：{e!s}"[:500]
        await save_company_ocr_for_manual_review(
            company,
            auto_passed=False,
            ocr_compare_detail=_build_ocr_engine_error_detail(msg),
        )
        return

    try:
        ocr_text = await _ollama_ocr(img)
    except asyncio.CancelledError:
        raise
    except Exception as e:
        err_msg = _format_ocr_error(e)
        reason = f"OCR 服务调用失败：{err_msg}"[:500]
        logger.exception("Ollama OCR 调用失败 company_id=%s: %s", company_id, reason)
        await save_company_ocr_for_manual_review(
            company,
            auto_passed=False,
            ocr_compare_detail=_build_ocr_engine_error_detail(
                reason, error_type=type(e).__name__
            ),
        )
        return

    detail = build_license_compare_detail(company, ocr_text)
    logger.info(
        "OCR 识别完成 company_id=%s 全文长度=%s 中文约=%s 信用代码=%s 名称提取=%s 法人提取=%s 通过=%s",
        company_id,
        detail["recognized"].get("raw_text_length"),
        detail["recognized"].get("chinese_char_count"),
        detail["recognized"].get("unified_social_credit_code"),
        detail["recognized"].get("company_name_extracted"),
        detail["recognized"].get("legal_person_extracted"),
        detail["passed"],
    )
    if len(ocr_text) <= 2000:
        logger.info("OCR 全文 company_id=%s:\n%s", company_id, ocr_text)
    else:
        logger.info("OCR 全文(前2000字) company_id=%s:\n%s", company_id, ocr_text[:2000])

    await save_company_ocr_for_manual_review(
        company,
        auto_passed=bool(detail["passed"]),
        ocr_raw_text=ocr_text,
        ocr_compare_detail=detail,
    )
    logger.info(
        "OCR 比对完成 company_id=%s auto_passed=%s",
        company_id,
        detail["passed"],
    )
