import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

# Секреттер кодго жазылбайт: алар айлана-чөйрө өзгөрмөлөрүнөн (environment variables) окулат.
# Тизмеси .env.example файлында.
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "dev-only-insecure-key-change-me"
    else:
        raise ImproperlyConfigured("DJANGO_DEBUG=0 болгондо DJANGO_SECRET_KEY коюлушу керек")

ALLOWED_HOSTS = [h.strip() for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "*" if DEBUG else "").split(",") if h.strip()]
INSTALLED_APPS = ["django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
                  "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles", "core"]
MIDDLEWARE = ["django.middleware.security.SecurityMiddleware", "django.contrib.sessions.middleware.SessionMiddleware",
              "django.middleware.common.CommonMiddleware", "django.middleware.csrf.CsrfViewMiddleware",
              "django.contrib.auth.middleware.AuthenticationMiddleware", "core.middleware.Presence", "django.contrib.messages.middleware.MessageMiddleware"]
ROOT_URLCONF = "config.urls"
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True,
              "OPTIONS": {"context_processors": ["django.template.context_processors.request",
                          "django.contrib.auth.context_processors.auth", "django.contrib.messages.context_processors.messages", "core.context.role"]}}]
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}
LANGUAGE_CODE = "ru"
TIME_ZONE = "Asia/Bishkek"
USE_TZ = True
STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_URL = "landing"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "landing"

TEACHER_CODE = os.environ.get("TEACHER_CODE", "")   # код для регистрации преподавателей
if not TEACHER_CODE:
    if DEBUG:
        TEACHER_CODE = "dev-teacher-code"
    else:
        raise ImproperlyConfigured("DJANGO_DEBUG=0 болгондо TEACHER_CODE коюлушу керек")
CERT_POINTS = 300             # баллов за год для сертификата
LESSON_POINTS = 20            # баллов за каждое сданное занятие
SPEED_BONUS = {1: 10, 2: 5, 3: 3}   # бонус тем, кто сдал первым, вторым, третьим
LEVELS = [(0, "Новичок"), (100, "Переписчик"), (300, "Писец"), (600, "Мастер"), (1000, "Хранитель кода")]
PRIZES = {1: "Главный приз года (укажите в settings.py)", 2: "Приз за 2 место", 3: "Приз за 3 место"}

SESSION_COOKIE_AGE = 60 * 60 * 24 * 365   # вход запоминается на год
SESSION_SAVE_EVERY_REQUEST = True
