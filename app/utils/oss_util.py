# oss_tool.py
from __future__ import annotations

import os
from datetime import timedelta
from typing import Any, List, Optional, Tuple
from uuid import uuid4

from app.config.setting import settings
from app.core.logging import logger


class AliyunOSSTool:
    """
    pip install oss2==2.19.1
    pip install python-multipart
    阿里云OSS工具类（基于oss2封装）
    封装OSS的文件上传、下载、删除、签名URL生成等核心操作
    """

    def __init__(
            self,
            access_key_id: Optional[str] = None,
            access_key_secret: Optional[str] = None,
            endpoint: Optional[str] = None,
            bucket_name: Optional[str] = None
    ):
        """
        初始化OSS工具类
        :param access_key_id: 阿里云AccessKey ID
        :param access_key_secret: 阿里云AccessKey Secret
        :param endpoint: OSS地域节点（如oss-cn-beijing.aliyuncs.com）
        :param bucket_name: OSS Bucket名称
        说明：若参数为None，则从环境变量中读取对应配置
        """
        # 1. 加载配置（优先传入参数，其次环境变量）
        self.access_key_id = access_key_id or settings.ALIYUN_OSS_ACCESS_KEY_ID
        self.access_key_secret = access_key_secret or settings.ALIYUN_OSS_ACCESS_KEY_SECRET
        self.endpoint = endpoint or settings.ALIYUN_OSS_ENDPOINT
        self.bucket_name = bucket_name or settings.ALIYUN_OSS_BUCKET_NAME

        # 2. 校验配置完整性
        self._check_config()

        # 3. 初始化 OSS（惰性 import oss2，避免 import app.utils.oss_util 时拖慢/卡死整个应用启动）
        import oss2

        self.auth = oss2.Auth(self.access_key_id, self.access_key_secret)
        self.bucket = oss2.Bucket(
            self.auth,
            self.endpoint,
            self.bucket_name,
            connect_timeout=30,
        )

    def _check_config(self) -> None:
        """校验配置是否完整，缺失则抛出异常"""
        logger.info("OSS配置校验开始")
        logger.info(f"AccessKey ID: {self.access_key_id}")
        logger.info(f"AccessKey Secret: {'*' * min(len(self.access_key_secret or ''), 8)}...")
        logger.info(f"Endpoint: {self.endpoint}")
        logger.info(f"Bucket Name: {self.bucket_name}")

        # 检查配置是否为空或占位符
        def is_valid_config(value: Optional[str]) -> bool:
            """检查配置值是否有效（非空且不是占位符）"""
            if not value:
                return False
            # 检查是否是占位符
            placeholder_values = ["<KEY>", "<SECRET>", "your-", "your_"]
            return not any(placeholder in str(value) for placeholder in placeholder_values)

        required_configs = {
            "AccessKey ID": self.access_key_id,
            "AccessKey Secret": self.access_key_secret,
            "Endpoint": self.endpoint,
            "Bucket Name": self.bucket_name
        }
        missing_configs = [name for name, value in required_configs.items() if not is_valid_config(value)]
        if missing_configs:
            raise ValueError(f"OSS配置缺失或无效：{', '.join(missing_configs)}，请检查.env.dev文件或环境变量")

    def _generate_unique_filename(self, filename: str, oss_path: str) -> str:
        """
        生成唯一的OSS文件路径（避免文件名重复覆盖）
        :param filename: 原始文件名
        :param oss_path: OSS存储目录
        :return: 唯一的oss_file_key（如uploads/abc123-test.jpg）
        """
        # 提取文件后缀
        file_suffix = os.path.splitext(filename)[1]
        # 生成UUID前缀（保证唯一性）
        uuid_prefix = str(uuid4())[:8]
        # 构造唯一文件名
        unique_filename = f"{uuid_prefix}-{os.path.splitext(filename)[0]}{file_suffix}"
        # 构造完整OSS文件路径
        return f"{oss_path.rstrip('/')}/{unique_filename}"

    def upload_single_file(self, file_content: bytes, filename: str, oss_path: str = "uploads/",
                           unique_filename: bool = True) -> Tuple[bool, dict]:
        """
        上传单个文件到OSS
        :param file_content: 文件字节内容
        :param filename: 原始文件名
        :param oss_path: OSS存储目录（默认uploads/）
        :param unique_filename: 是否生成唯一文件名（默认True，避免覆盖）
        :return: (上传是否成功, 结果数据字典)
        """
        from oss2.exceptions import OssError

        try:
            # 1. 构造OSS文件路径
            if unique_filename:
                oss_file_key = self._generate_unique_filename(filename, oss_path)
            else:
                oss_file_key = f"{oss_path.rstrip('/')}/{filename}"

            # 2. 调用oss2上传文件
            result = self.bucket.put_object(oss_file_key, file_content)

            # 3. 构造返回结果
            if result.status == 200:
                file_access_url = f"https://{self.bucket_name}.{self.endpoint}/{oss_file_key}"
                return True, {
                    "filename": filename,
                    "oss_file_key": oss_file_key,
                    "access_url": file_access_url,
                    "file_size": len(file_content),
                    "etag": result.etag
                }
            else:
                return False, {"error": f"OSS返回非200状态码：{result.status}"}
        except OssError as e:
            return False, {"error": f"OSS操作异常：{str(e)}", "status_code": e.status}
        except Exception as e:
            return False, {"error": f"文件上传失败：{str(e)}"}

    def upload_multiple_files(self, files_data: List[Tuple[bytes, str]], oss_path: str = "uploads/",
                              unique_filename: bool = True) -> List[dict]:
        """
        批量上传文件到OSS
        :param files_data: 文件数据列表，每个元素为(文件字节内容, 原始文件名)
        :param oss_path: OSS存储目录（默认uploads/）
        :param unique_filename: 是否生成唯一文件名（默认True）
        :return: 批量上传结果列表
        """
        upload_results = []
        for file_content, filename in files_data:
            success, result_data = self.upload_single_file(file_content, filename, oss_path, unique_filename)
            upload_results.append({
                "filename": filename,
                "status": "success" if success else "failed",
                "data": result_data
            })
        return upload_results

    def download_file(self, oss_file_key: str) -> Tuple[bool, Any, Optional[dict]]:
        """
        从OSS下载文件（返回文件流对象）
        :param oss_file_key: OSS文件完整路径（如uploads/abc123-test.jpg）
        :return: (下载是否成功, 文件流对象, 错误信息字典)
        """
        from oss2.exceptions import OssError

        try:
            # 1. 检查文件是否存在
            if not self.bucket.object_exists(oss_file_key):
                return False, None, {"error": f"文件 '{oss_file_key}' 不存在于OSS中"}

            # 2. 读取文件流（oss2流式返回，避免大文件内存溢出）
            file_object = self.bucket.get_object(oss_file_key)
            return True, file_object, None
        except OssError as e:
            return False, None, {"error": f"OSS操作异常：{str(e)}", "status_code": e.status}
        except Exception as e:
            return False, None, {"error": f"文件下载失败：{str(e)}"}

    def delete_file(self, oss_file_key: str) -> Tuple[bool, dict]:
        """
        从OSS删除指定文件
        :param oss_file_key: OSS文件完整路径
        :return: (删除是否成功, 结果数据字典)
        """
        from oss2.exceptions import OssError

        try:
            # 1. 检查文件是否存在
            if not self.bucket.object_exists(oss_file_key):
                return False, {"error": f"文件 '{oss_file_key}' 不存在于OSS中"}

            # 2. 调用oss2删除文件
            result = self.bucket.delete_object(oss_file_key)

            # 3. 验证删除结果
            if result.status == 204:
                return True, {"oss_file_key": oss_file_key, "message": "文件删除成功"}
            else:
                return False, {"error": f"OSS返回非204删除状态码：{result.status}"}
        except OssError as e:
            return False, {"error": f"OSS操作异常：{str(e)}", "status_code": e.status}
        except Exception as e:
            return False, {"error": f"文件删除失败：{str(e)}"}

    def generate_sign_url(self, oss_file_key: str, expire_seconds: int = 3600, method: str = "GET") -> Tuple[
        bool, Optional[str], dict]:
        """
        生成OSS文件临时签名URL（私有Bucket必备，用于临时访问/下载）
        :param oss_file_key: OSS文件完整路径
        :param expire_seconds: URL有效期（默认3600秒/1小时）
        :param method: 访问方法（GET：下载/访问，PUT：上传）
        :return: (生成是否成功, 签名URL, 结果数据字典)
        """
        import oss2
        from oss2.exceptions import OssError

        try:
            # 1. 检查文件是否存在（可选，根据业务需求决定是否开启）
            if not self.bucket.object_exists(oss_file_key):
                return False, None, {"error": f"文件 '{oss_file_key}' 不存在于OSS中"}

            # 2. 调用oss2生成签名URL
            sign_url = oss2.sign_url(
                self.auth,
                self.endpoint,
                self.bucket_name,
                oss_file_key,
                expire_seconds,
                method=method
            )
            return True, sign_url, {"expire_seconds": expire_seconds, "method": method}
        except OssError as e:
            return False, None, {"error": f"OSS操作异常：{str(e)}", "status_code": e.status}
        except Exception as e:
            return False, None, {"error": f"签名URL生成失败：{str(e)}"}