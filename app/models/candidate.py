from enum import Enum
from tortoise import fields, Model

class ThirdPartTypeEnum(str, Enum):
    DINGTALK = "dingtalk"
    WECHAT = "wechat"
    GITHUB = "github"
    QQ = "qq"
    WEIBO = "weibo"
    BAIDU = "baidu"
    ALIPAY = "alipay"


class RealNameStatusEnum(str, Enum):
    NOT_SUBMITTED = "not_submitted"
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class User(Model):
    """
    三端用户模型
    """

    USER_TYPE_CHOICES = [(0,"求职者"),(1,"企业"),(2,"管理员")]
    id = fields.IntField(pk=True)
    username = fields.CharField(max_length=20, min_length=3, description="用户名", blank=True, null=True)
    avatar = fields.CharField(max_length=255,description="头像",null=True,blank=True)
    email = fields.CharField(max_length=255,description="邮箱",null=True,blank=True)
    # 第三方自动创建账号场景下允许为空，设置密码后再走账号密码登录
    password = fields.CharField(max_length=128, description="密码", default="", null=True)
    phone = fields.CharField(max_length=11,description="手机号",unique=True)
    status = fields.BooleanField(default=1,description="是否启用")
    is_delete = fields.BooleanField(default=False,description="是否删除")
    user_type = fields.IntField(choices=USER_TYPE_CHOICES,description="用户类型")
    class Meta:
        table = "all_user"
    def __str__(self):
        return self.username+"--"+self.phone
class JobSeeker(Model):
    id = fields.IntField(pk=True)
    SEX_CHOICES = [(1, "男"), (2, "女"), (3, "未知")]
    real_name = fields.CharField(max_length=20,description="真实姓名",null=True,blank=True)
    sex = fields.IntField(choices=SEX_CHOICES,default=3,description="性别")
    age = fields.IntField(description="年龄",null=True,blank=True)
    is_verified = fields.BooleanField(default=False,description="是否实名认证")
    id_card=fields.CharField(max_length=18,description="身份证号",null=True,blank=True)
    verified_at = fields.DatetimeField(description="实名认证时间",null=True,blank=True)
    user= fields.OneToOneField("models.User",related_name="job_seeker",on_delete=fields.CASCADE)
    class Meta:
        table = "job_seeker"


class JobSeekerRealName(Model):
    id = fields.IntField(pk=True)
    job_seeker = fields.OneToOneField("models.JobSeeker", related_name="realname_auth", on_delete=fields.CASCADE)
    real_name = fields.CharField(max_length=20, description="真实姓名")
    id_card = fields.CharField(max_length=18, description="身份证号")
    status = fields.CharEnumField(
        RealNameStatusEnum,
        max_length=20,
        default=RealNameStatusEnum.PENDING,
        description="认证状态",
    )
    verified_at = fields.DatetimeField(description="认证通过时间", null=True, blank=True)
    retry_count = fields.IntField(default=0, description="重试次数")
    last_fail_reason = fields.CharField(max_length=255, null=True, blank=True, description="最近失败原因")
    last_failed_at = fields.DatetimeField(null=True, blank=True, description="最近失败时间")
    provider_score = fields.FloatField(default=0, description="供应商得分")
    created_at = fields.DatetimeField(auto_now_add=True)
    updated_at = fields.DatetimeField(auto_now=True)

    class Meta:
        table = "job_seeker_realname"
        table_description = "求职者实名认证信息"


class ThirdPart(Model):
    id = fields.IntField(pk=True)
    third_type = fields.CharEnumField(ThirdPartTypeEnum,description="第三方类型",max_length=20)
    union_id = fields.CharField(max_length=255)
    open_id = fields.CharField(max_length=255)
    mobile = fields.CharField(max_length=11)
    nickname = fields.CharField(max_length=255)
    avatar = fields.CharField(max_length=255)
    user = fields.ForeignKeyField("models.User",related_name="third_part",null=True)
    class Meta:
        table = "third_part"
        table_description = "第三方登录信息表"
        ordering = ["-id"]

class CandidateResume(Model):
    id = fields.IntField(pk=True)
    job_seeker = fields.ForeignKeyField(
        "models.JobSeeker", related_name="candidate_resume", on_delete=fields.CASCADE
    )
    # 与主账号 User.phone 保持一致，由 job_seeker_service.sync_candidate_resume_phone 写入，不以简历表单为准
    phone = fields.CharField(description="电话", max_length=20, blank=True, default="")
    email = fields.CharField(description="邮箱", max_length=20, blank=True, default="")
    max_education = fields.CharField(description="最高学历", max_length=64, blank=True, default="")
    expected_position = fields.CharField(description="期望职位", max_length=128, blank=True, default="")
    expected_city = fields.CharField(description="期望城市", max_length=64, blank=True, default="")
    expected_salary = fields.CharField(description="期望薪资", max_length=64, blank=True, default="")
class WorkHistory(Model):
    id = fields.IntField(pk=True)
    candidate_resume = fields.ForeignKeyField(
        "models.CandidateResume", related_name="work_histories", on_delete=fields.CASCADE
    )
    description = fields.TextField(description="工作经历描述",blank=True, default="")
class Education(Model):
    id = fields.IntField(pk=True)
    candidate_resume = fields.ForeignKeyField(
        "models.CandidateResume", related_name="educations", on_delete=fields.CASCADE
    )
    description = fields.TextField(description="教育经历描述", blank=True, default="")
class ProjectHistory(Model):
    id = fields.IntField(pk=True)
    candidate_resume = fields.ForeignKeyField(
        "models.CandidateResume", related_name="project_histories", on_delete=fields.CASCADE
    )
    description = fields.TextField(description="项目经验描述", blank=True, default="")
class Skill(Model):
    id = fields.IntField(pk=True)
    candidate_resume = fields.ForeignKeyField(
        "models.CandidateResume", related_name="skills", on_delete=fields.CASCADE
    )
    description = fields.TextField(description="技能特长描述", blank=True, default="")

class ResumeFile(Model):
    id = fields.IntField(pk=True)
    job_seeker = fields.ForeignKeyField(
        "models.JobSeeker", related_name="resume_files", on_delete=fields.CASCADE
    )
    file = fields.CharField(description="简历附件访问 URL", max_length=512, blank=True, default="")


















