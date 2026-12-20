"""A server's password, checked without it crossing the network.

The server picks a random salt when it starts and stretches the password
with scrypt once (`derive`): the key. Each connection gets a fresh random
nonce; the client derives the same key from the password it was given
and the salt, and answers with an HMAC of the nonce (`proof`). The server
checks that against its own (`check`, in constant time). So the password
never goes over the wire, a recorded answer is no good for another
connection (its nonce differs), and someone who records a handshake and
tries passwords offline pays scrypt's cost (~50 ms and 16 MB) for each.

Not encryption: everything after the handshake is in the clear, and a
man in the middle could relay a handshake and take the connection over.
Fine on a LAN among friends; for the internet see docs/DESIGN.md,
Networking, "Password and flood limits".
"""

import hashlib
import hmac
import secrets

# Where a password's passed to a process (a hosted server, bots): the
# environment, which other users can't read, unlike the command line.
ENVIRONMENT = "OK_DOOMER_PASSWORD"

# scrypt's cost: 2**14 rounds of 128 * r bytes (16 MB), ~50 ms on a PC.
# The client pays it once per join; the server once at start.
N, R, P = 1 << 14, 8, 1
SALT_BYTES = 16
NONCE_BYTES = 16
KEY_BYTES = 32


def new_salt() -> str:
    return secrets.token_hex(SALT_BYTES)


def new_nonce() -> str:
    return secrets.token_hex(NONCE_BYTES)


def derive(password: str, salt: str) -> bytes:
    """The key from the password and the server's salt (hex)."""
    return hashlib.scrypt(
        password.encode(),
        salt=bytes.fromhex(salt),
        n=N,
        r=R,
        p=P,
        maxmem=256 * N * R,
        dklen=KEY_BYTES,
    )


def proof(key: bytes, nonce: str) -> str:
    """The answer to a challenge: an HMAC-SHA256 of its nonce, in hex."""
    return hmac.new(key, nonce.encode(), hashlib.sha256).hexdigest()


def check(key: bytes, nonce: str, answer: str) -> bool:
    """Is `answer` the proof for this nonce? In constant time, so the time
    taken says nothing about how much of it was right."""
    return hmac.compare_digest(proof(key, nonce).encode(), answer.encode("ascii", "replace"))
