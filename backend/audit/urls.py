from django.urls import path

from audit.views import LogView

urlpatterns = [path("log/", LogView.as_view(), name="audit-log")]
