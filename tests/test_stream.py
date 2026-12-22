import stat
import sys
import time

import av
import numpy as np
import pytest

from orion.stream import Stream, decode_raw, pick


def fake_adb(tmp_path, body):
    path = tmp_path / "adb"
    path.write_text(f"#!{sys.executable}\n{body}")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return str(path)


def wait(cond, seconds=8):
    end = time.monotonic() + seconds
    while not cond() and time.monotonic() < end:
        time.sleep(0.02)
    return cond()


@pytest.mark.skipif(sys.platform == "win32", reason="skrypt zastępujący adb wymaga powłoki uniksowej")
def test_decodes_video_from_device(tmp_path):
    file = tmp_path / "v.h264"
    with av.open(str(file), "w", format="h264") as out:
        st = out.add_stream("libx264", rate=30, options={"tune": "zerolatency"})
        st.codec_context.width, st.codec_context.height, st.codec_context.pix_fmt = 720, 1280, "yuv420p"
        for i in range(20):
            out.mux(st.encode(av.VideoFrame.from_ndarray(np.full((1280, 720, 3), 10 * i, np.uint8), "bgr24")))
        out.mux(st.encode())
    adb = fake_adb(tmp_path, f"import sys, time\ndata = open({str(file)!r}, 'rb').read()\n"
                             "for i in range(0, len(data), 200):\n"
                             "    sys.stdout.buffer.write(data[i:i + 200])\n    sys.stdout.flush()\n"
                             "    time.sleep(0.02)\ntime.sleep(30)\n")
    s = Stream(adb, "x", (720, 1280))
    try:
        assert wait(lambda: len(s.frames()) >= 3)
        assert s.frames()[-1][1].shape == (1280, 720, 3)
    finally:
        s.stop()


@pytest.mark.skipif(sys.platform == "win32", reason="skrypt zastępujący adb wymaga powłoki uniksowej")
def test_gives_up_when_device_cannot_record(tmp_path):
    logs = []
    s = Stream(fake_adb(tmp_path, "raise SystemExit(1)"), "x", (720, 1280), pause=0.01, log=logs.append)
    assert wait(lambda: s.dead)
    assert s.frames() == [] and "nie widzę pocisków" in logs[-1]


@pytest.mark.skipif(sys.platform == "win32", reason="skrypt zastępujący adb wymaga powłoki uniksowej")
def test_uses_quick_screenshots_when_recording_is_not_supported(tmp_path):
    adb = fake_adb(tmp_path, "import sys, struct\nif 'screenrecord' in sys.argv: raise SystemExit(1)\n"
                             "sys.stdout.buffer.write(struct.pack('<4I', 72, 128, 1, 0) + bytes([10, 20, 30, 255]) * 9216)\n")
    s = Stream(adb, "x", (72, 128), pause=0.01, log=lambda m: None)
    try:
        assert wait(lambda: len(s.frames()) >= 3)
        img = s.frames()[-1][1]
        assert img.shape == (1280, 720, 3) and tuple(img[5, 5]) == (30, 20, 10)
    finally:
        s.stop()


@pytest.mark.parametrize("header", [3, 4])
def test_decode_raw(header):
    data = np.array([4, 2, 1, 0][:header], "<u4").tobytes() + bytes([1, 2, 3, 255]) * 8
    assert decode_raw(data).shape == (2, 4, 3) and tuple(decode_raw(data)[0, 0]) == (3, 2, 1)
    assert decode_raw(data[:-1]) is None and decode_raw(b"") is None


def test_pick_takes_three_evenly_spaced_frames():
    frames = [(i / 30, i) for i in range(12)]
    a, b, c, dt = pick(frames, now=0.4)
    assert (a, b, c) == (5, 8, 11) and abs(dt - 0.1) < 0.01


def test_pick_needs_fresh_and_enough_frames():
    assert pick([(i / 30, i) for i in range(12)], now=3.0) is None
    assert pick([(0.0, 0), (0.03, 1)], now=0.05) is None
    assert pick([], now=0) is None
