import json
import pandas as pd
from django.contrib.auth import authenticate, login, logout
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.db import transaction
from .models import User, Track, TrackPoint, Work, Rate
from .analytics import TrackMetrics, calculate_track_metrics


COLUMN_ALIASES = {
    '序列号': 'seq_no', 'GPS时间': 'gpstime', '经度': 'lon', '纬度': 'lat',
    '速度(km/h)': 'velocity', '航向': 'course', '工作状态': 'workstatus',
    '幅宽(m)': 'width', '深度(mm)': 'depth', '深度标准值': 'depthstandard',
}


def normalize_track_dataframe(df):
    df = df.rename(columns=COLUMN_ALIASES).copy()
    required = {'lon', 'lat', 'x', 'y', 'gpstime'}
    missing = sorted(required - set(df.columns))
    if missing:
        raise ValueError('文件缺少字段：' + '、'.join(missing))
    df['gpstime'] = pd.to_datetime(df['gpstime'], errors='coerce')
    if df['gpstime'].isna().any():
        raise ValueError('GPS时间中存在无法识别的值')
    if df['gpstime'].dt.tz is None:
        df['gpstime'] = df['gpstime'].dt.tz_localize('UTC')
    for column, default in {
        'velocity': 0, 'course': 0, 'workstatus': False, 'width': 0,
        'depth': 0, 'depthstandard': 300,
    }.items():
        if column not in df.columns:
            df[column] = default
    if df['workstatus'].dtype == object:
        df['workstatus'] = df['workstatus'].astype(str).str.strip().str.lower().isin(
            ['true', '1', 'yes', '是']
        )
    # 同一分钟内可能有多个采样点，稳定排序可保留原始轨迹顺序。
    return df.sort_values('gpstime', kind='stable').reset_index(drop=True)


def dataframe_records(df):
    return df[
        ['gpstime', 'x', 'y', 'velocity', 'workstatus', 'width', 'depth', 'depthstandard']
    ].to_dict('records')


def metrics_for_track(track):
    try:
        work = Work.objects.get(trackid=track)
        rate = Rate.objects.get(trackid=track)
        return TrackMetrics(
            total_duration_h=work.worktime,
            work_duration_h=work.worktime * rate.timerate / 100,
            total_distance_km=work.worklength / 1000,
            work_area_mu=work.workarea,
            avg_work_speed_kmh=work.avgvelocity,
            depth_pass_rate=rate.passrate,
            productivity_mu_h=rate.productionrate,
            time_utilization=rate.timerate,
        )
    except (Work.DoesNotExist, Rate.DoesNotExist):
        pass
    points = TrackPoint.objects.filter(trackid=track).order_by('gpstime', 'id')
    return calculate_track_metrics(points)


def save_metrics(track, metrics):
    Work.objects.update_or_create(
        trackid=track,
        defaults={
            'worktime': metrics.total_duration_h,
            'workarea': metrics.work_area_mu,
            'worklength': metrics.total_distance_km * 1000,
            'avgvelocity': metrics.avg_work_speed_kmh,
        },
    )
    Rate.objects.update_or_create(
        trackid=track,
        defaults={
            'passrate': metrics.depth_pass_rate,
            'productionrate': metrics.productivity_mu_h,
            'timerate': metrics.time_utilization,
        },
    )


def json_response(data=None, success=True, msg='', status=200):
    return JsonResponse({'success': success, 'msg': msg, 'data': data or {}}, status=status)

def require_login(func):
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return json_response(success=False, msg='请先登录', status=401)
        return func(request, *args, **kwargs)
    wrapper.__name__ = func.__name__
    return wrapper

def require_admin(func):
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return json_response(success=False, msg='请先登录', status=401)
        if request.user.role != 'admin':
            return json_response(success=False, msg='权限不足', status=403)
        return func(request, *args, **kwargs)
    wrapper.__name__ = func.__name__
    return wrapper


# ══ 认证 API ══

@csrf_exempt
@require_http_methods(['POST'])
def api_register(request):
    try:
        data = json.loads(request.body)
        username = data.get('username', '').strip()
        password = data.get('password', '')
        email    = data.get('email', '')
        if not username or not password:
            return json_response(success=False, msg='用户名和密码不能为空')
        if len(password) < 6:
            return json_response(success=False, msg='密码至少6位')
        if User.objects.filter(username=username).exists():
            return json_response(success=False, msg='用户名已存在')
        User.objects.create_user(username=username, password=password, email=email, role='user')
        return json_response(msg='注册成功')
    except Exception as e:
        return json_response(success=False, msg=str(e))

@csrf_exempt
@require_http_methods(['POST'])
def api_login(request):
    try:
        data = json.loads(request.body)
        user = authenticate(request, username=data.get('username','').strip(), password=data.get('password',''))
        if user is None:
            return json_response(success=False, msg='用户名或密码错误')
        if not user.is_active:
            return json_response(success=False, msg='账号已被禁用')
        login(request, user)
        return json_response(data={'username': user.username, 'role': user.role, 'email': user.email}, msg='登录成功')
    except Exception as e:
        return json_response(success=False, msg=str(e))

@csrf_exempt
@require_http_methods(['POST'])
def api_logout(request):
    logout(request)
    return json_response(msg='已退出')

@csrf_exempt
@require_http_methods(['POST'])
def api_change_password(request):
    if not request.user.is_authenticated:
        return json_response(success=False, msg='请先登录', status=401)
    try:
        data = json.loads(request.body)
        if not request.user.check_password(data.get('old_password','')):
            return json_response(success=False, msg='原密码错误')
        new_pwd = data.get('new_password','')
        if len(new_pwd) < 6:
            return json_response(success=False, msg='新密码至少6位')
        if new_pwd != data.get('confirm_password',''):
            return json_response(success=False, msg='两次密码不一致')
        request.user.set_password(new_pwd)
        request.user.save()
        login(request, request.user)
        return json_response(msg='密码修改成功')
    except Exception as e:
        return json_response(success=False, msg=str(e))

@require_http_methods(['GET'])
def api_current_user(request):
    if not request.user.is_authenticated:
        return json_response(success=False, msg='未登录', status=401)
    return json_response(data={'username': request.user.username, 'role': request.user.role, 'email': request.user.email})


# ══ 地块 API ══

@require_login
@require_http_methods(['GET'])
def api_fields_list(request):
    result = []
    for track in Track.objects.all().order_by('trackid'):
        metrics = metrics_for_track(track)

        depths = list(TrackPoint.objects.filter(trackid=track).values_list('depth', flat=True))
        depth_avg = sum(depths) / len(depths) if depths else 0
        first_pt  = TrackPoint.objects.filter(trackid=track).first()
        depth_std = first_pt.depthstandard if first_pt else 300

        result.append({
            'trackid':      track.trackid,
            'field_name':   track.field_name or str(track.trackid),
            'total_points': track.totalpoints,
            'starttime':    track.starttime.strftime('%Y-%m-%d %H:%M') if track.starttime else '',
            'speed_avg':    round(metrics.avg_work_speed_kmh, 2),
            'depth_avg':    round(depth_avg, 2),
            'depth_std':    depth_std,
            'working_rate': round(metrics.time_utilization, 2),
            **metrics.rounded(),
        })
    return json_response(data=result)


@require_login
@require_http_methods(['GET'])
def api_field_points(request, trackid):
    try:
        track = Track.objects.get(trackid=trackid)
    except Track.DoesNotExist:
        return json_response(success=False, msg=f'地块不存在')

    points = list(TrackPoint.objects.filter(trackid=track).order_by('id').values('lon','lat','workstatus','velocity','depth'))
    step = max(1, len(points) // 300)
    sampled = points[::step]

    center_lng = sum(float(p['lon']) for p in sampled) / len(sampled) if sampled else 0
    center_lat = sum(float(p['lat']) for p in sampled) / len(sampled) if sampled else 0

    compressed = [[round(float(p['lon']),5), round(float(p['lat']),5), p['workstatus']] for p in sampled]

    metrics = metrics_for_track(track)

    all_depths = list(TrackPoint.objects.filter(trackid=track).values_list('depth', flat=True))
    depth_avg  = sum(all_depths) / len(all_depths) if all_depths else 0
    first_pt   = TrackPoint.objects.filter(trackid=track).first()
    depth_std  = first_pt.depthstandard if first_pt else 300

    # 速度分布数据（用于图表，取全部点，最多500个）
    vel_step = max(1, len(points) // 500)
    velocities = [round(p['velocity'],1) for p in points[::vel_step]]

    return json_response(data={
        'trackid':      track.trackid,
        'field_name':   track.field_name or str(track.trackid),
        'total':        track.totalpoints,
        'center':       [center_lng, center_lat],
        'speed_avg':    round(metrics.avg_work_speed_kmh, 2),
        'depth_avg':    round(depth_avg, 2),
        'depth_std':    depth_std,
        'working_rate': round(metrics.time_utilization, 2),
        **metrics.rounded(),
        'points':       compressed,
        'velocities':   velocities,
    })


# ══ 管理员 API ══

@csrf_exempt
@require_admin
@require_http_methods(['POST'])
def api_import_field(request):
    try:
        uploaded_file = request.FILES.get('file')
        field_name    = request.POST.get('field_name', '').strip()
        if not uploaded_file:
            return json_response(success=False, msg='请上传文件')

        fname = uploaded_file.name.lower()
        if fname.endswith('.csv'):
            try:
                df = pd.read_csv(uploaded_file, encoding='gbk')
            except Exception:
                df = pd.read_csv(uploaded_file, encoding='utf-8')
        elif fname.endswith(('.xlsx','.xls')):
            df = pd.read_excel(uploaded_file)
        else:
            return json_response(success=False, msg='仅支持 .csv / .xlsx 格式')

        df = normalize_track_dataframe(df)
        metrics = calculate_track_metrics(dataframe_records(df))

        with transaction.atomic():
            track = Track.objects.create(
                field_name=field_name or fname.replace('.csv','').replace('.xlsx',''),
                totalpoints=len(df),
                starttime=df['gpstime'].iloc[0] if len(df) else None,
                endtime=df['gpstime'].iloc[-1] if len(df) else None,
                width=float(df['width'].mean()) if 'width' in df.columns else 0,
            )
            batch = []
            for _, row in df.iterrows():
                batch.append(TrackPoint(
                    trackid=track, lon=float(row['lon']), lat=float(row['lat']),
                    gpstime=row['gpstime'],
                    x=float(row.get('x',0)), y=float(row.get('y',0)),
                    velocity=float(row.get('velocity',0)), course=float(row.get('course',0)),
                    workstatus=int(bool(row.get('workstatus',0))),
                    width=float(row.get('width',0)), depth=int(row.get('depth',0)),
                    depthstandard=int(row.get('depthstandard',300)),
                ))
                if len(batch) >= 500:
                    TrackPoint.objects.bulk_create(batch); batch = []
            if batch:
                TrackPoint.objects.bulk_create(batch)
            save_metrics(track, metrics)

        return json_response(msg=f'导入成功，地块"{track.field_name}"，共{len(df)}条数据')
    except Exception as e:
        return json_response(success=False, msg=f'导入失败：{str(e)}')


@csrf_exempt
@require_admin
@require_http_methods(['DELETE'])
def api_delete_field(request, trackid):
    try:
        track = Track.objects.get(trackid=trackid)
        track.delete()
        return json_response(msg=f'地块已删除')
    except Track.DoesNotExist:
        return json_response(success=False, msg='地块不存在')


@require_admin
@require_http_methods(['GET'])
def api_users_list(request):
    users = User.objects.all().values('id','username','email','role','date_joined','is_active')
    result = []
    for u in users:
        u['date_joined'] = u['date_joined'].strftime('%Y-%m-%d') if u['date_joined'] else ''
        result.append(u)
    return json_response(data=result)


@csrf_exempt
@require_admin
@require_http_methods(['DELETE'])
def api_delete_user(request, user_id):
    try:
        user = User.objects.get(id=user_id)
        if user.username == request.user.username:
            return json_response(success=False, msg='不能删除自己')
        user.delete()
        return json_response(msg=f'用户已删除')
    except User.DoesNotExist:
        return json_response(success=False, msg='用户不存在')


@csrf_exempt
@require_admin
@require_http_methods(['POST'])
def api_toggle_role(request, user_id):
    """切换用户角色：普通用户 ↔ 管理员"""
    try:
        user = User.objects.get(id=user_id)
        if user.username == request.user.username:
            return json_response(success=False, msg='不能修改自己的角色')
        if user.role == 'admin':
            user.role = 'user'
            user.is_superuser = False
            user.is_staff = False
            msg = f'已将 {user.username} 降级为普通用户'
        else:
            user.role = 'admin'
            user.is_superuser = True
            user.is_staff = True
            msg = f'已将 {user.username} 升级为管理员'
        user.save()
        return json_response(data={'new_role': user.role}, msg=msg)
    except User.DoesNotExist:
        return json_response(success=False, msg='用户不存在')
