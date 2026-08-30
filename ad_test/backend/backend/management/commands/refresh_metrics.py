from pathlib import Path

import pandas as pd
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from backend.analytics import calculate_track_metrics
from backend.models import Track, TrackPoint
from backend.views import dataframe_records, normalize_track_dataframe, save_metrics


DEFAULT_DATA_DIR = Path(settings.BASE_DIR).parent.parent / '单个地块轨迹数据-8个地块' / 'csv'


class Command(BaseCommand):
    help = '从原始 CSV 回填 GPS 时间，并重新计算模块一、模块二全部指标'

    def add_arguments(self, parser):
        parser.add_argument('--data-dir', default=str(DEFAULT_DATA_DIR))

    def handle(self, *args, **options):
        data_dir = Path(options['data_dir'])
        if not data_dir.is_dir():
            raise CommandError(f'数据目录不存在：{data_dir}')

        refreshed = 0
        for track in Track.objects.all().order_by('trackid'):
            csv_path = data_dir / f'{track.field_name}.csv'
            if not csv_path.exists():
                self.stdout.write(self.style.WARNING(f'跳过地块 {track.field_name}：未找到 CSV'))
                continue
            try:
                df = pd.read_csv(csv_path, encoding='gb18030')
                df = normalize_track_dataframe(df)
                points = list(TrackPoint.objects.filter(trackid=track).order_by('id'))
                if len(points) != len(df):
                    self.stdout.write(self.style.WARNING(
                        f'跳过地块 {track.field_name}：数据库 {len(points)} 点，CSV {len(df)} 点'
                    ))
                    continue

                for point, gpstime in zip(points, df['gpstime']):
                    point.gpstime = gpstime
                metrics = calculate_track_metrics(dataframe_records(df))

                with transaction.atomic():
                    TrackPoint.objects.bulk_update(points, ['gpstime'], batch_size=500)
                    track.starttime = df['gpstime'].iloc[0]
                    track.endtime = df['gpstime'].iloc[-1]
                    track.width = float(df['width'].mean())
                    track.totalpoints = len(df)
                    track.save(update_fields=['starttime', 'endtime', 'width', 'totalpoints'])
                    save_metrics(track, metrics)
                refreshed += 1
                self.stdout.write(self.style.SUCCESS(f'已刷新地块 {track.field_name}'))
            except Exception as exc:
                self.stdout.write(self.style.ERROR(f'地块 {track.field_name} 刷新失败：{exc}'))

        self.stdout.write(self.style.SUCCESS(f'完成，共刷新 {refreshed} 个地块'))
