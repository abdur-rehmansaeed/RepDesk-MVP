"""Encrypts the WhatsApp secrets kept in the database, with ENCRYPTION_KEY."""

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings
from app.core.errors import AppError


def encrypt(value: str) -> bytes:
    return Fernet(settings.encryption_key.get_secret_value()).encrypt(value.encode())


def decrypt(value: bytes) -> str:
    try:
        return Fernet(settings.encryption_key.get_secret_value()).decrypt(bytes(value)).decode()
    except InvalidToken as error:
        raise AppError(409, "The saved WhatsApp secret cannot be read. Enter it again.") from error
