"""Opt-in Android checkout against Django's disposable test database."""

import os
from pathlib import Path
import subprocess

from django.db import connection
from django.test import LiveServerTestCase, override_settings


@override_settings(DEBUG=True)
class AndroidCheckout(LiveServerTestCase):
    host = "127.0.0.1"
    port = 15173

    def test_checkout(self):
        device = os.getenv("DAIKO_EMULATOR", "")
        self.assertRegex(device, r"^emulator-[0-9]+$", "Select a disposable Android emulator")
        self.assertTrue(connection.settings_dict["NAME"].startswith("test_"))
        adb = ["adb", "-s", device, "reverse"]
        port = f"tcp:{self.port}"
        # Refuse to take over an existing development tunnel.
        subprocess.run([*adb, "--no-rebind", port, port], check=True, timeout=15)
        try:
            subprocess.run(
                [
                    "flutter", "test", "--no-uninstall", "-d", device,
                    "--dart-define=DAIKO_DISPOSABLE_DB=true",
                    "integration_test/checkout_test.dart", "--reporter", "expanded",
                ],
                cwd=Path(__file__).resolve().parent.parent / "mobile",
                check=True,
                timeout=600,
            )
        finally:
            subprocess.run([*adb, "--remove", port], check=True, timeout=15)
