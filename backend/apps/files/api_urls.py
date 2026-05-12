from django.urls import path

from . import api_views

urlpatterns = [
    path('files/', api_views.FileListView.as_view(), name='api-file-list'),
    path('files/upload/', api_views.FileUploadView.as_view(), name='api-file-upload'),
    path('files/<int:pk>/', api_views.FileDetailView.as_view(), name='api-file-detail'),
    path('files/<int:pk>/download-url/', api_views.FileDownloadUrlView.as_view(), name='api-file-download-url'),
    path('files/<int:pk>/share/', api_views.FileShareView.as_view(), name='api-file-share'),
    path('share/<uuid:token>/', api_views.SharedFileInfoView.as_view(), name='api-shared-file'),
    path('share/<uuid:token>/verify/', api_views.SharedFileVerifyView.as_view(), name='api-shared-verify'),
    path('share/<uuid:token>/download-url/', api_views.SharedFileDownloadUrlView.as_view(), name='api-shared-download-url'),
]
