from django.contrib import admin

from .models import File


@admin.register(File)
class FileAdmin(admin.ModelAdmin):
    list_display = ('name', 'owner', 'size', 'mime_type', 'is_shared', 'created_at')
    list_filter = ('is_shared',)
    search_fields = ('name', 'owner__username')
    readonly_fields = ('minio_key', 'share_token', 'created_at', 'updated_at')
