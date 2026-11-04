"""
URL Configuration for MediConnect Web Application
"""

from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    # Django Admin site
    path("django-admin/", admin.site.urls),
    # Accounts & Authentication (login, register, logout)
    path("", include("apps.accounts.urls")),
    # Core Application & Dashboards (landing, patient, doctor, admin dashboards)
    path("", include("apps.core.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)

