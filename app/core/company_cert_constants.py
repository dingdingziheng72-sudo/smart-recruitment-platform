"""企业认证 OCR 队列名（单独模块，避免 main 启动时加载 company_ocr_audit_service 全量依赖）。"""

COMPANY_CERT_OCR_QUEUE = "company_cert_ocr_queue"
