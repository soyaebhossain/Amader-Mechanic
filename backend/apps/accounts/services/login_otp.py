"""Phone number + SMS OTP login.

Codes are kept only as a salted hash in the cache, expire after a few minutes,
allow a limited number of wrong guesses and cannot be re-sent too quickly.
"""
import hashlib
import hmac
import logging
import secrets

from django.conf import settings
from django.core.cache import cache

from apps.notifications.services.sms_formatter import SMSFormatter
from apps.notifications.tasks import send_transactional_sms_task
from apps.notifications.templates.sms_templates import render_sms_template

logger = logging.getLogger(__name__)


class LoginOTPError(Exception):
    """Raised with a user facing (Bangla) message when OTP request/verification fails."""


class LoginOTPService:
    OTP_TTL_SECONDS = 300
    MAX_ATTEMPTS = 5
    RESEND_COOLDOWN = 60

    @staticmethod
    def normalize_phone(raw_phone: str) -> str:
        try:
            return SMSFormatter.normalize_bd_phone(raw_phone or '')
        except ValueError:
            raise LoginOTPError('সঠিক বাংলাদেশি মোবাইল নম্বর দিন (যেমন 01711223344)।')

    @staticmethod
    def _otp_key(phone: str) -> str:
        return f'login_otp:{phone}'

    @staticmethod
    def _cooldown_key(phone: str) -> str:
        return f'login_otp_cooldown:{phone}'

    @staticmethod
    def _hash(phone: str, code: str) -> str:
        return hmac.new(settings.SECRET_KEY.encode(), f'{phone}:{code}'.encode(), hashlib.sha256).hexdigest()

    @classmethod
    def request_code(cls, raw_phone: str, lang: str = 'bn-BD') -> dict:
        phone = cls.normalize_phone(raw_phone)

        if not cache.add(cls._cooldown_key(phone), '1', timeout=cls.RESEND_COOLDOWN):
            raise LoginOTPError(f'নতুন কোড পাঠানোর আগে {cls.RESEND_COOLDOWN} সেকেন্ড অপেক্ষা করুন।')

        code = f'{secrets.randbelow(1_000_000):06d}'
        cache.set(
            cls._otp_key(phone),
            {'hash': cls._hash(phone, code), 'attempts_left': cls.MAX_ATTEMPTS},
            timeout=cls.OTP_TTL_SECONDS,
        )

        message = render_sms_template(
            template_key='OTP_VERIFICATION',
            lang=lang if lang in ('bn-BD', 'en') else 'bn-BD',
            otp=code,
            minutes=cls.OTP_TTL_SECONDS // 60,
        )
        try:
            send_transactional_sms_task.delay(phone=phone, message=message, template_key='OTP_VERIFICATION')
        except Exception:  # gateway failures must not leak details to the client
            logger.exception('Failed to queue login OTP SMS for %s', phone[:6])

        result = {
            'phone_number': phone,
            'masked_phone': f'{phone[:7]}****{phone[-3:]}',
            'expires_in_seconds': cls.OTP_TTL_SECONDS,
            'resend_after_seconds': cls.RESEND_COOLDOWN,
        }
        if getattr(settings, 'OTP_DEBUG_ECHO', False):
            result['debug_otp'] = code
        return result

    @classmethod
    def verify_code(cls, raw_phone: str, code: str) -> str:
        """Returns the normalized phone number when the code is correct."""
        phone = cls.normalize_phone(raw_phone)
        key = cls._otp_key(phone)
        data = cache.get(key)
        if not data:
            raise LoginOTPError('কোডের মেয়াদ শেষ হয়ে গেছে। নতুন কোড নিন।')

        if not hmac.compare_digest(cls._hash(phone, (code or '').strip()), data['hash']):
            data['attempts_left'] -= 1
            if data['attempts_left'] <= 0:
                cache.delete(key)
                raise LoginOTPError('অনেকবার ভুল কোড দেওয়া হয়েছে। নতুন কোড নিন।')
            cache.set(key, data, timeout=cls.OTP_TTL_SECONDS)
            raise LoginOTPError(f'ভুল কোড। আর {data["attempts_left"]} বার চেষ্টা করতে পারবেন।')

        cache.delete(key)
        return phone
