from django.urls import path

from . import views

urlpatterns = [
    path('dashboard/', views.DashboardView.as_view(), name='dashboard'),
    path('files/upload/', views.FileUploadView.as_view(), name='file-upload'),
    path('files/<int:pk>/download/', views.FileDownloadView.as_view(), name='file-download'),
    path('files/<int:pk>/delete/', views.FileDeleteView.as_view(), name='file-delete'),
    path('files/<int:pk>/share/', views.FileShareSettingsView.as_view(), name='file-share-settings'),
    path('share/<uuid:token>/', views.SharedFileView.as_view(), name='shared-file'),
    path('share/<uuid:token>/download/', views.SharedFileDownloadView.as_view(), name='shared-file-download'),
]
