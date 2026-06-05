from django.urls import path
from api import views

urlpatterns = [
    path('route/refuel/', views.get_route_with_refuel_stops, name='get_route_with_refuel_stops'),
]