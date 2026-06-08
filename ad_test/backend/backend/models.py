from django.db import models
from django.contrib.auth.models import AbstractUser


class User(AbstractUser):
    ROLE_CHOICES = [('admin', '管理员'), ('user', '普通用户')]
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='user', verbose_name='角色')

    class Meta:
        verbose_name = '用户'
        verbose_name_plural = '用户'
        db_table = 'user'

    def __str__(self):
        return f"{self.username} ({self.get_role_display()})"


class Track(models.Model):
    trackid     = models.AutoField(primary_key=True, verbose_name='轨迹ID')
    field_name  = models.CharField(max_length=50, default='', verbose_name='地块名称')  # ← 新增：存原始编号如"5","6"
    starttime   = models.DateTimeField(null=True, blank=True, verbose_name='开始时间')
    endtime     = models.DateTimeField(null=True, blank=True, verbose_name='结束时间')
    width       = models.FloatField(default=0, verbose_name='幅宽')
    totalpoints = models.IntegerField(default=0, verbose_name='总点数')

    class Meta:
        verbose_name = '轨迹'
        verbose_name_plural = '轨迹'
        db_table = 'track'

    def __str__(self):
        return f"地块 {self.field_name or self.trackid}"


class TrackPoint(models.Model):
    trackid       = models.ForeignKey(Track, on_delete=models.CASCADE, db_column='trackid', verbose_name='所属轨迹')
    gpstime       = models.DateTimeField(null=True, blank=True, verbose_name='GPS时间')
    lon           = models.DecimalField(max_digits=10, decimal_places=6, verbose_name='经度')
    lat           = models.DecimalField(max_digits=10, decimal_places=6, verbose_name='纬度')
    x             = models.FloatField(default=0, verbose_name='X坐标')
    y             = models.FloatField(default=0, verbose_name='Y坐标')
    velocity      = models.FloatField(default=0, verbose_name='速度(km/h)')
    course        = models.FloatField(default=0, verbose_name='航向')
    workstatus    = models.SmallIntegerField(default=0, verbose_name='工作状态')
    width         = models.FloatField(default=0, verbose_name='幅宽(m)')
    depth         = models.IntegerField(default=0, verbose_name='深度(mm)')
    depthstandard = models.IntegerField(default=300, verbose_name='深度标准值')

    class Meta:
        verbose_name = '轨迹点'
        verbose_name_plural = '轨迹点'
        db_table = 'trackpoints'


class Work(models.Model):
    trackid     = models.OneToOneField(Track, on_delete=models.CASCADE, primary_key=True, db_column='trackid')
    worktime    = models.FloatField(default=0, verbose_name='作业时间(h)')
    workarea    = models.FloatField(default=0, verbose_name='作业面积(亩)')
    worklength  = models.FloatField(default=0, verbose_name='作业长度(m)')
    avgvelocity = models.FloatField(default=0, verbose_name='平均速度(km/h)')

    class Meta:
        db_table = 'work'


class Rate(models.Model):
    trackid        = models.OneToOneField(Track, on_delete=models.CASCADE, primary_key=True, db_column='trackid')
    passrate       = models.FloatField(default=0, verbose_name='合格率(%)')
    productionrate = models.FloatField(default=0, verbose_name='生产率')
    timerate       = models.FloatField(default=0, verbose_name='时间利用率(%)')

    class Meta:
        db_table = 'rate'