from django.urls import path
from . import views

app_name = 'tracker'

urlpatterns = [
    path('', views.index, name='index'),
    path('about/', views.about, name='about'),
    path('compare/', views.compare, name='compare'),
    path('contact/', views.contact, name='contact'),
    path('results/', views.results, name='results'),
    #path('cruise/<int:cruise_id>/', views.detail, name='detail'),    
    path('about/', views.about, name='about'),
    path('policies/', views.policies, name='policies'),
    path('terms/', views.terms, name='terms'),
    #path('cruise/<int:cruise_id>/', views.detail, name='detail'),
    #path("sailing/<int:sailing_id>/", views.sailing_detail, name="sailing_detail"),
    # path("compare/", views.compare, name="compare"),
    path("", views.index, name="index"),
    
    path("sailing/<int:sailing_id>/", views.sailing_detail, name="detail"),
    path("compare/", views.compare, name="compare"),
    
    
]

