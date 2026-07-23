from fastapi import Depends, APIRouter, UploadFile, File

from app.core.depends import get_oss_tool
from app.utils.exceptions import FileException
from app.utils.oss_util import AliyunOSSTool
from app.utils.response_util import ApiResponse, success_response

file_router = APIRouter(
    tags=["文件上传"],
)
@file_router.post("/upload_file", summary="上传文件", response_model=ApiResponse)
async def upload_file(
        file: UploadFile = File(...,description="待上传文件"),
        oss_util: AliyunOSSTool = Depends(get_oss_tool)
        #让 FastAPI 在调用接口前，先执行 get_oss_tool()，把返回值注入给 oss_util
) -> ApiResponse:
    file_content = await file.read()
    if not file_content:
        raise FileException(message="文件内容为空")
    is_success, result_data = oss_util.upload_single_file(
        file_content=file_content,
        filename=file.filename,
        oss_path="boss/",
        unique_filename=True
    )
    #if not True
    if not is_success:
        raise FileException(message="上传失败",data=result_data)

    return success_response(data=result_data)
