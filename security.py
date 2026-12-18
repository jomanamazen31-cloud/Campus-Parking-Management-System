"""Password hashing, encrypted document storage, external SIS/HR interface."""
import hashlib, hmac, os, uuid
from abc import ABC, abstractmethod
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    salt = bytes.fromhex(stored.split("$")[0])
    return hmac.compare_digest(hash_password(password, salt), stored)


class DocumentStore:
    """AES-256 at rest (Constraint 2)."""
    SIGNATURES = {".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff", ".png": b"\x89PNG", ".pdf": b"%PDF"}
    MAX_BYTES = 5 * 1024 * 1024

    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        key_file = self.folder / "key.bin"      # prototype only: keep keys elsewhere in production
        if not key_file.exists():
            key_file.write_bytes(AESGCM.generate_key(bit_length=256))
        self.cipher = AESGCM(key_file.read_bytes())

    def save(self, source: str) -> str:
        path = Path(source)
        signature = self.SIGNATURES.get(path.suffix.lower())
        if not signature or not path.is_file():
            raise ValueError("Licence photo must be an existing JPG, PNG or PDF file.")
        if path.stat().st_size > self.MAX_BYTES:
            raise ValueError("Licence file exceeds 5 MB.")
        data = path.read_bytes()
        if not data.startswith(signature):
            raise ValueError("File content does not match its type.")
        nonce = os.urandom(12)
        name = uuid.uuid4().hex + ".enc"
        (self.folder / name).write_bytes(nonce + self.cipher.encrypt(nonce, data, None))
        return name


class UniversityDirectory(ABC):
    """SIS/HR is external (out of scope): returns 'student', 'staff' or None if inactive."""
    @abstractmethod
    def active_role(self, user_id: str) -> str | None: ...


class FakeDirectory(UniversityDirectory):
    def __init__(self, records=None):
        self.records = records or {"20250001": "student", "90001": "staff"}

    def active_role(self, user_id):
        return self.records.get(user_id)
