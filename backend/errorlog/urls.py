from django.urls import path

from errorlog import views

urlpatterns = [
    path("errors/", views.ErrorListView.as_view(), name="error-log"),
    path("errors/<int:pk>/", views.ErrorDetailView.as_view(), name="error-log-detail"),
    path(
        "errors/<int:pk>/read/",
        views.ErrorReadView.as_view(),
        name="error-log-read",
    ),
]
