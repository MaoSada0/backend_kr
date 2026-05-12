from django.urls import reverse
from rest_framework import serializers

from .models import File


class FileSerializer(serializers.ModelSerializer):
    size_display = serializers.SerializerMethodField()
    share_url = serializers.SerializerMethodField()

    class Meta:
        model = File
        fields = [
            'id', 'name', 'original_name', 'size', 'size_display',
            'mime_type', 'is_shared', 'share_type', 'share_token',
            'share_url', 'created_at', 'updated_at',
        ]
        read_only_fields = [
            'id', 'original_name', 'size', 'mime_type',
            'share_token', 'created_at', 'updated_at',
        ]

    def get_size_display(self, obj):
        size = float(obj.size)
        for unit in ['Б', 'КБ', 'МБ', 'ГБ']:
            if size < 1024:
                return f'{size:.1f} {unit}'
            size /= 1024
        return f'{size:.1f} ТБ'

    def get_share_url(self, obj):
        request = self.context.get('request')
        if obj.is_shared and request:
            path = reverse('shared-file', args=[obj.share_token])
            return request.build_absolute_uri(path)
        return None


class FileUploadSerializer(serializers.Serializer):
    file = serializers.FileField()
    name = serializers.CharField(required=False, allow_blank=True, max_length=255)


class ShareSettingsSerializer(serializers.Serializer):
    share_mode = serializers.ChoiceField(
        choices=['off', 'open', 'password'],
        help_text='off — закрыть доступ; open — открытая ссылка; password — защита паролем',
    )
    password = serializers.CharField(
        required=False,
        allow_blank=True,
        write_only=True,
        help_text='Обязателен при share_mode=password (если пароль ещё не задан)',
    )


class DownloadUrlSerializer(serializers.Serializer):
    download_url = serializers.URLField(read_only=True)
    expires_in = serializers.IntegerField(read_only=True, help_text='Время жизни URL в секундах')


class SharedFileSerializer(serializers.ModelSerializer):
    size_display = serializers.SerializerMethodField()

    class Meta:
        model = File
        fields = ['id', 'name', 'size', 'size_display', 'mime_type', 'share_type']

    def get_size_display(self, obj):
        size = float(obj.size)
        for unit in ['Б', 'КБ', 'МБ', 'ГБ']:
            if size < 1024:
                return f'{size:.1f} {unit}'
            size /= 1024
        return f'{size:.1f} ТБ'


class VerifyPasswordSerializer(serializers.Serializer):
    password = serializers.CharField(write_only=True)
