from pydantic import BaseModel, Field


class JobApplyRequest(BaseModel):
    resume_file_id: int = Field(..., description="求职者简历附件 ID（/candidate/resume/attachments）")


class ApplicationStatusUpdate(BaseModel):
    status: str = Field(..., description="applied|viewed|interested|not_interested|interview|offer|accepted")
    remark: str = Field("", max_length=500, description="企业备注")
