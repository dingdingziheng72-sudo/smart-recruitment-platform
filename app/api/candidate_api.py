from fastapi import APIRouter, Depends, UploadFile, File, Form

from app.schemas.candidate import (
    CandidateLogin,
    SendCode,
    Register,
    CodeLogin,
    ForgotPassword,
    CandidateAvatarUpdate,
    CandidateBasicInfoUpdate,
    WorkHistoryCreate,
    WorkHistoryUpdate,
    ResumeSubItemBody,
    ResumeAttachmentRegister,
)


from app.service import candidate_service
from app.core.depends import get_current_user

user_router=APIRouter(
    tags=["用户账号密码登录"],

)
user_sms_code_router=APIRouter(
    tags=["用户发送验证码"],
)
jobseeker_register_router=APIRouter(
    tags=["求职者端注册"],
)
user_code_login_router=APIRouter(
    tags=["用户手机号验证码登录"],
)
user_code_forgot_password_router=APIRouter(
    tags=["用户忘记密码"],
)
candidate_profile_router=APIRouter(
    tags=["求职者个人信息"],
)
candidate_resume_baseinfo_router=APIRouter(
    tags=["求职者简历基本信息"],
)
@user_router.post("/login",summary="用户账号密码登录",description="用户账号密码登录")
async def login(request: CandidateLogin):
    """
    用户账号密码登录
    """
    return await candidate_service.login(request)

@user_sms_code_router.post("/send_code",summary="用户发送验证码",description="用户发送验证码")
async def send_code(request: SendCode):
    """
    用户发送验证码
    """
    return await candidate_service.send_code(request)

@jobseeker_register_router.post("/register",summary="求职者注册",description="求职者注册")
async def register(request: Register):
    """
    求职者注册
    """
    return await candidate_service.register(request)

@user_code_login_router.post("/code_login",summary="用户手机号验证码登录",description="用户验证码登录")
async def code_login(request: CodeLogin):
    """
    用户手机号验证码登录
    """
    return await candidate_service.code_login(request)

@user_code_forgot_password_router.patch("/forgot_password",summary="用户忘记密码",description="用户忘记密码")
async def forgot_password(request: ForgotPassword):
    """
    用户忘记密码
    """
    return await candidate_service.forgot_password(request)


@candidate_profile_router.get("/candidate/profile", summary="获取当前求职者信息")
async def get_candidate_profile(current_user: str = Depends(get_current_user)):
    """
    获取当前登录求职者信息，展示名优先使用绑定的钉钉昵称。
    """
    return await candidate_service.get_current_candidate_profile(current_user)


@candidate_profile_router.patch("/candidate/profile/avatar", summary="更新求职者头像")
async def update_candidate_avatar(request: CandidateAvatarUpdate, current_user: str = Depends(get_current_user)):
    """
    更新当前登录求职者头像地址。
    """
    return await candidate_service.update_candidate_avatar(current_user, request.avatar)


@candidate_profile_router.patch("/candidate/profile/basic", summary="更新求职者基本信息")
async def update_candidate_basic(request: CandidateBasicInfoUpdate, current_user: str = Depends(get_current_user)):
    """
    更新姓名、性别、年龄（job_seeker）及手机号（User）。
    """
    return await candidate_service.update_candidate_basic_info(current_user, request)


@candidate_profile_router.get("/candidate/realname/status", summary="获取实名认证状态")
async def get_realname_status(current_user: str = Depends(get_current_user)):
    return await candidate_service.get_realname_status(current_user)


@candidate_profile_router.get("/candidate/resume/completeness", summary="简历完善度")
async def get_resume_completeness(current_user: str = Depends(get_current_user)):
    return await candidate_service.get_resume_completeness(current_user)


@candidate_profile_router.get("/candidate/resume/work_histories", summary="工作经历列表")
async def list_work_histories(current_user: str = Depends(get_current_user)):
    return await candidate_service.list_work_histories(current_user)


@candidate_profile_router.post("/candidate/resume/work_histories", summary="新增工作经历")
async def create_work_history(
    body: WorkHistoryCreate,
    current_user: str = Depends(get_current_user),
):
    return await candidate_service.create_work_history(current_user, body)


@candidate_profile_router.patch(
    "/candidate/resume/work_histories/{history_id}",
    summary="更新工作经历",
)
async def update_work_history(
    history_id: int,
    body: WorkHistoryUpdate,
    current_user: str = Depends(get_current_user),
):
    return await candidate_service.update_work_history(current_user, history_id, body)


@candidate_profile_router.delete(
    "/candidate/resume/work_histories/{history_id}",
    summary="删除工作经历",
)
async def delete_work_history(
    history_id: int,
    current_user: str = Depends(get_current_user),
):
    return await candidate_service.delete_work_history(current_user, history_id)


@candidate_profile_router.get("/candidate/resume/educations", summary="教育经历列表")
async def list_educations(current_user: str = Depends(get_current_user)):
    return await candidate_service.list_educations(current_user)


@candidate_profile_router.post("/candidate/resume/educations", summary="新增教育经历")
async def create_education(
    body: ResumeSubItemBody,
    current_user: str = Depends(get_current_user),
):
    return await candidate_service.create_education(current_user, body)


@candidate_profile_router.patch("/candidate/resume/educations/{item_id}", summary="更新教育经历")
async def update_education(
    item_id: int,
    body: ResumeSubItemBody,
    current_user: str = Depends(get_current_user),
):
    return await candidate_service.update_education(current_user, item_id, body)


@candidate_profile_router.delete("/candidate/resume/educations/{item_id}", summary="删除教育经历")
async def delete_education(
    item_id: int,
    current_user: str = Depends(get_current_user),
):
    return await candidate_service.delete_education(current_user, item_id)


@candidate_profile_router.get("/candidate/resume/project_histories", summary="项目经验列表")
async def list_project_histories(current_user: str = Depends(get_current_user)):
    return await candidate_service.list_project_histories(current_user)


@candidate_profile_router.post("/candidate/resume/project_histories", summary="新增项目经验")
async def create_project_history(
    body: ResumeSubItemBody,
    current_user: str = Depends(get_current_user),
):
    return await candidate_service.create_project_history(current_user, body)


@candidate_profile_router.patch(
    "/candidate/resume/project_histories/{item_id}",
    summary="更新项目经验",
)
async def update_project_history(
    item_id: int,
    body: ResumeSubItemBody,
    current_user: str = Depends(get_current_user),
):
    return await candidate_service.update_project_history(current_user, item_id, body)


@candidate_profile_router.delete(
    "/candidate/resume/project_histories/{item_id}",
    summary="删除项目经验",
)
async def delete_project_history(
    item_id: int,
    current_user: str = Depends(get_current_user),
):
    return await candidate_service.delete_project_history(current_user, item_id)


@candidate_profile_router.get("/candidate/resume/skills", summary="技能特长列表")
async def list_skills(current_user: str = Depends(get_current_user)):
    return await candidate_service.list_skills(current_user)


@candidate_profile_router.post("/candidate/resume/skills", summary="新增技能特长")
async def create_skill(
    body: ResumeSubItemBody,
    current_user: str = Depends(get_current_user),
):
    return await candidate_service.create_skill(current_user, body)


@candidate_profile_router.patch("/candidate/resume/skills/{item_id}", summary="更新技能特长")
async def update_skill(
    item_id: int,
    body: ResumeSubItemBody,
    current_user: str = Depends(get_current_user),
):
    return await candidate_service.update_skill(current_user, item_id, body)


@candidate_profile_router.delete("/candidate/resume/skills/{item_id}", summary="删除技能特长")
async def delete_skill(
    item_id: int,
    current_user: str = Depends(get_current_user),
):
    return await candidate_service.delete_skill(current_user, item_id)


@candidate_profile_router.get("/candidate/resume/attachments", summary="简历附件列表")
async def list_resume_attachments(current_user: str = Depends(get_current_user)):
    return await candidate_service.list_resume_attachments(current_user)


@candidate_profile_router.post("/candidate/resume/attachments", summary="登记简历附件")
async def register_resume_attachment(
    body: ResumeAttachmentRegister,
    current_user: str = Depends(get_current_user),
):
    """先将文件 POST /upload_file，再将返回的 access_url 传入此处保存。"""
    return await candidate_service.register_resume_attachment(current_user, body)


@candidate_profile_router.delete("/candidate/resume/attachments/{attachment_id}", summary="删除简历附件")
async def delete_resume_attachment(
    attachment_id: int,
    current_user: str = Depends(get_current_user),
):
    return await candidate_service.delete_resume_attachment(current_user, attachment_id)


@candidate_profile_router.post("/candidate/realname/submit", summary="提交实名认证")
async def submit_realname(
    real_name: str = Form(...),
    id_card_number: str = Form(...),
    id_card_front: UploadFile = File(...),
    id_card_back: UploadFile = File(...),
    selfie: UploadFile = File(...),
    current_user: str = Depends(get_current_user),
):
    return await candidate_service.submit_realname(
        user_id=current_user,
        real_name=real_name,
        id_card_number=id_card_number,
        id_card_front=await id_card_front.read(),
        id_card_back=await id_card_back.read(),
        selfie=await selfie.read(),
    )





