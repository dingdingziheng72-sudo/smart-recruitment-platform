from enum import Enum

from tortoise import fields, Model


class CompanyPositionStatusEnum(str, Enum):
    DRAFT = "draft"
    ACTIVE = "active"
    PAUSED = "paused"
    CLOSED = "closed"


class CompanyPosition(Model):
    """企业招聘职位（关联已认证企业 Company）。"""

    id = fields.IntField(pk=True)
    company = fields.ForeignKeyField(
        "models.Company",
        related_name="positions",
        on_delete=fields.CASCADE,
    )
    publisher = fields.ForeignKeyField(
        "models.User",
        related_name="published_positions",
        on_delete=fields.SET_NULL,
        null=True,
        description="发布人",
    )

    title = fields.CharField(max_length=128, description="职位名称")
    department = fields.CharField(max_length=64, default="", description="部门")
    city = fields.CharField(max_length=32, default="", description="城市")
    district = fields.CharField(max_length=64, default="", description="区县")

    salary_min = fields.IntField(default=0, description="最低薪资(K)")
    salary_max = fields.IntField(default=0, description="最高薪资(K)")
    salary_month = fields.IntField(default=12, description="月薪数")

    experience = fields.CharField(max_length=32, default="", description="经验要求")
    education = fields.CharField(max_length=32, default="", description="学历要求")
    gender = fields.CharField(max_length=16, default="不限", description="性别要求")
    headcount = fields.IntField(default=1, description="招聘人数")

    tags = fields.TextField(null=True, description="职位标签 JSON 数组")
    description = fields.TextField(default="", description="职位描述")
    requirements = fields.TextField(default="", description="任职要求")

    status = fields.CharEnumField(
        CompanyPositionStatusEnum,
        max_length=16,
        default=CompanyPositionStatusEnum.ACTIVE,
    )
    view_count = fields.IntField(default=0)
    communicate_count = fields.IntField(default=0)
    resume_count = fields.IntField(default=0)

    published_at = fields.DatetimeField(null=True)
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)
    is_deleted = fields.BooleanField(default=False)

    class Meta:
        table = "enterprise_company_position"
        table_description = "企业招聘职位"
