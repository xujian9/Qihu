from base64 import urlsafe_b64decode, urlsafe_b64encode
from time import time
from urllib.parse import urlsplit

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat, load_pem_private_key

PUSH_ROUTES = {
    "fcm.googleapis.com": "/fcm/send/",
    "web.push.apple.com": "/",
    "updates.push.services.mozilla.com": "/wpush/",
}


def push_origin(endpoint: str) -> str:
    url = urlsplit(endpoint)
    host = url.hostname or ""
    prefix = PUSH_ROUTES.get(host)
    if host.endswith(".notify.windows.com"):
        prefix = "/"
    if (url.scheme != "https" or url.netloc != host or not prefix or not url.path.startswith(prefix)
            or len(url.path) <= len(prefix) or url.fragment or any(ord(char) <= 32 for char in endpoint)):
        raise ValueError("unsupported push endpoint")
    return "https://" + host


def b64(data: bytes) -> str:
    return urlsafe_b64encode(data).decode().rstrip("=")


def decode(value: str) -> bytes:
    data = urlsafe_b64decode(value + "=" * (-len(value) % 4))
    if b64(data) != value:
        raise ValueError("invalid base64url")
    return data


def validate_keys(p256dh: str, auth: str):
    point = decode(p256dh)
    if len(point) != 65 or len(decode(auth)) != 16:
        raise ValueError("invalid push key size")
    ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), point)


class WebPush:
    def __init__(self, path, subject, *, trust_env=False):
        import http_ece

        key = load_pem_private_key(path.read_bytes(), password=None)
        if not isinstance(key, ec.EllipticCurvePrivateKey) or not isinstance(key.curve, ec.SECP256R1):
            raise ValueError("expected P-256 VAPID key")
        if not subject.startswith("mailto:") or "@" not in subject[7:]:
            raise ValueError("expected VAPID contact")
        self.key = key
        self.subject = subject
        self.trust_env = trust_env
        self.public_key = b64(key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint))
        self.encrypt = http_ece.encrypt

    def send(self, device, payload: bytes, topic: str) -> int:
        origin = push_origin(device.endpoint)
        body = self.encrypt(payload, private_key=ec.generate_private_key(ec.SECP256R1()),
                            dh=decode(device.p256dh), auth_secret=decode(device.auth), version="aes128gcm")
        token = jwt.encode({"aud": origin, "exp": int(time()) + 1800, "sub": self.subject}, self.key, algorithm="ES256")
        with httpx.Client(timeout=4, follow_redirects=False, trust_env=self.trust_env) as client:
            return client.post(device.endpoint, content=body, headers={
                "Authorization": f"vapid t={token}, k={self.public_key}", "TTL": "60", "Topic": topic,
                "Urgency": "normal", "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream",
            }).status_code
