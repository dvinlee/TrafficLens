"""Buat nilai Environment Variables untuk login di Vercel. Jalankan sendiri, di komputer sendiri.

    python buat_hash.py pengguna    hash password akun pengguna
    python buat_hash.py operator    hash password akun operator
    python buat_hash.py rahasia     secret acak untuk menandatangani sesi

Password diketik dua kali dan tidak tampil. Skrip ini tidak menyimpan apa pun ke berkas dan
tidak menghubungi internet. Hash dan secret jangan dimasukkan ke git.
"""

import argparse
import base64
import hashlib
import secrets
import unicodedata
from getpass import getpass

VARIABLES = {"pengguna": "AKUN_PENGGUNA_HASH", "operator": "AKUN_OPERATOR_HASH", "rahasia": "SESI_RAHASIA"}
N, R, P = 2 ** 15, 8, 3  # rekomendasi OWASP untuk scrypt; memori sekitar 32 MB
MIN_LENGTH, MAX_LENGTH = 12, 200


def encode(data):
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def check_password(password):
    if not MIN_LENGTH <= len(password) <= MAX_LENGTH:
        raise ValueError(f"Password harus {MIN_LENGTH} sampai {MAX_LENGTH} karakter")
    if not password.isprintable():
        raise ValueError("Password memuat karakter yang tidak tampil. Kalau ditempel dengan Ctrl+V, coba klik kanan atau ketik langsung")
    if password != password.strip():
        raise ValueError("Password tidak boleh diawali atau diakhiri spasi")


def make_hash(password, salt=None):
    """Bentuk "scrypt:N:r:p:garam:kunci", dibaca bacaHash() di web/api/_inti.js."""
    check_password(password)
    salt = salt or secrets.token_bytes(16)
    key = hashlib.scrypt(unicodedata.normalize("NFC", password).encode("utf-8"), salt=salt, n=N, r=R, p=P,
                         maxmem=256 * N * R, dklen=32)
    return f"scrypt:{N}:{R}:{P}:{encode(salt)}:{encode(key)}"


def main():
    parser = argparse.ArgumentParser(description="Buat nilai Environment Variables untuk login di Vercel.")
    parser.add_argument("jenis", choices=list(VARIABLES))
    kind = parser.parse_args().jenis
    if kind == "rahasia":
        value = secrets.token_urlsafe(48)
    else:
        password = getpass(f"Password untuk akun {kind} (tidak tampil): ")
        if password != getpass("Ketik sekali lagi: "):
            parser.error("Kedua password tidak sama")
        try:
            value = make_hash(password)
        except ValueError as e:
            parser.error(str(e))
    print(f"\nKey  : {VARIABLES[kind]}\nValue: {value}\n")
    print("Salin ke Vercel: Environment Variables, tipe Secret, lingkungan Production.")


if __name__ == "__main__":
    main()
