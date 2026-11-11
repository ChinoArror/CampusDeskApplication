"""Entry and safety checkpoints: the offline guard and the owner-only entry."""

import os
import socket
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


@unittest.skipUnless(os.environ.get("CAMPUS_DESK_OFFLINE_ROOT"), "runs under check.py's offline guard")
class OfflineGuardTest(unittest.TestCase):
    def test_external_dns_and_sockets_are_blocked(self):
        with self.assertRaises(PermissionError):
            socket.getaddrinfo("registration.example.invalid", 443)
        with self.assertRaises(PermissionError):
            socket.create_connection(("192.0.2.10", 443), timeout=1)

    def test_loopback_stays_available_for_local_test_servers(self):
        server = socket.socket()
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        client = socket.create_connection(server.getsockname(), timeout=2)
        peer, _ = server.accept()
        client.sendall(b"ok")
        self.assertEqual(peer.recv(2), b"ok")
        for item in (client, peer, server):
            item.close()

    def test_profile_is_a_temporary_sandbox_with_an_empty_keyring(self):
        import keyring
        import tempfile

        root = os.environ["CAMPUS_DESK_OFFLINE_ROOT"]
        self.assertTrue(Path(root).resolve().is_relative_to(Path(tempfile.gettempdir()).resolve()))
        self.assertEqual(type(keyring.get_keyring()).__name__, "Keyring")
        self.assertIsNone(keyring.get_password("MyToolbox", "any"))


class OwnerGateTest(unittest.TestCase):
    def run_owner_entry(self, argv, environment):
        import run_live

        with patch.object(sys, "argv", ["run_live.py", *argv]), patch.dict(os.environ, environment), \
                patch.object(run_live, "register_live_pages"), \
                patch.object(run_live, "register_registration_extension"), \
                self.assertRaises(SystemExit) as raised:
            run_live.main()
        return raised.exception.code

    def test_owner_entry_rejects_unapproved_launches(self):
        offline_root = os.environ.get("CAMPUS_DESK_OFFLINE_ROOT", "set-by-test")
        self.assertEqual(self.run_owner_entry([], {"CAMPUS_DESK_OFFLINE_ROOT": offline_root}), 2)
        self.assertEqual(self.run_owner_entry(["--owner-live"], {"CAMPUS_DESK_OWNER_LIVE": "0",
                                                                  "CAMPUS_DESK_OFFLINE_ROOT": offline_root}), 2)
        self.assertEqual(self.run_owner_entry(["--owner-live"], {"CAMPUS_DESK_OWNER_LIVE": "1",
                                                                  "CAMPUS_DESK_OFFLINE_ROOT": offline_root}), 2,
                         "even with the owner flag, an offline sandbox refuses live mode")


if __name__ == "__main__":
    unittest.main()
