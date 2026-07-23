from tortoise import fields, Model


class CompanyTeamMember(Model):
    """
    企业团队成员：关联已认证企业（Company）与企业子账号（User, user_type=1）。
    认证主账号（Company.user）在首次访问团队列表时自动写入 is_owner=True 的超级管理员记录。
    """

    id = fields.IntField(pk=True)
    company = fields.ForeignKeyField(
        "models.Company",
        related_name="team_members",
        on_delete=fields.CASCADE,
        description="所属企业",
    )
    user = fields.OneToOneField(
        "models.User",
        related_name="company_team_membership",
        on_delete=fields.CASCADE,
        description="成员登录账号",
    )
    member_name = fields.CharField(max_length=64, default="", description="成员姓名")
    role = fields.CharField(max_length=32, default="招聘专员", description="团队角色")
    department = fields.CharField(max_length=64, default="", description="部门")
    is_owner = fields.BooleanField(default=False, description="是否企业认证主账号（超级管理员）")

    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "enterprise_company_team_member"
        table_description = "企业招聘团队成员"

    def __str__(self) -> str:
        return f"TeamMember#{self.id} company={self.company_id} user={self.user_id}"
