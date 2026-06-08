from django.contrib import admin
from django.urls import path
from django.shortcuts import render
from . import views


def index(request):
    return render(request, 'index.html')


urlpatterns = [
    path('admin/', admin.site.urls),

    # 前端页面
    path('', index, name='index'),

    # 认证 API
    path('api/auth/register/',         views.api_register,        name='api_register'),
    path('api/auth/login/',            views.api_login,           name='api_login'),
    path('api/auth/logout/',           views.api_logout,          name='api_logout'),
    path('api/auth/change-password/',  views.api_change_password, name='api_change_password'),
    path('api/auth/current-user/',     views.api_current_user,    name='api_current_user'),

    # 地块数据 API（用户 + 管理员）
    path('api/fields/',                           views.api_fields_list,  name='api_fields_list'),
    path('api/fields/<int:trackid>/points/',      views.api_field_points, name='api_field_points'),

    # 管理员专属 API
    path('api/admin/fields/import/',                      views.api_import_field, name='api_import_field'),
    path('api/admin/fields/<int:trackid>/delete/',        views.api_delete_field, name='api_delete_field'),
    path('api/admin/users/',                              views.api_users_list,   name='api_users_list'),
    path('api/admin/users/<int:user_id>/delete/',         views.api_delete_user,  name='api_delete_user'),
    path('api/admin/users/<int:user_id>/toggle-role/',    views.api_toggle_role,  name='api_toggle_role'),
]

"""
"""