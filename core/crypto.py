"""Fernet encrypt/decrypt for hidden (private) verification answers.

Only claims and security views should ever call decrypt_answer(). Public and
owner-facing item views must never import this module.
"""

from cryptography.fernet import Fernet
from django.conf import settings


def _fernet():
    key = settings.FERNET_KEY
    if not key:
        raise RuntimeError('FERNET_KEY is not set in the environment.')
    return Fernet(key.encode() if isinstance(key, str) else key)


def encrypt_answer(plain_text):
    return _fernet().encrypt(plain_text.encode('utf-8'))


def decrypt_answer(token):
    data = bytes(token)
    return _fernet().decrypt(data).decode('utf-8')
