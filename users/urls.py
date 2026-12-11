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
    path('upgrade/', views.pricing_view, name='upgrade'),
    path('upgrade/stripe-checkout/', views.stripe_checkout, name='stripe_checkout'),
    path('alerts/', views.alerts, name='alerts'),
    path('logout/', views.logout_view, name='logout'),
 
    # Stripe & Plan Upgrade

    path("create-checkout-session/", views.create_checkout_session, name="create-checkout-session"),
    path("webhook/", views.stripe_webhook, name="stripe-webhook"),
    path("success/", views.payment_success, name="payment-success"),
    path("cancel/", views.payment_cancel, name="payment-cancel"),
 
    # Bookings
    path("bookings/", views.booking_history, name="booking-history"),
    path("bookings/book/<int:fare_id>/", views.create_booking, name="create-booking"),
    path("bookings/<int:booking_id>/cancel/", views.cancel_booking, name="cancel-booking"),
    path("book/", views.create_booking, name="create_booking"),
    path("bookings/<int:booking_id>/cancel/", views.cancel_booking, name="cancel_booking"),

    # Price Alerts
    path("alerts/", views.manage_price_alerts, name="price-alerts"),
    path("alerts/create/<int:fare_id>/", views.create_price_alert, name="create-price-alert"),
    path("alerts/<int:alert_id>/cancel/", views.cancel_price_alert, name="cancel-price-alert"),
    #Pro itineary test
    path("pro_itinerary_analytics",views.pro_itinerary_analytics,name="pro_itinerary_analytics"),
   

]



