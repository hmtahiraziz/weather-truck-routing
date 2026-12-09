from django.urls import path

from . import views

urlpatterns = [
    path("health", views.HealthView.as_view()),
    path("rules", views.RulesView.as_view()),
    path("geocode/suggest", views.GeocodeView.as_view()),
    path("trips/plan", views.PlanView.as_view()),
    path("trips/<str:trip_id>/heatmap", views.HeatmapView.as_view()),
]
