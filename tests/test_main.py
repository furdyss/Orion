import cv2
import numpy as np
import pytest

from orion import __main__ as app


def run(monkeypatch, *args):
    monkeypatch.setattr("sys.argv", ["orion", *map(str, args)])
    return app.main()


def test_image_from_folder_with_polish_name(tmp_path, monkeypatch, capsys):
    file = tmp_path / "zażółć.png"
    file.write_bytes(cv2.imencode(".png", np.zeros((1280, 720, 3), np.uint8))[1].tobytes())
    assert run(monkeypatch, "image", file) == 0
    assert "Ekran" in capsys.readouterr().out


@pytest.mark.parametrize("text", ["battle: [", "", "limits: 5"])
def test_broken_config_gives_clear_message(tmp_path, monkeypatch, capsys, text):
    file = tmp_path / "config.yaml"
    file.write_text(text)
    assert run(monkeypatch, "check", "--config", file) == 1
    assert "config.yaml" in capsys.readouterr().out
