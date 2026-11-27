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
