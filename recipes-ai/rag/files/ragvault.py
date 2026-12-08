# SPDX-License-Identifier: MIT
"""ragvault: an encrypted folder for a rag index and saved conversations.

For devices where the storage may be lost or inspected (removable drives): the index and
the conversations are only ever written encrypted; while in use, the index is decrypted
into a RAM file system (e.g. /run, tmpfs) and never written in clear text to the drive.

Layout of a vault directory:
  vault.hdr            JSON: format, KDF parameters, salt, and an encrypted check value
  index.enc            the SQLite search index (see load_index / save_index)
  conversations/*.enc  one file per conversation (JSON list of turns, see Conversations)

Every file is  b"RGV1" | 12-byte random nonce | AES-256-GCM(ciphertext + 16-byte tag).
The file's name (relative to the vault) is the GCM associated data, so files cannot be
swapped or renamed without detection. The key is derived from the passphrase with scrypt
and is kept in memory only; nothing about the passphrase is stored except the salt.
Documents themselves are not touched: they stay readable on any computer.
"""

import hashlib
import json
import os
import sqlite3
import time

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"RGV1"
MAGICS = (MAGIC, b"AEV1")  # AEV1: the same format, written by AirEnclave Vault 0.1 test builds
HEADER = "vault.hdr"
CHECK = b"ragvault-check-v1"
CHECKS = (CHECK, b"airenclave-vault-check-v1")  # the second: vaults from AirEnclave 0.1 test builds
# scrypt: 64 MiB of memory, ~0.2-0.5 s on a laptop (slows down guessing the passphrase)
KDF = {"name": "scrypt", "n": 2 ** 16, "r": 8, "p": 1}
MIN_PASSPHRASE = 8


class VaultError(Exception):
    pass


class WrongPassphrase(VaultError):
    pass


def _derive(passphrase, salt, kdf):
    if kdf.get("name") != "scrypt":
        raise VaultError("unknown key derivation %r" % kdf.get("name"))
    n, r, p = int(kdf["n"]), int(kdf["r"]), int(kdf["p"])
    return hashlib.scrypt(passphrase.encode("utf-8"), salt=salt, n=n, r=r, p=p,
                          maxmem=256 * 1024 * 1024, dklen=32)


def _fsync_dir(path):
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def _write_atomic(path, data):
    """Write to a temporary file, flush it to the drive, then rename over the old file."""
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    _fsync_dir(os.path.dirname(path))


class Vault:
    def __init__(self, root):
        self.root = root
        self._key = None

    # ---- state
    def exists(self):
        return os.path.exists(os.path.join(self.root, HEADER))

    @property
    def unlocked(self):
        return self._key is not None

    def lock(self):
        self._key = None

    # ---- create / unlock
    def create(self, passphrase):
        if self.exists():
            raise VaultError("a vault already exists on this drive")
        if len(passphrase) < MIN_PASSPHRASE:
            raise VaultError("the passphrase needs at least %d characters" % MIN_PASSPHRASE)
        os.makedirs(os.path.join(self.root, "conversations"), exist_ok=True)
        salt = os.urandom(16)
        key = _derive(passphrase, salt, KDF)
        self._key = key
        hdr = {"format": "ragvault", "version": 1, "cipher": "AES-256-GCM",
               "kdf": dict(KDF, salt=salt.hex()),
               "check": self._seal(CHECK, HEADER).hex()}
        _write_atomic(os.path.join(self.root, HEADER), (json.dumps(hdr, indent=1) + "\n").encode())

    def unlock(self, passphrase):
        try:
            with open(os.path.join(self.root, HEADER), "rb") as f:
                hdr = json.loads(f.read().decode())
            kdf = hdr["kdf"]
            salt = bytes.fromhex(kdf["salt"])
            check = bytes.fromhex(hdr["check"])
        except (OSError, ValueError, KeyError) as e:
            raise VaultError("the vault header is damaged: %s" % e)
        key = _derive(passphrase, salt, kdf)
        try:
            ok = self._open(check, HEADER, key) in CHECKS
        except VaultError:
            ok = False
        if not ok:
            raise WrongPassphrase("wrong passphrase")
        self._key = key

    # ---- encryption
    def _seal(self, data, name, key=None):
        nonce = os.urandom(12)
        return MAGIC + nonce + AESGCM(key or self._key).encrypt(nonce, data, name.encode())

    def _open(self, blob, name, key=None):
        if blob[:4] not in MAGICS or len(blob) < 4 + 12 + 16:
            raise VaultError("%s is not a vault file" % name)
        try:
            return AESGCM(key or self._key).decrypt(blob[4:16], blob[16:], name.encode())
        except InvalidTag:
            raise VaultError("%s failed authentication (damaged or modified)" % name)

    def _need_key(self):
        if self._key is None:
            raise VaultError("the vault is locked")

    # ---- files
    def write(self, name, data):
        self._need_key()
        path = os.path.join(self.root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        _write_atomic(path, self._seal(data, name))

    def read(self, name):
        """The decrypted file, or None when it does not exist."""
        self._need_key()
        try:
            with open(os.path.join(self.root, name), "rb") as f:
                blob = f.read()
        except FileNotFoundError:
            return None
        return self._open(blob, name)

    def remove(self, name):
        try:
            os.remove(os.path.join(self.root, name))
        except FileNotFoundError:
            pass

    def list(self, folder):
        try:
            names = os.listdir(os.path.join(self.root, folder))
        except FileNotFoundError:
            return []
        return sorted(folder + "/" + n for n in names if n.endswith(".enc"))


# --------------------------------------------------------------------------- index

def wipe_index(ram_path):
    """Remove a decrypted index (and its SQLite side files) from RAM."""
    for suffix in ("", "-wal", "-shm", ".save"):
        try:
            os.remove(ram_path + suffix)
        except FileNotFoundError:
            pass


def load_index(vault, ram_path):
    """Decrypt the vault's index to ram_path (a tmpfs path, mode 0600), for ragcore.Rag(cfg,
    ram_path). Returns False when the vault has no index yet (Rag then creates an empty one)."""
    d = os.path.dirname(ram_path)
    os.makedirs(d, mode=0o700, exist_ok=True)
    wipe_index(ram_path)
    data = vault.read("index.enc")
    if data is None:
        return False
    fd = os.open(ram_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    return True


def save_index(vault, rag):
    """Write the index of an open ragcore.Rag to the vault, encrypted. A consistent copy is
    taken with SQLite's backup API (including what is still in the WAL)."""
    tmp = rag.index_path + ".save"
    dst = sqlite3.connect(tmp)
    try:
        with rag.lock:
            rag.db.backup(dst)
    finally:
        dst.close()
    try:
        with open(tmp, "rb") as f:
            data = f.read()
    finally:
        os.remove(tmp)
    vault.write("index.enc", data)


# --------------------------------------------------------------------------- conversations

class Conversations:
    """Saved conversations: one encrypted JSON file per conversation, a list of turns
    {"t": time, "q": question, "a": answer, "mode": ..., "sources": [...]}. The turns
    can be passed to ragcore.Rag.ask(..., history=turns) to continue a conversation."""

    FOLDER = "conversations"

    def __init__(self, vault):
        self.vault = vault

    @staticmethod
    def new_id():
        return time.strftime("%Y%m%d-%H%M%S")

    def _name(self, cid):
        if not cid or "/" in cid or cid.startswith("."):
            raise VaultError("bad conversation id %r" % cid)
        return "%s/%s.enc" % (self.FOLDER, cid)

    def save(self, cid, turns):
        self.vault.write(self._name(cid), json.dumps(turns, ensure_ascii=False).encode())

    def load(self, cid):
        data = self.vault.read(self._name(cid))
        return [] if data is None else json.loads(data.decode())

    def delete(self, cid):
        self.vault.remove(self._name(cid))

    def ids(self):
        """Conversation ids, newest first."""
        return [os.path.basename(n)[:-4] for n in reversed(self.vault.list(self.FOLDER))]

    def all(self):
        """[(id, turns)], newest first; an unreadable file gives one turn with the error."""
        out = []
        for cid in self.ids():
            try:
                out.append((cid, self.load(cid)))
            except (VaultError, ValueError) as e:
                out.append((cid, [{"q": "(unreadable: %s)" % e, "a": "", "sources": []}]))
        return out
