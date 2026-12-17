"""URL configuration for myproject."""

from django.contrib import admin
from django.urls import path
from django.urls.resolvers import URLPattern, URLResolver

from search.views import document_search_view

urlpatterns: list[URLPattern | URLResolver] = [
    path("admin/", admin.site.urls),
    path("search/", document_search_view, name="doc_search"),
    path("", document_search_view, name="home"),
]
