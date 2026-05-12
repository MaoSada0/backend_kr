from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.shortcuts import redirect, render
from django.views import View


class HomeView(View):
    def get(self, request):
        if request.user.is_authenticated:
            return redirect('dashboard')
        return redirect('login')


class LoginView(View):
    def get(self, request):
        if request.user.is_authenticated:
            return redirect('dashboard')
        return render(request, 'login.html')

    def post(self, request):
        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password', '')
        user = authenticate(request, email=email, password=password)
        if user:
            login(request, user)
            return redirect('dashboard')
        return render(request, 'login.html', {
            'error': 'Неверный email или пароль',
            'email': email,
        })


class RegisterView(View):
    def get(self, request):
        if request.user.is_authenticated:
            return redirect('dashboard')
        return render(request, 'register.html')

    def post(self, request):
        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password', '')
        password_confirm = request.POST.get('password_confirm', '')

        errors = {}
        if not email or '@' not in email:
            errors['email'] = 'Введите корректный email'
        elif User.objects.filter(email__iexact=email).exists():
            errors['email'] = 'Пользователь с таким email уже существует'

        if len(password) < 8:
            errors['password'] = 'Минимум 8 символов'
        elif password != password_confirm:
            errors['password_confirm'] = 'Пароли не совпадают'

        if errors:
            return render(request, 'register.html', {'errors': errors, 'email': email})

        user = User.objects.create_user(username=email, email=email, password=password)
        login(request, user)
        return redirect('dashboard')


class LogoutView(View):
    def post(self, request):
        logout(request)
        return redirect('login')
