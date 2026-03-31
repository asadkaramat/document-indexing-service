from cryptography.fernet import Fernet


def decrypt(data: bytes, key: str) -> bytes:
    return Fernet(key.encode()).decrypt(data)
