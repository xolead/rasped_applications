from Crypto.PublicKey import RSA
from Crypto.Cipher import AES, PKCS1_OAEP
from Crypto.Random import get_random_bytes

NONCE_LEN = 12
TAG_LEN   = 16


def generate_rsa_keypair():
    key = RSA.generate(2048)
    return key.export_key(), key.publickey().export_key()


def encrypt_aes_key(public_pem: bytes, aes_key: bytes) -> bytes:
    return PKCS1_OAEP.new(RSA.import_key(public_pem)).encrypt(aes_key)


def decrypt_aes_key(private_pem: bytes, encrypted: bytes) -> bytes:
    return PKCS1_OAEP.new(RSA.import_key(private_pem)).decrypt(encrypted)


def encrypt_message(aes_key: bytes, plaintext: bytes) -> bytes:
    nonce = get_random_bytes(NONCE_LEN)              # ← ЯВНО 12 байт
    cipher = AES.new(aes_key, AES.MODE_GCM, nonce=nonce)
    ct, tag = cipher.encrypt_and_digest(plaintext)
    return nonce + tag + ct


def decrypt_message(aes_key: bytes, payload: bytes) -> bytes:
    nonce = payload[:NONCE_LEN]
    tag   = payload[NONCE_LEN:NONCE_LEN + TAG_LEN]
    ct    = payload[NONCE_LEN + TAG_LEN:]
    cipher = AES.new(aes_key, AES.MODE_GCM, nonce=nonce)
    return cipher.decrypt_and_verify(ct, tag)


def new_aes_key() -> bytes:
    return get_random_bytes(32)