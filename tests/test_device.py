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


def adb_server(received, reply=b""):
    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            while size := self.rfile.read(4):
                cmd = self.rfile.read(int(size, 16)).decode()
                received.append(cmd)
                self.wfile.write(b"OKAY")
                if cmd.startswith("shell:"):
                    self.wfile.write(reply)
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


def test_reports_phone_that_blocks_touch():
    server = adb_server([], b"java.lang.SecurityException: Injecting input events requires the caller to have the "
                            b"INJECT_EVENTS permission.")
    dev = Fake(["abc"])
    dev.server = server.server_address
    with pytest.raises(DeviceError, match="Ustawienia zabezpiecze"):
        dev.tap(1, 2)
    server.shutdown()


def test_missing_game_is_reported():
    class NoGame(Fake):
        def _raw(self, *args, timeout=20):
            return b"** No activities found to run, monkey aborted." if "monkey" in args else super()._raw(*args)

    with pytest.raises(DeviceError, match="com.xq.archeroii"):
        NoGame(["abc"]).launch("com.xq.archeroii")


def test_broken_adb_program_is_reported():
    with pytest.raises(DeviceError, match="ADB"):
        Device("abc", adb="/nie/ma/takiego/adb").shell("ls")
