from pathlib import Path

import pytest

from http_server.file_system import FileSystem


def test_file_system_write_file(tmp_path: Path) -> None:
    base_dir = tmp_path / "temp_root"
    base_dir.mkdir()

    file_system = FileSystem(str(base_dir), "index.html")
    web_path = "file.txt"

    file_system.write_file(web_path, "hello")

    actual_file = base_dir / "file.txt"
    assert actual_file.exists()
    assert actual_file.read_text(encoding="utf-8") == "hello"


def test_file_system_read_file(tmp_path: Path) -> None:
    base_dir = tmp_path / "temp_root"
    base_dir.mkdir()

    file_system = FileSystem(str(base_dir), "index.html")
    web_path = "cool_image.png"
    data = "it works bitch!"

    file_system.write_file(web_path, data)

    content, content_type = file_system.read_file(web_path)

    assert content_type == "image/png"
    assert content.decode("utf-8") == data


def test_file_system_path_defense(tmp_path: Path) -> None:
    base_dir = tmp_path / "temp_root"
    base_dir.mkdir()

    file_system = FileSystem(str(base_dir), "index.html")

    dangerous_path = "../fucking_outside_the_root.txt"

    with pytest.raises(
        PermissionError,
        match="Обнаружена попытка обхода директории",
    ):
        file_system.read_file(dangerous_path)


def test_file_system_read_non_exist_file(tmp_path: Path) -> None:
    base_dir = tmp_path / "temp_root"
    base_dir.mkdir()

    file_system = FileSystem(str(base_dir), "index.html")

    with pytest.raises(FileNotFoundError):
        file_system.read_file("nu_chto_ti_frear_sdal_nazad.json")


def test_file_system_directory_with_index_file(tmp_path: Path) -> None:
    base_dir = tmp_path / "temp_root"
    base_dir.mkdir()

    sub_dir = base_dir / "dogs"
    sub_dir.mkdir()
    index_file = "index0.html"
    (sub_dir / index_file).write_text("dogs dogs dogs", encoding="utf-8")

    file_system = FileSystem(str(base_dir), index_file)

    content, content_type = file_system.read_file("dogs")

    assert content_type == "text/html; charset=utf-8"
    assert content.decode("utf-8") == "dogs dogs dogs"


def test_file_system_directory_without_index_file_so_autoindex(tmp_path: Path) -> None:
    base_dir = tmp_path / "temp_root"
    base_dir.mkdir()

    (base_dir / "1.jpg").write_bytes(b"jpegmagia_new_album")
    (base_dir / "2.txt").write_text("2222222", encoding="utf-8")

    file_system = FileSystem(str(base_dir), "index.html")

    content, content_type = file_system.read_file("/")

    html_str = content.decode("utf-8")
    assert content_type == "text/html; charset=utf-8"
    assert "<html>" in html_str
    assert "1.jpg" in html_str
    assert "2.txt" in html_str


if __name__ == "__main__":
    pytest.main()
