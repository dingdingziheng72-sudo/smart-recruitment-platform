from tortoise import fields, Model


class User(Model):
    """
    三端用户模型
    """
    STATUS_CHOICES = [(0,"禁用"),(1,"启用")]
    USER_TYPE_CHOICES = [(0,"求职者"),(1,"企业"),(2,"管理员")]
    id = fields.IntField(pk=True)
    username = fields.CharField(max_length=20,min_length=6,verbose_name="用户名",blank=True,null=True)
    avatar = fields.CharField(max_length=255,verbose_name="头像",null=True,blank=True)
    email = fields.CharField(max_length=255,verbose_name="邮箱",null=True,blank=True)
    # bcrypt 哈希通常为 60 字符，预留更大长度避免后续算法升级受限
    password = fields.CharField(max_length=128, min_length=6, verbose_name="密码")
    phone = fields.CharField(max_length=11,verbose_name="手机号",unique=True)
    status = fields.IntField(choices=STATUS_CHOICES,default=1,verbose_name="状态")
    is_delete = fields.BooleanField(default=False,verbose_name="是否删除")
    user_type = fields.IntField(choices=USER_TYPE_CHOICES,verbose_name="用户类型")
    class Meta:
        table = "all_user"
    def __str__(self):
        return self.username+"--"+self.phone
class JobSeeker(Model):
    id = fields.IntField(pk=True)
    SEX_CHOICES = [(1, "男"), (2, "女"), (3, "未知")]
    real_name = fields.CharField(max_length=20,verbose_name="真实姓名",null=True,blank=True)
    sex = fields.IntField(choices=SEX_CHOICES,default=3,verbose_name="性别")
    age = fields.IntField(verbose_name="年龄",null=True,blank=True)
    is_verified = fields.BooleanField(default=False,verbose_name="是否实名认证")
    id_card=fields.CharField(max_length=18,verbose_name="身份证号",null=True,blank=True)
    verified_at = fields.DatetimeField(verbose_name="实名认证时间",null=True,blank=True)
    user= fields.OneToOneField("models.User",related_name="job_seeker",on_delete=fields.CASCADE)
    class Meta:
        table = "job_seeker"