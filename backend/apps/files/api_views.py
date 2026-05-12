import mimetypes
import uuid

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.db.models import Sum
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .minio_utils import delete_file, get_presigned_download_url, upload_file
from .models import File
from .serializers import (
    DownloadUrlSerializer,
    FileSerializer,
    FileUploadSerializer,
    ShareSettingsSerializer,
    SharedFileSerializer,
    VerifyPasswordSerializer,
)


class FileListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary='Список файлов',
        description='Возвращает все файлы текущего пользователя.',
        responses={200: FileSerializer(many=True)},
    )
    def get(self, request):
        files = File.objects.filter(owner=request.user)
        return Response(FileSerializer(files, many=True, context={'request': request}).data)


class FileUploadView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    @extend_schema(
        summary='Загрузить файл',
        request=FileUploadSerializer,
        responses={
            201: FileSerializer,
            400: OpenApiResponse(description='Файл не передан, превышен размер или квота'),
        },
    )
    def post(self, request):
        serializer = FileUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        upload = serializer.validated_data['file']

        if upload.size > settings.MAX_UPLOAD_SIZE:
            return Response({'detail': 'Файл слишком большой. Максимум 100 МБ'},
                            status=status.HTTP_400_BAD_REQUEST)

        used = File.objects.filter(owner=request.user).aggregate(total=Sum('size'))['total'] or 0
        if used + upload.size > settings.USER_QUOTA_BYTES:
            return Response({'detail': 'Превышена квота хранилища'},
                            status=status.HTTP_400_BAD_REQUEST)

        mime_type, _ = mimetypes.guess_type(upload.name)
        if not mime_type:
            mime_type = 'application/octet-stream'

        ext = upload.name.rsplit('.', 1)[-1] if '.' in upload.name else ''
        key_name = f'{uuid.uuid4()}.{ext}' if ext else str(uuid.uuid4())
        minio_key = f'{request.user.id}/{key_name}'

        upload_file(upload, minio_key, mime_type)

        custom_name = serializer.validated_data.get('name') or upload.name
        file_obj = File.objects.create(
            owner=request.user,
            name=custom_name,
            original_name=upload.name,
            size=upload.size,
            mime_type=mime_type,
            minio_key=minio_key,
        )
        return Response(FileSerializer(file_obj, context={'request': request}).data,
                        status=status.HTTP_201_CREATED)


class FileDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary='Информация о файле',
        responses={200: FileSerializer, 404: OpenApiResponse(description='Файл не найден')},
    )
    def get(self, request, pk):
        file_obj = get_object_or_404(File, pk=pk, owner=request.user)
        return Response(FileSerializer(file_obj, context={'request': request}).data)

    @extend_schema(
        summary='Удалить файл',
        responses={
            204: OpenApiResponse(description='Файл удалён'),
            404: OpenApiResponse(description='Файл не найден'),
        },
    )
    def delete(self, request, pk):
        file_obj = get_object_or_404(File, pk=pk, owner=request.user)
        delete_file(file_obj.minio_key)
        file_obj.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class FileDownloadUrlView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary='Получить ссылку для скачивания',
        description='Возвращает временный presigned URL для скачивания файла (действителен 300 сек).',
        responses={200: DownloadUrlSerializer, 404: OpenApiResponse(description='Файл не найден')},
    )
    def get(self, request, pk):
        file_obj = get_object_or_404(File, pk=pk, owner=request.user)
        url = get_presigned_download_url(file_obj.minio_key, file_obj.original_name)
        return Response({'download_url': url, 'expires_in': 300})


class FileShareView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary='Настройки доступа к файлу',
        request=ShareSettingsSerializer,
        responses={
            200: FileSerializer,
            400: OpenApiResponse(description='Пароль обязателен при share_mode=password'),
            404: OpenApiResponse(description='Файл не найден'),
        },
    )
    def post(self, request, pk):
        file_obj = get_object_or_404(File, pk=pk, owner=request.user)
        serializer = ShareSettingsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        mode = serializer.validated_data['share_mode']
        new_password = serializer.validated_data.get('password', '').strip()

        if mode == 'off':
            file_obj.is_shared = False
            file_obj.share_password = ''

        elif mode == File.SHARE_OPEN:
            file_obj.is_shared = True
            file_obj.share_type = File.SHARE_OPEN
            file_obj.share_password = ''

        elif mode == File.SHARE_PASSWORD:
            if not new_password and not file_obj.share_password:
                return Response({'detail': 'Введите пароль для защищённой ссылки'},
                                status=status.HTTP_400_BAD_REQUEST)
            file_obj.is_shared = True
            file_obj.share_type = File.SHARE_PASSWORD
            if new_password:
                file_obj.share_password = make_password(new_password)

        file_obj.save()
        return Response(FileSerializer(file_obj, context={'request': request}).data)


# ── Public shared-file endpoints ──────────────────────────────────────────────

class SharedFileInfoView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        summary='Информация о публично расшаренном файле',
        responses={
            200: SharedFileSerializer,
            404: OpenApiResponse(description='Файл не найден или доступ закрыт'),
        },
    )
    def get(self, request, token):
        file_obj = get_object_or_404(File, share_token=token, is_shared=True)
        return Response(SharedFileSerializer(file_obj).data)


class SharedFileVerifyView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        summary='Проверить пароль для защищённого файла',
        request=VerifyPasswordSerializer,
        responses={
            200: OpenApiResponse(description='Пароль верный — доступ разрешён (сессия установлена)'),
            400: OpenApiResponse(description='Неверный пароль'),
            404: OpenApiResponse(description='Файл не найден или доступ закрыт'),
        },
    )
    def post(self, request, token):
        file_obj = get_object_or_404(File, share_token=token, is_shared=True,
                                     share_type=File.SHARE_PASSWORD)
        serializer = VerifyPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        if check_password(serializer.validated_data['password'], file_obj.share_password):
            request.session[f'share_ok_{token}'] = True
            return Response({'detail': 'Доступ разрешён'})
        return Response({'detail': 'Неверный пароль'}, status=status.HTTP_400_BAD_REQUEST)


class SharedFileDownloadUrlView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        summary='Ссылка для скачивания публичного файла',
        description=(
            'Для файлов с паролем необходимо предварительно вызвать '
            '`POST /api/share/{token}/verify/`.'
        ),
        responses={
            200: DownloadUrlSerializer,
            403: OpenApiResponse(description='Требуется пароль'),
            404: OpenApiResponse(description='Файл не найден или доступ закрыт'),
        },
    )
    def get(self, request, token):
        file_obj = get_object_or_404(File, share_token=token, is_shared=True)
        if file_obj.share_type == File.SHARE_PASSWORD:
            if not request.session.get(f'share_ok_{token}'):
                return Response({'detail': 'Требуется ввод пароля'},
                                status=status.HTTP_403_FORBIDDEN)
        url = get_presigned_download_url(file_obj.minio_key, file_obj.original_name)
        return Response({'download_url': url, 'expires_in': 300})
