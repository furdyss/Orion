import stat
import sys
import time

import av
import numpy as np
import pytest

from orion.stream import Stream, pick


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
    assert s.frames() == [] and "pocisk" in logs[0]


def test_pick_takes_three_evenly_spaced_frames():
    frames = [(i / 30, i) for i in range(12)]
    a, b, c, dt = pick(frames, now=0.4)
    assert (a, b, c) == (5, 8, 11) and abs(dt - 0.1) < 0.01


def test_pick_needs_fresh_and_enough_frames():
    assert pick([(i / 30, i) for i in range(12)], now=3.0) is None
    assert pick([(0.0, 0), (0.03, 1)], now=0.05) is None
    assert pick([], now=0) is None
