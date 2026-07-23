from enum import Enum

from tortoise import fields, Model


class CompanyCertificationStatusEnum(str, Enum):
    """企业认证状态（含 OCR 与人工审核）"""

    NOT_SUBMITTED = "not_submitted"
    PENDING = "pending"  # 已提交，待 OCR 队列处理
    MANUAL_PENDING = "manual_pending"  # OCR 与填报信息一致，待管理员点击通过
    APPROVED = "approved"
    REJECTED = "rejected"


class Company(Model):
    """
    企业工商基本信息（认证第一步）。
    关联 User 主表（all_user），业务上仅 user_type=1（企业）应创建本表记录。
    联系人、资质材料见 CompanyQualification。
    """

    id = fields.IntField(pk=True)
    user = fields.OneToOneField(
        "models.User",
        related_name="company_profile",
        on_delete=fields.CASCADE,
        description="企业账号",
    )

    company_name = fields.CharField(max_length=128, default="", description="企业名称")
    unified_social_credit_code = fields.CharField(
        max_length=18, default="", description="统一社会信用代码"
    )
    legal_person = fields.CharField(max_length=64, default="", description="法人代表")
    registered_capital = fields.CharField(max_length=64, default="", description="注册资本")
    establishment_date = fields.DateField(null=True, description="成立日期")
    registration_status = fields.CharField(
        max_length=32, default="存续", description="登记状态"
    )
    industry = fields.CharField(max_length=64, default="", description="所属行业")
    company_size = fields.CharField(max_length=32, default="", description="公司规模")
    financing_stage = fields.CharField(
        max_length=32, null=True, blank=True, description="融资阶段（可选）"
    )
    headquarters = fields.CharField(max_length=255, default="", description="总部地址")
    business_scope = fields.TextField(default="", description="经营范围")
    website = fields.CharField(
        max_length=255, null=True, blank=True, description="官网（可选）"
    )

    certification_status = fields.CharEnumField(
        CompanyCertificationStatusEnum,
        max_length=20,
        default=CompanyCertificationStatusEnum.NOT_SUBMITTED,
        description="认证审核状态",
    )
    reject_reason = fields.CharField(
        max_length=500, null=True, blank=True, description="审核拒绝原因"
    )
    submitted_at = fields.DatetimeField(null=True, blank=True, description="提交审核时间")
    reviewed_at = fields.DatetimeField(null=True, blank=True, description="审核完成时间")
    ocr_verification_passed = fields.BooleanField(
        default=False, description="营业执照 OCR 自动比对是否通过（人工驳回不修改此字段）"
    )
    ocr_raw_text = fields.TextField(null=True, description="最近一次营业执照 OCR 全文")
    ocr_compare_detail = fields.TextField(
        null=True, description="OCR 比对明细 JSON（填报值/识别值/是否通过）"
    )

    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "enterprise_company"
        table_description = "企业工商信息（关联 User 企业类型 user_type=1）"

    def __str__(self) -> str:
        return f"{self.company_name or '(未命名)'}#{self.id}"


class CompanyQualification(Model):
    """
    企业资质材料与联系信息（认证第二步，对齐 boss-company-ui）。
    关联 User 主表；联系电话、联系邮箱需在业务保存后调用 sync_contact_to_user()
    同步至 User.phone、User.email。
    """

    id = fields.IntField(pk=True)
    user = fields.OneToOneField(
        "models.User",
        related_name="company_qualification",
        on_delete=fields.CASCADE,
        description="企业账号",
    )

    contact_name = fields.CharField(max_length=64, default="", description="联系人姓名")
    contact_phone = fields.CharField(max_length=11, default="", description="联系电话")
    contact_email = fields.CharField(max_length=255, default="", description="联系邮箱")

    business_license_url = fields.CharField(
        max_length=512, null=True, blank=True, description="营业执照"
    )
    id_card_front_url = fields.CharField(
        max_length=512, null=True, blank=True, description="法人身份证正面"
    )
    id_card_back_url = fields.CharField(
        max_length=512, null=True, blank=True, description="法人身份证反面"
    )
    organization_code_url = fields.CharField(
        max_length=512, null=True, blank=True, description="组织机构代码证（可选）"
    )

    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "enterprise_company_qualification"
        table_description = "企业资质材料与联系人（关联 User）"

    def __str__(self) -> str:
        return f"CompanyQualification#{self.id}(user={self.user_id})"

    async def sync_contact_to_user(self) -> None:
        """将 contact_phone、contact_email 写入 User；联系电话同步为登录账号 username。"""
        u = await self.user
        phone = (self.contact_phone or "").strip()
        email = (self.contact_email or "").strip()
        u.phone = phone
        if phone:
            u.username = phone
        u.email = email if email else None
        await u.save(update_fields=["phone", "email", "username"])
