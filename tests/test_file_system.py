from pathlib import Path

import pytest

from http_server.file_system import FileSystem


def test_file_system_write_file(tmp_path: Path) -> None:
    base_dir = tmp_path / "temp_root"
    base_dir.mkdir()

    file_system = FileSystem(str(base_dir))
    web_path = "file.txt"

    file_system.write_file(web_path, "hello")

    actual_file = base_dir / "file.txt"
    assert actual_file.exists()
    assert actual_file.read_text(encoding="utf-8") == "hello"


def test_file_system_read_file(tmp_path: Path) -> None:
    base_dir = tmp_path / "temp_root"
    base_dir.mkdir()

    file_system = FileSystem(str(base_dir))
    web_path = "cool_image.png"
    data = "it works bitch!"

    file_system.write_file(web_path, data)

    content, content_type = file_system.read_file(web_path)

    assert content_type == "image/png"
    assert content.decode("utf-8") == data


if __name__ == "__main__":
    pytest.main()
