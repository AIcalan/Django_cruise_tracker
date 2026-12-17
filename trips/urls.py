from django.urls import path
from . import views

app_name = 'trips'
urlpatterns = [
    path('', views.index, name='index'),  
    path('price-drops/', views.price_drop, name='price_drop'),
    path("sailing/<str:external_id>/history/", views.sailing_price_history_json, name="sailing_price_history"),
     
]
