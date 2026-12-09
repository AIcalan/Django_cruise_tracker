from django.urls import path
from . import views
from .forms import CustomLoginForm

app_name = 'users'
urlpatterns = [
    path('', views.index, name='index'),  
    path('register/', views.register, name='register'),  
    path('preferences/', views.preferences, name='preferences'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('login/', views.login_view, name='login'),
    path('signup/', views.signup, name='signup'),
    path('upgrade/', views.upgrade, name='upgrade'),
    path('upgrade/stripe-checkout/', views.stripe_checkout, name='stripe_checkout'),
    path('alerts/', views.alerts, name='alerts'),
    path('logout/', views.logout_view, name='logout'),
    #path('user/checkout/', views.create_checkout_session, name='checkout'),
    #path('user/webhook/', views.stripe_webhook, name='stripe-webhook'),
    #path('webhook/', views.stripe_webhook, name='stripe-webhook'),

   

]


