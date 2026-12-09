from django.urls import path
from . import views

app_name = 'trips'
urlpatterns = [
    path('', views.index, name='index'),  
    path('price-drops/', views.price_drop, name='price_drop'),
     
]
