import unittest
from unittest.mock import patch

from epaperctl.constants import DISCOVERY_MAGIC, DISCOVERY_PORT
from epaperctl import network


class DiscoveryTargetTests(unittest.TestCase):
    def test_directed_broadcast_for_windows_24_network(self):
        broadcasts = network._directed_broadcasts_from_interfaces([("192.168.31.42", 24)])

        self.assertEqual(broadcasts, ["192.168.31.255"])

    def test_discovery_targets_include_global_and_directed_broadcasts(self):
        with patch.object(network, "directed_broadcast_addresses", return_value=["192.168.31.255"]):
            self.assertEqual(
                network.discovery_targets(),
                [("255.255.255.255", DISCOVERY_PORT), ("192.168.31.255", DISCOVERY_PORT)],
            )

    def test_discover_sends_to_all_discovery_targets(self):
        fake_socket = _FakeSocket()
        with patch.object(network, "discovery_targets", return_value=[("255.255.255.255", DISCOVERY_PORT), ("192.168.31.255", DISCOVERY_PORT)]):
            with patch.object(network.socket, "socket", return_value=fake_socket):
                with patch.object(network, "_arp_candidate_hosts", return_value=[]):
                    devices = network.discover(timeout=0.01)

        self.assertEqual(devices, [])
        self.assertEqual(
            fake_socket.sent,
            [
                (DISCOVERY_MAGIC, ("255.255.255.255", DISCOVERY_PORT)),
                (DISCOVERY_MAGIC, ("192.168.31.255", DISCOVERY_PORT)),
            ],
        )

    def test_discover_falls_back_to_http_info_from_arp_candidates(self):
        fake_socket = _FakeSocket()

        def fake_request(method, host, path, **kwargs):
            self.assertEqual(method, "GET")
            self.assertEqual(host, "192.168.31.55")
            self.assertEqual(path, "/api/v1/info")
            return 200, {
                "type": "epaper-server",
                "version": 1,
                "device_id": "esp32c3-epaper-aabbcc",
                "device_name": "desk-frame",
                "device": "esp32c3-epaper",
                "display": "waveshare_7in3f",
                "width": 800,
                "height": 480,
                "colors": 7,
                "frame_format": "epd7in3f-4bpp-packed-v1",
                "http": 47374,
                "busy": False,
            }

        with patch.object(network.socket, "socket", return_value=fake_socket):
            with patch.object(network, "_arp_candidate_hosts", return_value=["192.168.31.55"]):
                with patch.object(network, "request_json", side_effect=fake_request):
                    devices = network.discover(timeout=0.01)

        self.assertEqual(len(devices), 1)
        self.assertEqual(devices[0]["host"], "192.168.31.55")
        self.assertEqual(devices[0]["device_id"], "esp32c3-epaper-aabbcc")

    def test_helper_subprocesses_are_hidden_on_windows(self):
        with patch.object(network.platform, "system", return_value="Windows"):
            with patch.object(network.subprocess, "run") as run:
                run.return_value.returncode = 0
                run.return_value.stdout = ""

                network._run_hidden(["arp", "-a"], capture_output=True, text=True, timeout=2.0, check=False)

        kwargs = run.call_args.kwargs
        self.assertIn("creationflags", kwargs)
        self.assertNotEqual(kwargs["creationflags"], 0)


class _FakeSocket:
    def __init__(self):
        self.sent = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def setsockopt(self, *args):
        return None

    def settimeout(self, timeout):
        self.timeout = timeout

    def sendto(self, data, target):
        self.sent.append((data, target))

    def recvfrom(self, size):
        raise network.socket.timeout()


if __name__ == "__main__":
    unittest.main()
