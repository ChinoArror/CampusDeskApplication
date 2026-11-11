"""Isolate local fixture and test runs from real campus services."""

from contextlib import contextmanager
import ipaddress
import logging
import os
import sys
import tempfile

import keyring
from keyring.backends.null import Keyring


def _loopback(host):
    if isinstance(host, bytes):
        host = host.decode("ascii", errors="ignore")
    if host in (None, "localhost"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _network_policy(event, args):
    if event == "socket.getaddrinfo" and not _loopback(args[0]):
        raise PermissionError("Campus Desk offline mode blocks external DNS.")
    if event in ("socket.connect", "socket.sendto"):
        address = args[1]
        if isinstance(address, tuple) and not _loopback(address[0]):
            raise PermissionError("Campus Desk offline mode permits loopback sockets only.")


@contextmanager
def install():
    """Isolate offline runs and close their log files before cleanup."""
    with tempfile.TemporaryDirectory(prefix="campus-desk-offline-") as sandbox:
        os.environ["CAMPUS_DESK_OFFLINE_ROOT"] = sandbox
        sys.dont_write_bytecode = True
        keyring.set_keyring(Keyring())
        sys.addaudithook(_network_policy)
        try:
            yield
        finally:
            logging.shutdown()
