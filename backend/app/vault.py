"""The credential vault: merchant connection secrets encrypted with AES-256-GCM under a
master key from the environment (CREDENTIALS_MASTER_KEY), so that a database leak alone
does not expose them.

A sealed secret is bound to its context (whose secret it is), so a sealed value copied to
another operator's row does not open there.
"""

import base64
import binascii
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# Format of a sealed secret: version byte, 12-byte nonce, ciphertext with its GCM tag. The
# version leaves room to rotate the master key later.
_VERSION = b"\x01"
_NONCE_BYTES = 12

KEY_HELP = (
    "CREDENTIALS_MASTER_KEY must be 32 random bytes, base64-encoded. Generate one with: "
    'python -c "import base64, os; print(base64.b64encode(os.urandom(32)).decode())"'
)


class VaultLocked(Exception):
    """No master key is configured, so secrets can be neither stored nor read."""


class VaultError(Exception):
    """A sealed secret could not be opened (another key, another context, or damaged)."""


class Vault:
    def __init__(self, master_key: str) -> None:
        """An empty key gives a locked vault (the service still starts); a malformed one is
        refused at start, so a typo is not found only when an operator saves cookies."""
        self._aead: AESGCM | None = None
        if not master_key:
            return
        try:
            key = base64.b64decode(master_key, validate=True)
        except binascii.Error as error:
            raise ValueError(KEY_HELP) from error
        if len(key) != 32:
            raise ValueError(KEY_HELP)
        self._aead = AESGCM(key)

    def _key(self) -> AESGCM:
        if self._aead is None:
            raise VaultLocked("CREDENTIALS_MASTER_KEY is not set")
        return self._aead

    def seal(self, secret: bytes, *, context: str) -> bytes:
        nonce = os.urandom(_NONCE_BYTES)
        return _VERSION + nonce + self._key().encrypt(nonce, secret, context.encode())

    def open(self, sealed: bytes, *, context: str) -> bytes:
        aead = self._key()
        if sealed[:1] != _VERSION:
            raise VaultError("unknown secret format")
        nonce = sealed[1 : 1 + _NONCE_BYTES]
        try:
            return aead.decrypt(nonce, sealed[1 + _NONCE_BYTES :], context.encode())
        except (InvalidTag, ValueError) as error:  # ValueError: too short to hold a nonce
            raise VaultError("the secret does not open with this key and context") from error
