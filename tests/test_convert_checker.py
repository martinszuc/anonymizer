"""Listing a converted language model (`scripts/convert_checker.py`); converting needs llama.cpp."""

import hashlib
import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest
from anonymizer.core.resources import load_catalog

from experiments.checker import checker_model

SCRIPT = Path(__file__).parents[1] / "scripts" / "convert_checker.py"
MODEL = "eurollm-22b-instruct-q4"


def _converter() -> ModuleType:
    spec = importlib.util.spec_from_file_location("convert_checker", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_converted_model_is_listed_as_a_checker(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    module = _converter()
    source = tmp_path / "eurollm" / "original"
    source.mkdir(parents=True)
    origin = {"repo": "example/model", "commit": "0123abcd"}
    (source.parent / "source.json").write_text(json.dumps(origin), encoding="utf-8")

    def convert(source: Path, converter: Path, target: Path, scratch: Path) -> None:
        target.parent.mkdir(parents=True)
        target.write_bytes(b"weights")

    monkeypatch.setattr(module, "convert", convert)
    root = tmp_path / "root"
    arguments = ["--root", str(root), "--source", str(source), "--converter", str(tmp_path)]
    assert module.main([*arguments, "--id", MODEL, "--name", "EuroLLM"]) == 0

    resource = checker_model(MODEL, load_catalog(root=root))
    assert resource.version == hashlib.sha256(b"weights").hexdigest()
    assert (resource.directory(root) / resource.files[0].path).read_bytes() == b"weights"
    assert "0123abcd" in resource.source

    # A second run keeps the stored weights instead of converting again.
    monkeypatch.setattr(module, "convert", lambda *_: pytest.fail("converted twice"))
    assert module.main([*arguments, "--id", MODEL, "--name", "EuroLLM"]) == 0
