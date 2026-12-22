r"""Convert a language model published without a GGUF file into a 4-bit checker.

The weights must be stored already: this script never downloads. It runs llama.cpp's own
converter and quantizer, the ones llama-cpp-python was built from, and lists the result in
the storage root's `models/trained.json`, the list of models that have no download address:

    python scripts/convert_checker.py --root ROOT --source DIR --converter LLAMA_CPP \
        --id eurollm-22b-instruct-q4 --name "EuroLLM 22B Instruct, 4-bit (Q4_K_M)"

`source.json` beside DIR names the repository and commit the weights came from.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from anonymizer.core.resources import trained_catalog_path

from experiments.checker import CHECKER_ENGINE, CHECKER_USE
from experiments.train import register


def convert(source: Path, converter: Path, target: Path, scratch: Path) -> None:
    """Write a model's weights as one Q4_K_M GGUF file."""
    full = scratch / "full.gguf"
    script = converter / "convert_hf_to_gguf.py"
    subprocess.run(
        [sys.executable, str(script), str(source), "--outtype", "bf16", "--outfile", str(full)],
        check=True,
        env={**os.environ, "PYTHONPATH": str(converter / "gguf-py")},
    )
    # torch brings the CUDA libraries llama.cpp is linked to.
    import torch  # noqa: F401  # pyright: ignore[reportMissingImports]
    from llama_cpp import llama_cpp as api  # pyright: ignore[reportMissingImports]

    options = api.llama_model_quantize_default_params()
    options.ftype = api.LLAMA_FTYPE_MOSTLY_Q4_K_M
    options.nthread = int(os.environ.get("PBS_NCPUS", "4"))
    staging = target.with_name(target.name + ".part")
    target.parent.mkdir(parents=True, exist_ok=True)
    status = api.llama_model_quantize(
        str(full).encode(), str(staging).encode(), ctypes.pointer(options)
    )
    full.unlink()
    if status != 0:
        staging.unlink(missing_ok=True)
        msg = f"quantizing failed with status {status}"
        raise RuntimeError(msg)
    staging.replace(target)


def checker_entry(
    model_id: str, name: str, weights: Path, origin: dict[str, Any]
) -> dict[str, Any]:
    """Describe a converted model as an entry of `trained.json`."""
    with weights.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {
        "id": model_id,
        "name": name,
        "kind": "model",
        "uses": [CHECKER_USE],
        "engine": CHECKER_ENGINE,
        "trained": True,
        "source": f"https://huggingface.co/{origin['repo']}/tree/{origin['commit']}",
        "version": digest,
        "licence": "Apache-2.0",
        "languages": ["mul"],
        "notes": "Converted here to a 4-bit GGUF file (Q4_K_M) with llama.cpp; not trained here.",
        "files": [{"path": weights.name, "size": weights.stat().st_size, "sha256": digest}],
    }


def main(argv: list[str] | None = None) -> int:
    """Convert the model and list it, unless the root already has it."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    for option in ("--root", "--source", "--converter"):
        parser.add_argument(option, type=Path, required=True)
    parser.add_argument("--id", required=True)
    parser.add_argument("--name", required=True)
    args = parser.parse_args(argv)
    origin = json.loads((args.source.parent / "source.json").read_text(encoding="utf-8"))
    target = args.root / "models" / args.id / f"{args.id}.gguf"
    if not target.exists():
        with tempfile.TemporaryDirectory() as scratch:
            convert(args.source, args.converter, target, Path(scratch))
    entry = checker_entry(args.id, args.name, target, origin)
    register(args.root, entry)
    listed = trained_catalog_path(args.root)
    print(f"{args.id}: {target.stat().st_size / 1e9:.2f} GB, listed in {listed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
