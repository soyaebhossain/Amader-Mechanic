import os
from datetime import timedelta
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Load backend/.env if present (real environment variables always win)
try:
    import environ
    environ.Env.read_env(BASE_DIR / '.env', overwrite=False)
except ImportError:  # pragma: no cover
    pass


def env_bool(name, default=False):
    return os.environ.get(name, str(default)).strip().lower() in ('true', '1', 't', 'yes')


def env_list(name, default=''):
    return [item.strip() for item in os.environ.get(name, default).split(',') if item.strip()]


# Safe by default: DEBUG is off unless explicitly enabled (see .env.example for local dev)
DEBUG = env_bool('DEBUG', False)

SECRET_KEY = os.environ.get('SECRET_KEY', '')
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = 'insecure-local-dev-only-key'
    else:
        raise ImproperlyConfigured('SECRET_KEY environment variable must be set when DEBUG is off.')

ALLOWED_HOSTS = env_list('ALLOWED_HOSTS', 'localhost,127.0.0.1' if not DEBUG else '*')
CSRF_TRUSTED_ORIGINS = env_list('CSRF_TRUSTED_ORIGINS')

AUTH_USER_MODEL = 'accounts.User'

# Auto-detect Windows GDAL and GEOS if present (e.g. from bundled wheels or OSGeo4W)
if os.name == 'nt':
    try:
        import sys
        # Check venv site-packages fiona.libs or shapely.libs
        site_packages = Path(sys.prefix) / 'Lib' / 'site-packages'
        fiona_libs = site_packages / 'fiona.libs'
        if fiona_libs.exists():
            os.add_dll_directory(str(fiona_libs))
            gdal_candidates = list(fiona_libs.glob('gdal*.dll'))
            if gdal_candidates:
                GDAL_LIBRARY_PATH = str(gdal_candidates[0])
            geos_candidates = list(fiona_libs.glob('geos_c*.dll'))
            if geos_candidates:
                GEOS_LIBRARY_PATH = str(geos_candidates[0])
    except Exception:
        pass

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.gis',  # PostGIS Support
    'corsheaders',
    'rest_framework',
    'rest_framework_simplejwt',
    'drf_spectacular',
    
    # Local domain apps
    'apps.accounts',
    'apps.roles_permissions',
    'apps.vehicles',
    'apps.service_catalog',
    'apps.providers',
    'apps.service_requests',
    'apps.dispatch',
    'apps.pricing_quotes',
    'apps.payments',
    'apps.financial_ledger',
    'apps.notifications',
    'apps.backoffice',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'
ASGI_APPLICATION = 'config.asgi.application'

DATABASES = {
    'default': {
        'ENGINE': os.environ.get('DB_ENGINE', 'django.contrib.gis.db.backends.postgis'),
        'NAME': os.environ.get('POSTGRES_DB', 'roadside_assistance_bd'),
        'USER': os.environ.get('POSTGRES_USER', 'postgres'),
        'PASSWORD': os.environ.get('POSTGRES_PASSWORD', ''),
        'HOST': os.environ.get('POSTGRES_HOST', 'localhost'),
        'PORT': os.environ.get('POSTGRES_PORT', '5432'),
    }
}

# Hosted Postgres (Neon, Railway, ...) hands out a single URL. When set, it wins
# over the POSTGRES_* variables. Query params such as sslmode are passed to libpq.
DATABASE_URL = os.environ.get('DATABASE_URL', '').strip()
if DATABASE_URL:
    from urllib.parse import parse_qsl, unquote, urlsplit

    _db = urlsplit(DATABASE_URL)
    DATABASES['default'].update({
        'NAME': unquote(_db.path.lstrip('/')),
        'USER': unquote(_db.username or ''),
        'PASSWORD': unquote(_db.password or ''),
        'HOST': _db.hostname or '',
        'PORT': str(_db.port or 5432),
        'OPTIONS': dict(parse_qsl(_db.query)),
    })
    # A transaction-mode pooler (e.g. Neon's "-pooler" host) can't keep
    # server-side cursors open between statements.
    if '-pooler' in (_db.hostname or ''):
        DATABASES['default']['DISABLE_SERVER_SIDE_CURSORS'] = True

DATABASES['default']['CONN_MAX_AGE'] = int(os.environ.get('DB_CONN_MAX_AGE', '60'))
DATABASES['default']['CONN_HEALTH_CHECKS'] = True

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

REST_FRAMEWORK = {
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework_simplejwt.authentication.JWTAuthentication',
        'rest_framework.authentication.SessionAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_THROTTLE_RATES': {
        'otp_request': os.environ.get('OTP_REQUEST_RATE', '5/hour'),
        'otp_verify': os.environ.get('OTP_VERIFY_RATE', '20/hour'),
    },
}

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=int(os.environ.get('JWT_ACCESS_MINUTES', '30'))),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=int(os.environ.get('JWT_REFRESH_DAYS', '30'))),
    'ROTATE_REFRESH_TOKENS': True,
    'UPDATE_LAST_LOGIN': True,
    'USER_ID_FIELD': 'id',
    'USER_ID_CLAIM': 'user_id',
}

# CORS: comma separated list of web front-end origins allowed to call the API
CORS_ALLOWED_ORIGINS = env_list(
    'CORS_ALLOWED_ORIGINS',
    'http://localhost:3005,http://localhost:3001' if DEBUG else '',
)

# Login OTP. When DEBUG is on and OTP_DEBUG_ECHO is set, the code is returned in the
# API response so the apps can be tested without a real SMS gateway.
OTP_DEBUG_ECHO = DEBUG and env_bool('OTP_DEBUG_ECHO', False)

# Production hardening (only when DEBUG is off)
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_SSL_REDIRECT = env_bool('SECURE_SSL_REDIRECT', True)
    SECURE_REDIRECT_EXEMPT = [r'^healthz/$']
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.environ.get('SECURE_HSTS_SECONDS', '31536000'))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = 'DENY'

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {'console': {'class': 'logging.StreamHandler'}},
    'root': {'handlers': ['console'], 'level': os.environ.get('LOG_LEVEL', 'INFO')},
}

SPECTACULAR_SETTINGS = {
    'TITLE': 'Roadside Assistance BD API',
    'DESCRIPTION': 'Modular Monolith API for roadside breakdown recovery in Bangladesh',
    'VERSION': '1.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
}

LANGUAGE_CODE = 'bn-bd'
TIME_ZONE = 'Asia/Dhaka'
USE_I18N = True
USE_TZ = True
STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage'},
}
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Cache Configuration
if os.environ.get('USE_REDIS_CACHE', 'False').lower() in ('true', '1'):
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.redis.RedisCache',
            'LOCATION': os.environ.get('REDIS_URL', 'redis://localhost:6379/1'),
        }
    }
else:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            'LOCATION': 'roadside-dev-cache',
        }
    }

# General API Base
BACKEND_API_BASE_URL = os.environ.get('BACKEND_API_BASE_URL', 'http://localhost:8000')

# bKash Gateway Settings
BKASH_BASE_URL = os.environ.get('BKASH_BASE_URL', 'https://tokenized.sandbox.bka.sh/v1.2.0-beta')
BKASH_APP_KEY = os.environ.get('BKASH_APP_KEY', 'sandbox_app_key_placeholder')
BKASH_APP_SECRET = os.environ.get('BKASH_APP_SECRET', 'sandbox_app_secret_placeholder')
BKASH_USERNAME = os.environ.get('BKASH_USERNAME', 'sandbox_user')
BKASH_PASSWORD = os.environ.get('BKASH_PASSWORD', 'sandbox_pass')

# SSLCommerz Gateway Settings
SSLCOMMERZ_STORE_ID = os.environ.get('SSLCOMMERZ_STORE_ID', 'testbox')
SSLCOMMERZ_STORE_PASSWORD = os.environ.get('SSLCOMMERZ_STORE_PASSWORD', 'testbox@ssl')
SSLCOMMERZ_IS_SANDBOX = os.environ.get('SSLCOMMERZ_IS_SANDBOX', 'True').lower() in ('true', '1', 't')

# Nagad Gateway Settings
NAGAD_MERCHANT_ID = os.environ.get("NAGAD_MERCHANT_ID", "683002007104225")
NAGAD_BASE_URL = os.environ.get("NAGAD_BASE_URL", "http://sandbox.mynagad.com:10080/remote-payment-gateway-1.0")
NAGAD_SERVER_IP = os.environ.get("NAGAD_SERVER_IP", "103.100.102.1")
NAGAD_MERCHANT_PRIVATE_KEY = os.environ.get(
    "NAGAD_MERCHANT_PRIVATE_KEY",
    "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA0...\n-----END RSA PRIVATE KEY-----"
)
NAGAD_PGW_PUBLIC_KEY = os.environ.get(
    "NAGAD_PGW_PUBLIC_KEY",
    "-----BEGIN PUBLIC KEY-----\nMIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8A...\n-----END PUBLIC KEY-----"
)

# SMS Gateway Configurations
ACTIVE_SMS_GATEWAY = os.environ.get('ACTIVE_SMS_GATEWAY', 'GREENWEB')
GREENWEB_SMS_TOKEN = os.environ.get('GREENWEB_SMS_TOKEN', 'mock_greenweb_token')
BULKSMSBD_API_KEY = os.environ.get('BULKSMSBD_API_KEY', 'mock_bulksmsbd_key')
BULKSMSBD_SENDER_ID = os.environ.get('BULKSMSBD_SENDER_ID', 'AmaderMech')

# Celery task execution mode (always eager in dev/tests if worker is not running)
CELERY_TASK_ALWAYS_EAGER = env_bool('CELERY_ALWAYS_EAGER', True)
CELERY_BROKER_URL = os.environ.get('CELERY_BROKER_URL', os.environ.get('REDIS_URL', 'redis://localhost:6379/0'))
CELERY_RESULT_BACKEND = os.environ.get('CELERY_RESULT_BACKEND', CELERY_BROKER_URL)
CELERY_TIMEZONE = TIME_ZONE

# bKash B2C Disbursement Settings
BKASH_B2C_BASE_URL = os.environ.get('BKASH_B2C_BASE_URL', 'https://b2c.sandbox.bka.sh/v1.0')
BKASH_B2C_USERNAME = os.environ.get('BKASH_B2C_USERNAME', 'sandbox_b2c_user')
BKASH_B2C_PASSWORD = os.environ.get('BKASH_B2C_PASSWORD', 'sandbox_b2c_pass')
BKASH_B2C_APP_KEY = os.environ.get('BKASH_B2C_APP_KEY', 'sandbox_b2c_app_key')
BKASH_B2C_APP_SECRET = os.environ.get('BKASH_B2C_APP_SECRET', 'sandbox_b2c_app_secret')
