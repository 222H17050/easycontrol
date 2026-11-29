# SPDX-License-Identifier: MIT
"""Local configuration for the PC receiver: TLS certificate, PIN and token."""

from __future__ import annotations

import datetime as _dt
import hashlib
import ipaddress
import secrets
import socket
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

CONFIG_DIR = Path.home() / ".config" / "easycontrol"
CERT_PATH = CONFIG_DIR / "cert.pem"
KEY_PATH = CONFIG_DIR / "key.pem"
TOKEN_PATH = CONFIG_DIR / "token"


def ensure_certificate() -> None:
    """Create a self-signed certificate once; the phone trusts it on first use."""
    if CERT_PATH.exists() and KEY_PATH.exists():
        return
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "easycontrol")])
    now = _dt.datetime.now(_dt.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - _dt.timedelta(days=1))
        .not_valid_after(now + _dt.timedelta(days=3650))
        .add_extension(
            x509.SubjectAlternativeName(
                [
                    x509.DNSName("localhost"),
                    x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
                ]
            ),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    KEY_PATH.write_bytes(
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    CERT_PATH.write_bytes(cert.public_bytes(serialization.Encoding.PEM))


def certificate_fingerprint() -> str:
    """SHA-256 del certificado tal como la calcula el móvil (DER, no PEM)."""
    ensure_certificate()
    certificate = x509.load_pem_x509_certificate(CERT_PATH.read_bytes())
    der = certificate.public_bytes(serialization.Encoding.DER)
    return hashlib.sha256(der).hexdigest()


def new_pin() -> str:
    """A fresh six-digit code shown on the PC for every session."""
    return f"{secrets.randbelow(1_000_000):06d}"


def get_token() -> str:
    """Return the saved pairing token, creating one on first run."""
    ensure_certificate()
    if TOKEN_PATH.exists():
        value = TOKEN_PATH.read_text().strip()
        if value:
            return value
    value = secrets.token_hex(32)
    TOKEN_PATH.write_text(value + "\n")
    TOKEN_PATH.chmod(0o600)
    return value


def set_token(value: str) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    TOKEN_PATH.write_text(value.strip() + "\n")
    TOKEN_PATH.chmod(0o600)


def default_mac() -> str:
    """MAC de la interfaz que sale a la red, para Wake-on-LAN."""
    try:
        routes = Path("/proc/net/route").read_text().splitlines()[1:]
        for line in routes:
            fields = line.split()
            if len(fields) > 1 and fields[1] == "00000000":
                address = Path("/sys/class/net") / fields[0] / "address"
                if address.exists():
                    return address.read_text().strip().lower()
    except OSError:
        pass
    for interface in Path("/sys/class/net").glob("*"):
        if interface.name != "lo":
            address = interface / "address"
            if address.exists():
                return address.read_text().strip().lower()
    return ""


def local_ips() -> list[str]:
    """Addresses the phone can reach; 127.0.0.1 is only useful for local tests."""
    found: list[str] = []
    try:
        # A UDP connect does not send packets but reveals the interface used
        # to reach the outside world, which is the one the phone can see.
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("8.8.8.8", 80))
        address = probe.getsockname()[0]
        probe.close()
        if not address.startswith("127."):
            found.append(address)
    except OSError:
        pass
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            address = info[4][0]
            if address not in found and not address.startswith("127."):
                found.append(address)
    except OSError:
        pass
    return found or ["127.0.0.1"]
