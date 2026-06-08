"""
初始化数据脚本
路径：backend/backend/management/commands/init_data.py
使用：python manage.py init_data
"""
import os
import pandas as pd
from django.core.management.base import BaseCommand
from django.db import transaction
from backend.models import User, Track, TrackPoint, Work, Rate

# ── 修改成你本地的 CSV 文件夹路径 ──
CSV_DIR = r'E:\Agricultural_machinery_project\单个地块轨迹数据-8个地块\csv'

FIELD_FILES = {
    '5': '5.csv', '6': '6.csv', '7': '7.csv', '8': '8.csv',
    '9': '9.csv', '12': '12.csv', '13': '13.csv', '14': '14.csv',
}


class Command(BaseCommand):
    help = '初始化系统：创建默认账号 + 导入8个地块CSV'

    def handle(self, *args, **options):
        self.stdout.write('=' * 50)
        self._create_users()
        self._import_fields()
        self.stdout.write(self.style.SUCCESS('=' * 50))
        self.stdout.write(self.style.SUCCESS('初始化完成！管理员：admin/admin123  用户：user/user123'))

    def _create_users(self):
        if not User.objects.filter(username='admin').exists():
            User.objects.create_superuser(username='admin', password='admin123',
                                          email='admin@fims.com', role='admin')
            self.stdout.write(self.style.SUCCESS('✓ 创建管理员 admin'))
        else:
            self.stdout.write('  管理员已存在，跳过')

        if not User.objects.filter(username='user').exists():
            User.objects.create_user(username='user', password='user123',
                                     email='user@fims.com', role='user')
            self.stdout.write(self.style.SUCCESS('✓ 创建用户 user'))
        else:
            self.stdout.write('  用户已存在，跳过')

    def _import_fields(self):
        for field_name, filename in FIELD_FILES.items():
            # 如果已存在同名地块则跳过
            if Track.objects.filter(field_name=field_name).exists():
                self.stdout.write(f'  地块 {field_name} 已存在，跳过')
                continue

            filepath = os.path.join(CSV_DIR, filename)
            if not os.path.exists(filepath):
                self.stdout.write(self.style.WARNING(f'  ⚠ 找不到：{filepath}，跳过'))
                continue

            self.stdout.write(f'  导入地块 {field_name}...')
            try:
                try:
                    df = pd.read_csv(filepath, encoding='gbk')
                except Exception:
                    df = pd.read_csv(filepath, encoding='utf-8')

                df = df.rename(columns={
                    '序列号': 'seq_no', 'GPS时间': 'gpstime',
                    '经度': 'lon', '纬度': 'lat',
                    '速度(km/h)': 'velocity', '航向': 'course',
                    '工作状态': 'workstatus', '幅宽(m)': 'width',
                    '深度(mm)': 'depth', '深度标准值': 'depthstandard',
                })

                avg_velocity = float(df['velocity'].mean()) if 'velocity' in df.columns else 0
                working_pts  = int(df['workstatus'].sum()) if 'workstatus' in df.columns else 0
                pass_rate    = working_pts / len(df) * 100 if len(df) > 0 else 0
                avg_depth    = float(df['depth'].mean()) if 'depth' in df.columns else 0

                with transaction.atomic():
                    track = Track.objects.create(
                        field_name=field_name,   # ← 保存原始编号 "5","6"...
                        totalpoints=len(df),
                        width=float(df['width'].mean()) if 'width' in df.columns else 0,
                    )

                    batch = []
                    for _, row in df.iterrows():
                        batch.append(TrackPoint(
                            trackid       = track,
                            lon           = float(row['lon']),
                            lat           = float(row['lat']),
                            x             = float(row.get('x', 0)),
                            y             = float(row.get('y', 0)),
                            velocity      = float(row.get('velocity', 0)),
                            course        = float(row.get('course', 0)),
                            workstatus    = int(bool(row.get('workstatus', False))),
                            width         = float(row.get('width', 0)),
                            depth         = int(row.get('depth', 0)),
                            depthstandard = int(row.get('depthstandard', 300)),
                        ))
                        if len(batch) >= 500:
                            TrackPoint.objects.bulk_create(batch)
                            batch = []
                    if batch:
                        TrackPoint.objects.bulk_create(batch)

                    Work.objects.create(
                        trackid=track, avgvelocity=avg_velocity,
                        worktime=0, workarea=0, worklength=0,
                    )
                    Rate.objects.create(
                        trackid=track, passrate=round(pass_rate, 2),
                        productionrate=0, timerate=0,
                    )

                self.stdout.write(self.style.SUCCESS(
                    f'  ✓ 地块{field_name} 完成，{len(df)}条，'
                    f'平均耕深{avg_depth:.0f}mm，作业率{pass_rate:.1f}%'
                ))
            except Exception as e:
                self.stdout.write(self.style.ERROR(f'  ✗ 地块{field_name} 失败：{e}'))