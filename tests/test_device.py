import socketserver
import threading

import pytest

from orion.device import Device, DeviceError


class Fake(Device):
    """Prawdziwa logika, podstawione odpowiedzi programu adb."""

    def __init__(self, devices, serial=None):
        self.devices, self.commands = devices, []
        super().__init__(serial, adb="adb")

    def _raw(self, *args, timeout=20):
        self.commands.append(args)
        rows = "".join(f"{s}\tdevice\n" for s in self.devices)
        return f"List of devices attached\n{rows}".encode()


def test_same_emulator_listed_twice_is_one_device():
    assert Fake(["emulator-5554", "127.0.0.1:5555"]).serial == "emulator-5554"


def test_two_different_devices_need_a_choice():
    with pytest.raises(DeviceError, match="kilka"):
        Fake(["emulator-5554", "R58M12345"])


def adb_server(received):
    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            while size := self.rfile.read(4):
                cmd = self.rfile.read(int(size, 16)).decode()
                received.append(cmd)
                self.wfile.write(b"OKAY")
                if cmd.startswith("shell:"):
                    return

    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def test_touch_goes_straight_to_adb_server():
    received = []
    server = adb_server(received)
    dev = Fake(["abc"])
    dev.server = server.server_address
    dev.swipe(1.6, 2, 3, 4, 380)
    server.shutdown()
    assert received == ["host:transport:abc", "shell:input swipe 1 2 3 4 380"]
    assert not any("swipe" in c for c in dev.commands)


def test_touch_falls_back_to_adb_program():
    dev = Fake(["abc"])
    dev.server = ("127.0.0.1", 1)
    dev.tap(10, 20)
    assert dev.commands[-1][-4:] == ("input", "tap", "10", "20")
