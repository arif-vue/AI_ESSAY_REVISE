from django.urls import path
from . import views

urlpatterns = [
    path('register/', views.register_user),
    path('login/', views.login),

    path('otp/create/', views.create_otp),
    path('otp/verify/', views.verify_otp),
    
    path('password-reset/request/', views.request_password_reset),
    path('reset/otp-verify/', views.verify_otp_reset),
    path('password-reset/confirm/', views.reset_password),
    path('password-change/', views.change_password),

    path('refresh-token/', views.refresh_token),
    
    path('users/', views.list_users),
    path('profile/', views.user_profile),
    # path('users/<int:user_id>/delete/', views.delete_user),
    # path('delete-account/', views.delete_own_account),
]
