import uuid
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import Client, TestCase, override_settings
from django.urls import reverse


@override_settings(STATICFILES_STORAGE='django.contrib.staticfiles.storage.StaticFilesStorage')
class EmailBackendTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='user@example.com',
            email='user@example.com',
            password='securepass1',
        )

    def test_login_with_correct_credentials(self):
        c = Client()
        resp = c.post(reverse('login'), {'email': 'user@example.com', 'password': 'securepass1'})
        self.assertRedirects(resp, reverse('dashboard'))

    def test_login_case_insensitive_email(self):
        c = Client()
        resp = c.post(reverse('login'), {'email': 'USER@EXAMPLE.COM', 'password': 'securepass1'})
        self.assertRedirects(resp, reverse('dashboard'))

    def test_login_wrong_password(self):
        c = Client()
        resp = c.post(reverse('login'), {'email': 'user@example.com', 'password': 'wrongpass'})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Неверный')

    def test_login_nonexistent_email(self):
        c = Client()
        resp = c.post(reverse('login'), {'email': 'nobody@example.com', 'password': 'pass'})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Неверный')


@override_settings(STATICFILES_STORAGE='django.contrib.staticfiles.storage.StaticFilesStorage')
class LoginViewTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='a@b.com', email='a@b.com', password='pass12345',
        )

    def test_get_renders_login_page(self):
        resp = self.client.get(reverse('login'))
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'login.html')

    def test_get_authenticated_redirects_to_dashboard(self):
        self.client.force_login(self.user)
        resp = self.client.get(reverse('login'))
        self.assertRedirects(resp, reverse('dashboard'))

    def test_post_valid_logs_in(self):
        resp = self.client.post(reverse('login'), {'email': 'a@b.com', 'password': 'pass12345'})
        self.assertRedirects(resp, reverse('dashboard'))
        self.assertTrue(resp.wsgi_request.user.is_authenticated)

    def test_post_invalid_stays_on_login(self):
        resp = self.client.post(reverse('login'), {'email': 'a@b.com', 'password': 'wrong'})
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.wsgi_request.user.is_authenticated)


@override_settings(STATICFILES_STORAGE='django.contrib.staticfiles.storage.StaticFilesStorage')
class RegisterViewTest(TestCase):
    def test_get_renders_register_page(self):
        resp = self.client.get(reverse('register'))
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'register.html')

    def test_get_authenticated_redirects(self):
        user = User.objects.create_user(username='x@x.com', email='x@x.com', password='p1234567')
        self.client.force_login(user)
        resp = self.client.get(reverse('register'))
        self.assertRedirects(resp, reverse('dashboard'))

    def test_post_valid_creates_user_and_logs_in(self):
        resp = self.client.post(reverse('register'), {
            'email': 'new@example.com',
            'password': 'strongpass1',
            'password_confirm': 'strongpass1',
        })
        self.assertRedirects(resp, reverse('dashboard'))
        self.assertTrue(User.objects.filter(email='new@example.com').exists())

    def test_post_duplicate_email_shows_error(self):
        User.objects.create_user(username='dup@example.com', email='dup@example.com', password='p1234567')
        resp = self.client.post(reverse('register'), {
            'email': 'dup@example.com',
            'password': 'strongpass1',
            'password_confirm': 'strongpass1',
        })
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'уже существует')

    def test_post_invalid_email_shows_error(self):
        resp = self.client.post(reverse('register'), {
            'email': 'notanemail',
            'password': 'strongpass1',
            'password_confirm': 'strongpass1',
        })
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'корректный email')

    def test_post_short_password_shows_error(self):
        resp = self.client.post(reverse('register'), {
            'email': 'ok@example.com',
            'password': 'short',
            'password_confirm': 'short',
        })
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, '8')

    def test_post_password_mismatch_shows_error(self):
        resp = self.client.post(reverse('register'), {
            'email': 'ok@example.com',
            'password': 'strongpass1',
            'password_confirm': 'differentpass',
        })
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'совпадают')


class LogoutViewTest(TestCase):
    def test_post_logs_out_and_redirects(self):
        user = User.objects.create_user(username='u@u.com', email='u@u.com', password='p1234567')
        self.client.force_login(user)
        resp = self.client.post(reverse('logout'))
        self.assertRedirects(resp, reverse('login'))
        self.assertFalse(resp.wsgi_request.user.is_authenticated)
