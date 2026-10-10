import hashlib, hmac, re
from cryptography.fernet import Fernet
from app.config import settings

_fernet = Fernet(settings.encryption_key.encode())

def encrypt_text(plain: str) -> bytes:
    return _fernet.encrypt(plain.encode("utf-8"))

def decrypt_text(token: bytes) -> str:
    return _fernet.decrypt(token).decode("utf-8")

def hash_phone(phone: str) -> str:
    digits = re.sub(r"\D", "", phone)
    return hmac.new(settings.hash_pepper.encode(), 
                    digits.encode(), 
                    hashlib.sha256).hexdigest()

