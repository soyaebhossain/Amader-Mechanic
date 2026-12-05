"""Settings used by the pytest suite: safe defaults so tests run without a .env file."""
import os

os.environ.setdefault('SECRET_KEY', 'test-only-secret-key-that-is-long-enough-for-hs256')
os.environ.setdefault('DEBUG', 'False')
os.environ.setdefault('SECURE_SSL_REDIRECT', 'False')

from config.settings import *  # noqa: E402,F401,F403

PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']
STORAGES['staticfiles'] = {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'}  # noqa: F405
CELERY_TASK_ALWAYS_EAGER = True
