from cryptography.fernet import Fernet


class EncryptionService:
    def encrypt(self, data: bytes, key: str) -> bytes:
        return Fernet(key.encode()).encrypt(data)

    def decrypt(self, data: bytes, key: str) -> bytes:
        return Fernet(key.encode()).decrypt(data)


encryption_service = EncryptionService()
