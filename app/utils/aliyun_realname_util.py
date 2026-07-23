import base64
import datetime
import json
from typing import Any

import httpx

from app.config.setting import settings
from app.core.logging import logger
from app.utils.exceptions import RealNameException


class AliyunRealNameTool:
    """
    阿里云身份证 OCR 认证工具。
    """

    def __init__(self):
        self.app_code = (getattr(settings, "ALIYUN_REALNAME_APP_CODE", "") or "").strip()
        self.ocr_url = (
            getattr(settings, "ALIYUN_REALNAME_OCR_URL", "")
            or "https://dm-51.data.aliyun.com/rest/160601/ocr/ocr_idcard.json"
        )
        self.timeout_seconds = int(getattr(settings, "ALIYUN_REALNAME_TIMEOUT_SECONDS", 15))
        self.face_verify_app_code = (
            (getattr(settings, "ALIYUN_FACE_VERIFY_APP_CODE", "") or "").strip()
            or self.app_code
        )
        self.face_verify_url = (
            getattr(settings, "ALIYUN_FACE_VERIFY_URL", "")
            or "https://faceidcardb.shumaidata.com/getfaceidb_qfz"
        )
        self.face_verify_timeout_seconds = int(getattr(settings, "ALIYUN_FACE_VERIFY_TIMEOUT_SECONDS", 15))

    @staticmethod
    def _build_http_error_detail(exc: httpx.HTTPStatusError) -> str:
        request_id = exc.response.headers.get("x-ca-request-id", "")
        provider_msg = (exc.response.text or "").strip()
        detail = provider_msg or str(exc)
        if request_id:
            detail = f"{detail} (request_id={request_id})"
        return detail

    @staticmethod
    def _to_text(value: Any) -> str:
        if value is None:
            return ""
        if isinstance(value, str):
            return value.strip()
        if isinstance(value, dict):
            for key in ("words", "word", "text", "value", "content"):
                raw = value.get(key)
                if raw is not None:
                    return str(raw).strip()
        return str(value).strip()

    @staticmethod
    def _extract_field(raw_data: Any, candidates: list[str]) -> str:
        candidate_set = {item.lower() for item in candidates}
        if isinstance(raw_data, dict):
            for key, value in raw_data.items():
                if str(key).lower() in candidate_set and value is not None:
                    return AliyunRealNameTool._to_text(value)
            for value in raw_data.values():
                field = AliyunRealNameTool._extract_field(value, candidates)
                if field:
                    return field
        elif isinstance(raw_data, list):
            for item in raw_data:
                field = AliyunRealNameTool._extract_field(item, candidates)
                if field:
                    return field
        return ""

    @staticmethod
    def _parse_ocr_payload(resp_json: dict) -> dict:
        outputs = resp_json.get("outputs") or []
        if not outputs:
            return resp_json
        output_value = outputs[0].get("outputValue") or {}
        data_value = output_value.get("dataValue")
        if not data_value:
            return resp_json
        if isinstance(data_value, str):
            try:
                return json.loads(data_value)
            except Exception:
                return {"raw": data_value}
        if isinstance(data_value, dict):
            return data_value
        return resp_json

    async def _ocr_id_card(self, image_bytes: bytes, image_label: str = "身份证图片") -> dict:
        if not self.app_code:
            raise RealNameException(message="缺少阿里云实名认证配置：ALIYUN_REALNAME_APP_CODE")
        if not self.ocr_url:
            raise RealNameException(message="缺少阿里云实名认证配置：ALIYUN_REALNAME_OCR_URL")

        image_base64 = base64.b64encode(image_bytes).decode("utf-8")
        payload = {
            "inputs": [
                {
                    "image": {
                        "dataType": 50,
                        "dataValue": image_base64
                    }
                }
            ]
        }
        headers = {
            "Authorization": f"APPCODE {self.app_code}",
            "Content-Type": "application/json; charset=UTF-8",
        }
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            try:
                resp = await client.post(self.ocr_url, json=payload, headers=headers)
                resp.raise_for_status()
            except httpx.HTTPStatusError as e:
                detail = self._build_http_error_detail(e)
                raise RealNameException(message=f"阿里云OCR请求失败({image_label}): {detail}")
            except Exception as e:
                raise RealNameException(message=f"阿里云OCR请求失败({image_label}): {str(e)}")
        resp_json = resp.json()
        if resp_json.get("code") and str(resp_json.get("code")) != "200":
            raise RealNameException(message=f"阿里云OCR识别失败: {resp_json.get('msg') or resp_json.get('message')}")
        return self._parse_ocr_payload(resp_json)

    @staticmethod
    def _validate_expire_date(expire_date: str) -> bool:
        if not expire_date:
            return True
        normalized = expire_date.replace("-", "").replace(".", "").replace("/", "")
        if "长期" in normalized:
            return True
        if len(normalized) < 8 or not normalized[:8].isdigit():
            return True
        end = datetime.datetime.strptime(normalized[:8], "%Y%m%d").date()
        return end >= datetime.date.today()

    async def verify_realname(self, real_name: str, id_card_number: str, id_card_front: bytes, id_card_back: bytes) -> dict:
        front = await self._ocr_id_card(id_card_front, "身份证正面")
        back = {}
        back_ocr_warning = ""
        try:
            back = await self._ocr_id_card(id_card_back, "身份证反面")
        except RealNameException as e:
            # 反面 OCR 仅用于有效期校验，失败时不阻断实名认证主流程
            back_ocr_warning = e.message
            logger.warning(f"身份证反面OCR识别失败，跳过有效期校验: {back_ocr_warning}")

        ocr_name = self._extract_field(front, ["name", "姓名", "xm", "姓名信息"])
        ocr_id = self._extract_field(
            front,
            [
                "num",
                "id",
                "idno",
                "id_number",
                "idcard",
                "idcardno",
                "number",
                "公民身份号码",
                "身份证号",
                "身份证号码",
                "证件号",
            ],
        )
        expire_date = self._extract_field(back, ["end_date", "valid_date", "截止日期", "有效期限"])
        normalized_name = real_name.strip()
        normalized_ocr_name = ocr_name.strip()
        normalized_id = id_card_number.strip().upper()
        normalized_ocr_id = ocr_id.replace(" ", "").upper()

        if not normalized_ocr_name:
            raise RealNameException(message="实名认证失败：未识别到身份证姓名，请上传清晰的身份证正面照片")
        if not normalized_ocr_id:
            raise RealNameException(message="实名认证失败：未识别到身份证号，请上传清晰的身份证正面照片")
        if normalized_ocr_name != normalized_name:
            raise RealNameException(message="实名认证失败：姓名与身份证正面识别结果不一致")
        if normalized_ocr_id != normalized_id:
            raise RealNameException(message="实名认证失败：身份证号与身份证正面识别结果不一致")
        if not self._validate_expire_date(expire_date):
            raise RealNameException(message="实名认证失败：身份证已过期")

        return {
            "ocr_name": ocr_name,
            "ocr_id_card": ocr_id,
            "expire_date": expire_date,
            "back_ocr_warning": back_ocr_warning,
        }

    async def verify_face_with_idcard(self, real_name: str, id_card_number: str, selfie: bytes) -> dict:
        if not self.face_verify_app_code:
            raise RealNameException(message="缺少人证比对配置：ALIYUN_FACE_VERIFY_APP_CODE")
        if not self.face_verify_url:
            raise RealNameException(message="缺少人证比对配置：ALIYUN_FACE_VERIFY_URL")

        image_b64 = base64.b64encode(selfie).decode("utf-8")
        headers = {
            "Authorization": f"APPCODE {self.face_verify_app_code}",
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        }
        payload = {
            "name": real_name,
            "idcard": id_card_number,
            "image": image_b64,
            "url": "",
        }
        async with httpx.AsyncClient(timeout=self.face_verify_timeout_seconds) as client:
            try:
                resp = await client.post(self.face_verify_url, data=payload, headers=headers)
                resp.raise_for_status()
            except httpx.HTTPStatusError as e:
                detail = self._build_http_error_detail(e)
                raise RealNameException(message=f"人证比对请求失败: {detail}")
            except Exception as e:
                raise RealNameException(message=f"人证比对请求失败: {str(e)}")
        resp_json = resp.json()
        if not resp_json.get("success") or int(resp_json.get("code", 0)) != 200:
            raise RealNameException(message=f"人证比对失败: {resp_json.get('msg') or '服务异常'}")

        data = resp_json.get("data") or {}
        return {
            "provider_code": int(resp_json.get("code", 0)),
            "provider_msg": resp_json.get("msg") or "",
            "score": float(data.get("score") or 0),
            "incorrect": int(data.get("incorrect") or 0),
            "order_no": data.get("order_no") or "",
            "result_msg": data.get("msg") or "",
            "sex": data.get("sex") or "",
            "birthday": data.get("birthday") or "",
            "address": data.get("address") or "",
        }
