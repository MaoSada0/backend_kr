import mimetypes
import uuid

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.hashers import check_password, make_password
from django.db.models import Sum
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.decorators import method_decorator
from django.views import View

from .minio_utils import delete_file, get_presigned_download_url, upload_file
from .models import File


def _quota_context(user):
    used = File.objects.filter(owner=user).aggregate(total=Sum('size'))['total'] or 0
    quota = settings.USER_QUOTA_BYTES
    percent = min(100, int(used * 100 / quota))
    return {'used_bytes': used, 'quota_bytes': quota, 'used_percent': percent}


@method_decorator(login_required, name='dispatch')
class DashboardView(View):
    def get(self, request):
        files = File.objects.filter(owner=request.user)
        site_url = f"{request.scheme}://{request.get_host()}"
        ctx = {'files': files, 'site_url': site_url}
        ctx.update(_quota_context(request.user))
        return render(request, 'dashboard.html', ctx)


@method_decorator(login_required, name='dispatch')
class FileUploadView(View):
    def post(self, request):
        upload = request.FILES.get('file')
        if not upload:
            messages.error(request, 'Файл не выбран')
            return redirect('dashboard')

        if upload.size > settings.MAX_UPLOAD_SIZE:
            messages.error(request, 'Файл слишком большой. Максимум 100 МБ')
            return redirect('dashboard')

        used = File.objects.filter(owner=request.user).aggregate(total=Sum('size'))['total'] or 0
        if used + upload.size > settings.USER_QUOTA_BYTES:
            messages.error(request, 'Недостаточно места. Превышена квота хранилища')
            return redirect('dashboard')

        mime_type, _ = mimetypes.guess_type(upload.name)
        if not mime_type:
            mime_type = 'application/octet-stream'

        ext = upload.name.rsplit('.', 1)[-1] if '.' in upload.name else ''
        key_name = f'{uuid.uuid4()}.{ext}' if ext else str(uuid.uuid4())
        minio_key = f'{request.user.id}/{key_name}'

        upload_file(upload, minio_key, mime_type)

        custom_name = request.POST.get('name', '').strip() or upload.name
        File.objects.create(
            owner=request.user,
            name=custom_name,
            original_name=upload.name,
            size=upload.size,
            mime_type=mime_type,
            minio_key=minio_key,
        )

        messages.success(request, f'Файл «{custom_name}» успешно загружен')
        return redirect('dashboard')


@method_decorator(login_required, name='dispatch')
class FileDownloadView(View):
    def get(self, request, pk):
        file_obj = get_object_or_404(File, pk=pk, owner=request.user)
        url = get_presigned_download_url(file_obj.minio_key, file_obj.original_name)
        return HttpResponseRedirect(url)


@method_decorator(login_required, name='dispatch')
class FileDeleteView(View):
    def post(self, request, pk):
        file_obj = get_object_or_404(File, pk=pk, owner=request.user)
        name = file_obj.name
        delete_file(file_obj.minio_key)
        file_obj.delete()
        messages.success(request, f'Файл «{name}» удалён')
        return redirect('dashboard')


@method_decorator(login_required, name='dispatch')
class FileShareSettingsView(View):
    def get(self, request, pk):
        file_obj = get_object_or_404(File, pk=pk, owner=request.user)
        return render(request, 'share_settings.html', {'file': file_obj})

    def post(self, request, pk):
        file_obj = get_object_or_404(File, pk=pk, owner=request.user)
        mode = request.POST.get('share_mode')

        if mode == 'off':
            file_obj.is_shared = False
            file_obj.share_password = ''
            messages.info(request, f'Доступ к «{file_obj.name}» закрыт')

        elif mode == File.SHARE_OPEN:
            file_obj.is_shared = True
            file_obj.share_type = File.SHARE_OPEN
            file_obj.share_password = ''
            messages.success(request, f'Открыт публичный доступ к «{file_obj.name}»')

        elif mode == File.SHARE_PASSWORD:
            new_password = request.POST.get('password', '').strip()
            if not new_password and not file_obj.share_password:
                return render(request, 'share_settings.html', {
                    'file': file_obj,
                    'error': 'Введите пароль для защищённой ссылки',
                })
            file_obj.is_shared = True
            file_obj.share_type = File.SHARE_PASSWORD
            if new_password:
                file_obj.share_password = make_password(new_password)
            messages.success(request, f'Доступ к «{file_obj.name}» защищён паролем')

        file_obj.save()
        return redirect('dashboard')


class SharedFileView(View):
    def get(self, request, token):
        file_obj = get_object_or_404(File, share_token=token, is_shared=True)
        if file_obj.share_type == File.SHARE_PASSWORD:
            if not request.session.get(f'share_ok_{token}'):
                return render(request, 'share_password.html', {'token': token, 'file': file_obj})
        return render(request, 'share.html', {'file': file_obj})

    def post(self, request, token):
        file_obj = get_object_or_404(File, share_token=token, is_shared=True)
        password = request.POST.get('password', '')
        if check_password(password, file_obj.share_password):
            request.session[f'share_ok_{token}'] = True
            return redirect('shared-file', token=token)
        return render(request, 'share_password.html', {
            'token': token,
            'file': file_obj,
            'error': 'Неверный пароль',
        })


class SharedFileDownloadView(View):
    def get(self, request, token):
        file_obj = get_object_or_404(File, share_token=token, is_shared=True)
        if file_obj.share_type == File.SHARE_PASSWORD:
            if not request.session.get(f'share_ok_{token}'):
                return redirect('shared-file', token=token)
        url = get_presigned_download_url(file_obj.minio_key, file_obj.original_name)
        return HttpResponseRedirect(url)
