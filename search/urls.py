from django.urls import path

from . import views

app_name = "search"

urlpatterns = [
    path("", views.search_view, name="home"),
    path("upload/", views.upload_view, name="upload"),
    path("documents/<int:pk>/", views.document_view, name="document"),
]
