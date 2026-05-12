import uuid
from io import BytesIO
from unittest.mock import MagicMock, patch

from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import File
from .templatetags.file_extras import file_ext, filesize, mime_color, quota_color


# ── Helper ───────────────────────────────────────────────────────────────────

def make_file(owner, **kwargs):
    defaults = {
        'name': 'test.txt',
        'original_name': 'test.txt',
        'size': 1024,
        'mime_type': 'text/plain',
        'minio_key': f'{owner.id}/{uuid.uuid4()}.txt',
    }
    defaults.update(kwargs)
    return File.objects.create(owner=owner, **defaults)


# ── Template filters ──────────────────────────────────────────────────────────

class FilesizeFilterTest(TestCase):
    def test_bytes(self):
        self.assertIn('Б', filesize(500))

    def test_kilobytes(self):
        self.assertIn('КБ', filesize(2048))

    def test_megabytes(self):
        self.assertIn('МБ', filesize(5 * 1024 * 1024))

    def test_gigabytes(self):
        self.assertIn('ГБ', filesize(2 * 1024 ** 3))


class FileExtFilterTest(TestCase):
    def test_normal_extension(self):
        self.assertEqual(file_ext('document.pdf'), 'PDF')

    def test_long_extension_truncated(self):
        self.assertEqual(file_ext('archive.targz'), 'TARG')

    def test_no_extension(self):
        self.assertEqual(file_ext('Makefile'), 'FILE')

    def test_multiple_dots(self):
        self.assertEqual(file_ext('my.file.name.txt'), 'TXT')


class QuotaColorFilterTest(TestCase):
    def test_low_usage_green(self):
        self.assertEqual(quota_color(50), '#22C55E')

    def test_medium_usage_yellow(self):
        self.assertEqual(quota_color(70), '#F59E0B')
        self.assertEqual(quota_color(89), '#F59E0B')

    def test_high_usage_red(self):
        self.assertEqual(quota_color(90), '#EF4444')
        self.assertEqual(quota_color(100), '#EF4444')


class MimeColorFilterTest(TestCase):
    def test_image(self):
        self.assertEqual(mime_color('image/png'), '#8B5CF6')

    def test_pdf(self):
        self.assertEqual(mime_color('application/pdf'), '#EF4444')

    def test_video(self):
        self.assertEqual(mime_color('video/mp4'), '#EC4899')

    def test_unknown(self):
        self.assertEqual(mime_color('application/octet-stream'), '#64748B')

    def test_empty(self):
        self.assertEqual(mime_color(''), '#94A3B8')


# ── Dashboard ─────────────────────────────────────────────────────────────────

@override_settings(STATICFILES_STORAGE='django.contrib.staticfiles.storage.StaticFilesStorage')
class DashboardViewTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='u@u.com', email='u@u.com', password='pass12345',
        )

    def test_unauthenticated_redirects_to_login(self):
        resp = self.client.get(reverse('dashboard'))
        self.assertRedirects(resp, f"{reverse('login')}?next={reverse('dashboard')}")

    def test_authenticated_shows_files(self):
        make_file(self.user, name='hello.txt')
        self.client.force_login(self.user)
        resp = self.client.get(reverse('dashboard'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'hello.txt')

    def test_only_own_files_shown(self):
        other = User.objects.create_user(username='o@o.com', email='o@o.com', password='pass12345')
        make_file(other, name='secret.txt')
        self.client.force_login(self.user)
        resp = self.client.get(reverse('dashboard'))
        self.assertNotContains(resp, 'secret.txt')

    def test_quota_context_present(self):
        self.client.force_login(self.user)
        resp = self.client.get(reverse('dashboard'))
        self.assertIn('used_bytes', resp.context)
        self.assertIn('quota_bytes', resp.context)
        self.assertIn('used_percent', resp.context)


# ── Upload ────────────────────────────────────────────────────────────────────

@override_settings(
    STATICFILES_STORAGE='django.contrib.staticfiles.storage.StaticFilesStorage',
    MAX_UPLOAD_SIZE=100 * 1024 * 1024,
    USER_QUOTA_BYTES=10 * 1024 * 1024,
)
@patch('apps.files.views.upload_file')
class FileUploadViewTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='u@u.com', email='u@u.com', password='pass12345',
        )
        self.client.force_login(self.user)

    def test_upload_creates_file_record(self, mock_upload):
        data = BytesIO(b'hello world')
        data.name = 'hello.txt'
        resp = self.client.post(reverse('file-upload'), {'file': data})
        self.assertRedirects(resp, reverse('dashboard'))
        self.assertTrue(File.objects.filter(owner=self.user, original_name='hello.txt').exists())

    def test_upload_without_file_shows_error(self, mock_upload):
        resp = self.client.post(reverse('file-upload'), {})
        self.assertRedirects(resp, reverse('dashboard'))
        mock_upload.assert_not_called()

    def test_upload_too_large_shows_error(self, mock_upload):
        big = BytesIO(b'x' * (100 * 1024 * 1024 + 1))
        big.name = 'big.bin'
        resp = self.client.post(reverse('file-upload'), {'file': big})
        self.assertRedirects(resp, reverse('dashboard'))
        mock_upload.assert_not_called()

    def test_upload_exceeds_quota_shows_error(self, mock_upload):
        make_file(self.user, size=10 * 1024 * 1024)
        data = BytesIO(b'extra')
        data.name = 'extra.txt'
        resp = self.client.post(reverse('file-upload'), {'file': data})
        self.assertRedirects(resp, reverse('dashboard'))
        mock_upload.assert_not_called()

    def test_custom_name_used(self, mock_upload):
        data = BytesIO(b'content')
        data.name = 'original.txt'
        self.client.post(reverse('file-upload'), {'file': data, 'name': 'My Custom Name'})
        self.assertTrue(File.objects.filter(owner=self.user, name='My Custom Name').exists())


# ── Download ──────────────────────────────────────────────────────────────────

@patch('apps.files.views.get_presigned_download_url', return_value='http://minio/file')
class FileDownloadViewTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='u@u.com', email='u@u.com', password='pass12345',
        )
        self.other = User.objects.create_user(
            username='o@o.com', email='o@o.com', password='pass12345',
        )

    def test_download_own_file_redirects_to_url(self, mock_url):
        f = make_file(self.user)
        self.client.force_login(self.user)
        resp = self.client.get(reverse('file-download', args=[f.pk]))
        self.assertRedirects(resp, 'http://minio/file', fetch_redirect_response=False)

    def test_download_other_user_file_returns_404(self, mock_url):
        f = make_file(self.other)
        self.client.force_login(self.user)
        resp = self.client.get(reverse('file-download', args=[f.pk]))
        self.assertEqual(resp.status_code, 404)


# ── Delete ────────────────────────────────────────────────────────────────────

@patch('apps.files.views.delete_file')
class FileDeleteViewTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='u@u.com', email='u@u.com', password='pass12345',
        )
        self.other = User.objects.create_user(
            username='o@o.com', email='o@o.com', password='pass12345',
        )

    def test_delete_own_file(self, mock_del):
        f = make_file(self.user)
        self.client.force_login(self.user)
        resp = self.client.post(reverse('file-delete', args=[f.pk]))
        self.assertRedirects(resp, reverse('dashboard'))
        self.assertFalse(File.objects.filter(pk=f.pk).exists())
        mock_del.assert_called_once()

    def test_delete_other_user_file_returns_404(self, mock_del):
        f = make_file(self.other)
        self.client.force_login(self.user)
        resp = self.client.post(reverse('file-delete', args=[f.pk]))
        self.assertEqual(resp.status_code, 404)
        self.assertTrue(File.objects.filter(pk=f.pk).exists())


# ── Share settings ────────────────────────────────────────────────────────────

@override_settings(STATICFILES_STORAGE='django.contrib.staticfiles.storage.StaticFilesStorage')
class FileShareSettingsViewTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='u@u.com', email='u@u.com', password='pass12345',
        )
        self.client.force_login(self.user)
        self.file = make_file(self.user)

    def test_get_renders_share_settings(self):
        resp = self.client.get(reverse('file-share-settings', args=[self.file.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'share_settings.html')

    def test_post_off_closes_share(self):
        self.file.is_shared = True
        self.file.save()
        self.client.post(reverse('file-share-settings', args=[self.file.pk]), {'share_mode': 'off'})
        self.file.refresh_from_db()
        self.assertFalse(self.file.is_shared)

    def test_post_open_enables_open_share(self):
        self.client.post(reverse('file-share-settings', args=[self.file.pk]), {'share_mode': 'open'})
        self.file.refresh_from_db()
        self.assertTrue(self.file.is_shared)
        self.assertEqual(self.file.share_type, File.SHARE_OPEN)
        self.assertEqual(self.file.share_password, '')

    def test_post_password_sets_hashed_password(self):
        self.client.post(reverse('file-share-settings', args=[self.file.pk]), {
            'share_mode': 'password',
            'password': 'mypassword',
        })
        self.file.refresh_from_db()
        self.assertTrue(self.file.is_shared)
        self.assertEqual(self.file.share_type, File.SHARE_PASSWORD)
        self.assertTrue(self.file.share_password.startswith('pbkdf2'))

    def test_post_password_mode_without_password_shows_error(self):
        resp = self.client.post(reverse('file-share-settings', args=[self.file.pk]), {
            'share_mode': 'password',
            'password': '',
        })
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Введите пароль')
        self.file.refresh_from_db()
        self.assertFalse(self.file.is_shared)

    def test_post_password_mode_keeps_existing_password_when_blank(self):
        self.file.is_shared = True
        self.file.share_type = File.SHARE_PASSWORD
        self.file.share_password = make_password('oldpass')
        self.file.save()
        old_hash = self.file.share_password

        self.client.post(reverse('file-share-settings', args=[self.file.pk]), {
            'share_mode': 'password',
            'password': '',
        })
        self.file.refresh_from_db()
        self.assertEqual(self.file.share_password, old_hash)

    def test_cannot_edit_other_user_file(self):
        other = User.objects.create_user(username='o@o.com', email='o@o.com', password='pass12345')
        f = make_file(other)
        resp = self.client.get(reverse('file-share-settings', args=[f.pk]))
        self.assertEqual(resp.status_code, 404)


# ── Shared file (public access) ───────────────────────────────────────────────

@override_settings(STATICFILES_STORAGE='django.contrib.staticfiles.storage.StaticFilesStorage')
class SharedFileViewTest(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username='o@o.com', email='o@o.com', password='pass12345',
        )

    def test_open_shared_file_renders_share_page(self):
        f = make_file(self.owner, is_shared=True, share_type=File.SHARE_OPEN)
        resp = self.client.get(reverse('shared-file', args=[f.share_token]))
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'share.html')

    def test_non_shared_file_returns_404(self):
        f = make_file(self.owner, is_shared=False)
        resp = self.client.get(reverse('shared-file', args=[f.share_token]))
        self.assertEqual(resp.status_code, 404)

    def test_password_protected_without_session_shows_password_form(self):
        f = make_file(self.owner, is_shared=True, share_type=File.SHARE_PASSWORD,
                      share_password=make_password('secret'))
        resp = self.client.get(reverse('shared-file', args=[f.share_token]))
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'share_password.html')

    def test_password_protected_with_valid_session_renders_share(self):
        f = make_file(self.owner, is_shared=True, share_type=File.SHARE_PASSWORD,
                      share_password=make_password('secret'))
        session = self.client.session
        session[f'share_ok_{f.share_token}'] = True
        session.save()
        resp = self.client.get(reverse('shared-file', args=[f.share_token]))
        self.assertTemplateUsed(resp, 'share.html')

    def test_post_correct_password_sets_session_and_redirects(self):
        f = make_file(self.owner, is_shared=True, share_type=File.SHARE_PASSWORD,
                      share_password=make_password('secret'))
        resp = self.client.post(reverse('shared-file', args=[f.share_token]), {'password': 'secret'})
        self.assertRedirects(resp, reverse('shared-file', args=[f.share_token]))
        self.assertTrue(self.client.session.get(f'share_ok_{f.share_token}'))

    def test_post_wrong_password_shows_error(self):
        f = make_file(self.owner, is_shared=True, share_type=File.SHARE_PASSWORD,
                      share_password=make_password('secret'))
        resp = self.client.post(reverse('shared-file', args=[f.share_token]), {'password': 'wrong'})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Неверный пароль')


# ── Shared file download ──────────────────────────────────────────────────────

@patch('apps.files.views.get_presigned_download_url', return_value='http://minio/dl')
class SharedFileDownloadViewTest(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username='o@o.com', email='o@o.com', password='pass12345',
        )

    def test_open_file_redirects_to_presigned_url(self, mock_url):
        f = make_file(self.owner, is_shared=True, share_type=File.SHARE_OPEN)
        resp = self.client.get(reverse('shared-file-download', args=[f.share_token]))
        self.assertRedirects(resp, 'http://minio/dl', fetch_redirect_response=False)

    def test_password_file_without_session_redirects_to_share(self, mock_url):
        f = make_file(self.owner, is_shared=True, share_type=File.SHARE_PASSWORD,
                      share_password=make_password('secret'))
        resp = self.client.get(reverse('shared-file-download', args=[f.share_token]))
        self.assertRedirects(resp, reverse('shared-file', args=[f.share_token]))
        mock_url.assert_not_called()

    def test_password_file_with_session_redirects_to_presigned_url(self, mock_url):
        f = make_file(self.owner, is_shared=True, share_type=File.SHARE_PASSWORD,
                      share_password=make_password('secret'))
        session = self.client.session
        session[f'share_ok_{f.share_token}'] = True
        session.save()
        resp = self.client.get(reverse('shared-file-download', args=[f.share_token]))
        self.assertRedirects(resp, 'http://minio/dl', fetch_redirect_response=False)

    def test_non_shared_file_returns_404(self, mock_url):
        f = make_file(self.owner, is_shared=False)
        resp = self.client.get(reverse('shared-file-download', args=[f.share_token]))
        self.assertEqual(resp.status_code, 404)
