from django.urls import path

from worker import views

urlpatterns = [
    path("worker/runs/", views.RunsView.as_view(), name="worker-runs"),
    path("worker/schedules/", views.SchedulesView.as_view(), name="worker-schedules"),
    path(
        "worker/schedules/<int:pk>/",
        views.ScheduleView.as_view(),
        name="worker-schedule",
    ),
    path(
        "worker/schedules/<int:pk>/run/",
        views.RunScheduleView.as_view(),
        name="worker-schedule-run",
    ),
]
