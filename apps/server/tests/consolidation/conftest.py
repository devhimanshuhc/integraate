import shutil
from collections.abc import Callable
from pathlib import Path

import pytest

from consolidation.pack import DATA_FILES, DEFAULT_DATA_DIR


@pytest.fixture
def data_copy(tmp_path: Path) -> Path:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    for name in DATA_FILES:
        shutil.copyfile(DEFAULT_DATA_DIR / name, data_dir / name)
    return data_dir


@pytest.fixture
def edit_input(data_copy: Path) -> Callable[[str, str, str], None]:
    def edit(name: str, old: str, new: str) -> None:
        path = data_copy / name
        text = path.read_bytes().decode("utf-8")
        assert text.count(old) == 1, f"{old!r} must appear once in {name}"
        path.write_bytes(text.replace(old, new).encode("utf-8"))

    return edit
