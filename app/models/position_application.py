from enum import Enum

from tortoise import fields, Model


class PositionApplicationStatusEnum(str, Enum):
    APPLIED = "applied"
    VIEWED = "viewed"
    INTERESTED = "interested"
    NOT_INTERESTED = "not_interested"
    INTERVIEW = "interview"
    OFFER = "offer"
    ACCEPTED = "accepted"


class PositionApplication(Model):
    """求职者向企业职位投递简历（附件）。"""

    id = fields.IntField(pk=True)
    company = fields.ForeignKeyField(
        "models.Company",
        related_name="position_applications",
        on_delete=fields.CASCADE,
    )
    position = fields.ForeignKeyField(
        "models.CompanyPosition",
        related_name="applications",
        on_delete=fields.CASCADE,
    )
    job_seeker = fields.ForeignKeyField(
        "models.JobSeeker",
        related_name="position_applications",
        on_delete=fields.CASCADE,
    )
    user = fields.ForeignKeyField(
        "models.User",
        related_name="job_applications",
        on_delete=fields.CASCADE,
        description="求职者 User",
    )
    resume_file = fields.ForeignKeyField(
        "models.ResumeFile",
        related_name="applications",
        on_delete=fields.SET_NULL,
        null=True,
    )
    resume_file_url = fields.CharField(max_length=512, default="", description="简历附件 URL 快照")
    resume_file_name = fields.CharField(max_length=255, default="", description="附件展示名")

    status = fields.CharEnumField(
        PositionApplicationStatusEnum,
        max_length=20,
        default=PositionApplicationStatusEnum.APPLIED,
    )
    company_remark = fields.CharField(max_length=500, null=True, blank=True, description="企业备注/反馈")

    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "position_application"
        table_description = "职位简历投递"
        unique_together = (("position_id", "job_seeker_id"),)
