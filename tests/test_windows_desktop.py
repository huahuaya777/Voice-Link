import http.client
import secrets
import socket
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from windows import desktop


class DesktopPanelTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.http = desktop.bind_desktop([0])
        self.addCleanup(self.http.server_close)
        self.http.relay = desktop.Relay(folder)
        self.http.control_key = secrets.token_hex(32).encode("ascii")
        self.http.stopped = threading.Event()
        self.http.receiver = Mock()
        worker = threading.Thread(target=self.http.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 3)
        self.addCleanup(self.http.shutdown)

    def request(self, method, route, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.http.server_port, timeout=3)
        try:
            connection.request(method, route, headers=headers or {})
            response = connection.getresponse()
            return response.status, response.read().decode("utf-8")
        finally:
            connection.close()

    def test_phone_input_page_and_loopback_only_setup_code(self):
        code = self.http.relay.accounts.setup_code.decode()
        with patch.object(desktop, "phone_addresses", return_value=["http://192.168.1.20:8788/"]):
            status, body = self.request("GET", "/desktop")
        self.assertEqual(status, 200)
        self.assertIn("http://192.168.1.20:8788/", body)
        self.assertIn(code, body)
        self.assertNotIn(code, self.request("GET", "/")[1])
        status, body = self.request("GET", "/desktop", {"Host": f"192.168.1.20:{self.http.server_port}"})
        self.assertEqual(status, 404)
        self.assertNotIn(code, body)

    def test_controls_require_the_local_installation_key(self):
        for action in ("status", "receive", "stop"):
            with self.subTest(action=action):
                self.assertEqual(self.request("POST", f"/desktop/{action}")[0], 404)
        self.http.receiver.start.assert_not_called()
        self.assertFalse(self.http.stopped.is_set())
        headers = {desktop.ADMIN_HEADER: self.http.control_key.decode()}
        remote_host = {**headers, "Host": f"192.168.1.20:{self.http.server_port}"}
        self.assertEqual(self.request("POST", "/desktop/stop", remote_host)[0], 404)
        self.assertEqual(self.request("POST", "/desktop/receive", headers)[0], 200)
        self.http.receiver.start.assert_called_once()
        self.assertEqual(self.request("POST", "/desktop/stop", headers)[0], 200)
        self.assertTrue(self.http.stopped.wait(1))

    def test_falls_back_when_first_port_is_in_use(self):
        with socket.create_server(("0.0.0.0", 0)) as occupied:
            port = occupied.getsockname()[1]
            with desktop.bind_desktop([port, 0]) as server:
                self.assertNotEqual(server.server_port, port)

    def test_local_desktop_uses_graphical_receiver_and_restores_its_window(self):
        receiver = desktop.Receiver(Path("test-receiver"), 8788)
        with patch.dict(desktop.os.environ, {"SystemRoot": "C:/Windows"}), \
                patch.object(desktop.subprocess, "CREATE_NO_WINDOW", 0x08000000, create=True), \
                patch.object(desktop.subprocess, "Popen") as spawn, \
                patch.object(desktop, "show_receiver_window", return_value=True) as show:
            spawn.return_value.poll.return_value = None
            receiver.start(minimized=True)
            args = spawn.call_args.args[0]
            self.assertEqual(Path(args[args.index("-File") + 1]).name, "VoiceLink-Windows-GUI.ps1")
            self.assertEqual(args[args.index("-LocalUrl") + 1], "http://127.0.0.1:8788")
            self.assertIn("-Minimized", args)
            self.assertEqual(spawn.call_args.kwargs["creationflags"], 0x08000000)
            receiver.start()
            show.assert_called_once_with(spawn.return_value)
            spawn.assert_called_once()
