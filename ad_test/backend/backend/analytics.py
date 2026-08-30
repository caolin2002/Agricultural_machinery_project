"""农机轨迹的模块一、模块二统计计算。"""

from dataclasses import asdict, dataclass
from datetime import datetime
from math import hypot


MAX_GAP_SECONDS = 10 * 60
SQUARE_METERS_PER_MU = 666.6666667


@dataclass(frozen=True)
class TrackMetrics:
    total_duration_h: float = 0.0
    work_duration_h: float = 0.0
    total_distance_km: float = 0.0
    work_area_mu: float = 0.0
    avg_work_speed_kmh: float = 0.0
    depth_pass_rate: float = 0.0
    productivity_mu_h: float = 0.0
    time_utilization: float = 0.0

    def rounded(self):
        return {key: round(value, 4) for key, value in asdict(self).items()}


def _value(point, name, default=None):
    if isinstance(point, dict):
        return point.get(name, default)
    return getattr(point, name, default)


def _as_bool(value):
    if isinstance(value, str):
        return value.strip().lower() in {"true", "1", "yes", "是"}
    return bool(value)


def _as_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _as_datetime(value):
    if value is None or isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value).replace("/", "-"))
    except (TypeError, ValueError):
        return None


def calculate_track_metrics(points, max_gap_seconds=MAX_GAP_SECONDS):
    """按 PDF 约定计算作业量和作业效率指标。

    超过 ``max_gap_seconds`` 的相邻点被视为关机停歇，不累计时间和
    该间隔产生的跳跃距离。作业面积只累计相邻且均为工作状态的轨迹段。
    """
    points = list(points)
    if not points:
        return TrackMetrics()

    total_seconds = 0.0
    work_seconds = 0.0
    total_distance_m = 0.0
    work_area_m2 = 0.0

    for current, following in zip(points, points[1:]):
        current_time = _as_datetime(_value(current, "gpstime"))
        following_time = _as_datetime(_value(following, "gpstime"))
        delta_seconds = None
        if current_time and following_time:
            delta_seconds = (following_time - current_time).total_seconds()
            if delta_seconds < 0 or delta_seconds > max_gap_seconds:
                continue

        distance_m = hypot(
            _as_float(_value(following, "x")) - _as_float(_value(current, "x")),
            _as_float(_value(following, "y")) - _as_float(_value(current, "y")),
        )
        total_distance_m += distance_m

        is_work_segment = (
            _as_bool(_value(current, "workstatus"))
            and _as_bool(_value(following, "workstatus"))
        )
        if is_work_segment:
            width = (
                _as_float(_value(current, "width"))
                + _as_float(_value(following, "width"))
            ) / 2
            work_area_m2 += distance_m * width

        if delta_seconds is not None:
            total_seconds += delta_seconds
            if is_work_segment:
                work_seconds += delta_seconds

    work_points = [p for p in points if _as_bool(_value(p, "workstatus"))]
    work_speeds = [_as_float(_value(p, "velocity")) for p in work_points]
    avg_work_speed = sum(work_speeds) / len(work_speeds) if work_speeds else 0.0

    depth_points = [
        p for p in points
        if _value(p, "depth") is not None and _value(p, "depthstandard") is not None
    ]
    qualified = sum(
        _as_float(_value(p, "depth")) > _as_float(_value(p, "depthstandard"))
        for p in depth_points
    )
    depth_pass_rate = qualified / len(depth_points) * 100 if depth_points else 0.0

    total_duration_h = total_seconds / 3600
    work_duration_h = work_seconds / 3600
    work_area_mu = work_area_m2 / SQUARE_METERS_PER_MU

    return TrackMetrics(
        total_duration_h=total_duration_h,
        work_duration_h=work_duration_h,
        total_distance_km=total_distance_m / 1000,
        work_area_mu=work_area_mu,
        avg_work_speed_kmh=avg_work_speed,
        depth_pass_rate=depth_pass_rate,
        productivity_mu_h=work_area_mu / total_duration_h if total_duration_h else 0.0,
        time_utilization=work_seconds / total_seconds * 100 if total_seconds else 0.0,
    )
