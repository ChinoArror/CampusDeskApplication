"""WebVPN address conversion with validation (VPN-01).

`WebVpnCodec` produces exactly what the legacy `auth.getVPNUrl` and
`auth.getOrdinaryUrl` produce for well-formed input, using the same legacy
cipher helpers (`auth.getCiphertext` / `auth.getPlaintext`). It adds what the
legacy helpers did not have: input validation with clear English errors, a
check that a WebVPN address belongs to the configured gateway, and support
for a query or fragment directly after the host.

The scheme, an explicit port, the path, the query and the fragment are kept
unchanged, including nested URLs inside query values. Hosts are compared and
encrypted in lower case. The live provider uses the legacy gateway host; the
offline fixture passes a synthetic one. Pasted addresses are never logged or
stored by this module, and errors never repeat the pasted text.
"""

from __future__ import annotations

import re
import string
from binascii import hexlify
from typing import Callable

SCHEMES = ("http", "https")
HOST = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*$")
HEX = set(string.hexdigits.lower())


class WebVpnError(ValueError):
    """A conversion failure with a message that is safe to show (it never contains the pasted address)."""


class WebVpnCodec:
    def __init__(self, gateway: str, encrypt: Callable[[str], str], decrypt: Callable[[str], str], iv: bytes):
        self.gateway = gateway.lower()
        self.encrypt = encrypt
        self.decrypt = decrypt
        self.key = hexlify(iv).decode("ascii")

    @classmethod
    def legacy(cls, gateway: str | None = None):
        """The codec of the legacy tool; `gateway` replaces its host (offline fixtures use a synthetic one)."""
        from auth import util

        return cls(gateway or util.institution, util.getCiphertext, util.getPlaintext, util.iv_)

    # ----- direct -> WebVPN ---------------------------------------------------

    def encode(self, value: str) -> str:
        url = self._clean(value, "direct URL")
        scheme, rest = self._split_scheme(url)
        host, port, tail = self._split_host(rest)
        if host == self.gateway:
            raise WebVpnError("This is already a WebVPN address. Use Decode to get the direct URL.")
        protocol = scheme + (f"-{port}" if port else "")
        # Same layout as the legacy getVPNUrl: https://gateway/scheme[-port]/key+cipher/rest-of-the-address
        return f"https://{self.gateway}/{protocol}/{self.key}{self.encrypt(host)}/{tail}"

    # ----- WebVPN -> direct ---------------------------------------------------

    def decode(self, value: str) -> str:
        url = self._clean(value, "WebVPN URL")
        scheme, rest = self._split_scheme(url)
        host, port, tail = self._split_host(rest)
        if host != self.gateway or port:
            raise WebVpnError(f"This address is not on the WebVPN gateway. WebVPN addresses start with "
                              f"https://{self.gateway}/.")
        if scheme != "https":
            raise WebVpnError("WebVPN addresses use https.")
        protocol, _, remainder = tail.partition("/")
        cipher_part, separator, rest_of_address = _split_segment(remainder)
        target_scheme, _, target_port = protocol.partition("-")
        if target_scheme not in SCHEMES:
            raise WebVpnError("The WebVPN address names an unsupported scheme. Only http and https are supported.")
        if target_port and not (target_port.isdigit() and 0 < int(target_port) < 65536):
            raise WebVpnError("The WebVPN address contains an invalid port.")
        cipher_part = cipher_part.lower()
        if not cipher_part.startswith(self.key) or len(cipher_part) <= len(self.key) or \
                not set(cipher_part) <= HEX or len(cipher_part) % 2:
            raise WebVpnError("The WebVPN address is incomplete or damaged: its encoded host is missing.")
        try:
            target = self.decrypt(cipher_part[len(self.key):]).lower()
        except (ValueError, UnicodeDecodeError):
            raise WebVpnError("The WebVPN address is incomplete or damaged: its encoded host cannot be read.") \
                from None
        if not HOST.match(target):
            raise WebVpnError("The WebVPN address is incomplete or damaged: its encoded host is not valid.")
        if target_port:
            target += f":{target_port}"
        # The legacy getOrdinaryUrl always joins with "/"; a query or fragment right after the host keeps its own
        # separator instead.
        joiner = "/" if separator in ("", "/") else separator
        return f"{target_scheme}://{target}{joiner}{rest_of_address}"

    # ----- validation -----------------------------------------------------------

    @staticmethod
    def _clean(value, name):
        url = (value or "").strip()
        if not url:
            raise WebVpnError(f"Enter a {name}.")
        if any(character.isspace() for character in url):
            raise WebVpnError(f"The {name} contains spaces or line breaks. Paste one address.")
        return url

    @staticmethod
    def _split_scheme(url):
        if "://" not in url:
            raise WebVpnError("The address must start with http:// or https://.")
        scheme, rest = url.split("://", 1)
        scheme = scheme.lower()
        if scheme not in SCHEMES:
            raise WebVpnError("Only http and https addresses are supported.")
        return scheme, rest

    @staticmethod
    def _split_host(rest):
        authority, separator, tail = _split_segment(rest)
        if "@" in authority:
            raise WebVpnError("Addresses with a user name or password are not supported.")
        host, _, port = authority.partition(":")
        host = host.lower()
        if authority.startswith("[") or not HOST.match(host):
            raise WebVpnError("The address does not contain a valid host name.")
        if port and not (port.isdigit() and 0 < int(port) < 65536):
            raise WebVpnError("The address contains an invalid port.")
        if separator in ("?", "#"):
            tail = separator + tail  # Keep a query or fragment that follows the host directly.
        return host, port, tail


def _split_segment(text):
    """Split at the first '/', '?' or '#': (segment, separator, rest)."""
    for index, character in enumerate(text):
        if character in "/?#":
            return text[:index], character, text[index + 1:]
    return text, "", ""
