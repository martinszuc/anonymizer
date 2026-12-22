"""A whole run on synthetic corpora: configs, results, tables and the command line."""

import json
import shutil
import sys
import tomllib
import types
from pathlib import Path
from typing import Any

import pytest
from anonymizer.core.resources import load_catalog

from experiments import run as run_module
from experiments.__main__ import main
from experiments.config import load_config, parse_config, replicate_id
from experiments.datasets import DATASETS, Corpus, Role, load_corpus
from experiments.metrics import ANY_TYPE
from experiments.report import UNDEFINED, format_difference, format_interval, latex, markdown
from experiments.run import run
from experiments.systems import CACHE_FLOOR, LOW_CACHE_FLOOR
from experiments.train import register
from tests.experiments.conftest import ScoredStandIn, StandInSplitter, StandInTagger
from tests.resources.test_catalog import store_trained, trained_entry

CONFIG: dict[str, Any] = {
    "name": "synthetic",
    "description": "Synthetic corpora.",
    "stage": "dev",
    "seed": 1,
    "resamples": 50,
    "compare": [["rules", "rules+gliner"]],
    "datasets": [
        {"id": "cnec-2.0", "split": "dtest"},
        {"id": "uner-sk-snk", "split": "dev", "text": "tokens"},
        {"id": "redact", "split": "sample"},
        {"id": "openpii-1m-cs", "split": "dev"},
    ],
    "systems": {"rules": {}, "rules+gliner": {"model": "gliner"}},
}

FOUND = {
    "Jan Novák": ("person", 0.9),
    "Svobodovi": ("person", 0.6),
    "Ján Kováč": ("person", 0.8),
    "Bratislavy": ("person", 0.4),
}


def _run(resource_root: Path, tmp_path: Path, stand_in: ScoredStandIn) -> dict[str, Any]:
    loads: list[int] = []

    def load(model_id: str) -> ScoredStandIn:
        assert model_id == "gliner-multi-v2.1"
        loads.append(1)
        return stand_in

    results = run(
        parse_config(CONFIG),
        resource_root=resource_root,
        cache_dir=tmp_path / "cache",
        load_model=load,
    )
    results["_loads"] = len(loads)
    return results


def test_scores_and_provenance(resource_root: Path, tmp_path: Path):
    results = _run(resource_root, tmp_path, ScoredStandIn(FOUND))
    assert results["stage"] == "dev"
    assert results["seed"] == 1
    assert set(results["models"]) == {"gliner-multi-v2.1", "mdeberta-v3-base-tokenizer"}
    assert set(results["datasets"]) == {"cnec-2.0", "uner-sk-snk", "redact", "openpii-1m-cs"}
    assert results["datasets"]["openpii-1m-cs"] == load_catalog()["openpii-1m"].version
    assert set(results["git"]) == {"commit", "dirty"}

    cnec = results["corpora"]["cnec-2.0/dtest"]
    assert cnec["gold"] == {"address": 1, "email": 1, "person": 3, "phone": 1}
    person = cnec["systems"]["rules+gliner"]["scores"]["partial"]["person"]
    assert person["counts"] == {
        "predicted": 2,
        "predicted_matched": 2,
        "gold": 3,
        "gold_matched": 2,
    }
    assert person["recall"]["value"] == pytest.approx(2 / 3, abs=1e-4)
    email = cnec["systems"]["rules"]["scores"]["strict"]["email"]
    assert email["recall"]["value"] == 1.0
    assert cnec["systems"]["rules"]["scores"]["strict"]["person"]["precision"]["value"] is None

    uner = results["corpora"]["uner-sk-snk/dev+tokens"]
    assert uner["text"] == "tokens"
    scores = uner["systems"]["rules+gliner"]["scores"]["partial"]
    assert set(scores) == {"person"}  # one scored type: no "any" row
    assert scores["person"]["counts"]["predicted"] == 2  # Bratislavy is a false alarm

    comparison = cnec["comparisons"][0]
    assert (comparison["baseline"], comparison["candidate"]) == ("rules", "rules+gliner")
    assert comparison["differences"]["partial"]["person"]["recall"]["delta"] == pytest.approx(
        2 / 3, abs=1e-4
    )


def test_leak_coverage(resource_root: Path, tmp_path: Path):
    results = _run(resource_root, tmp_path, ScoredStandIn(FOUND))
    cnec = results["corpora"]["cnec-2.0/dtest"]
    person = cnec["systems"]["rules+gliner"]["coverage"]["person"]
    # Jan Novák and Svobodovi are found whole, Karla Dvořáka (12 characters) is not.
    counts = person["counts"]
    assert counts["gold_characters"] == 8 + 9 + 12
    assert counts["residual_characters"] == 12
    assert (counts["hidden_items"], counts["gold_items"]) == (2, 3)
    assert counts["over_characters"] == 0  # the stand-in finds the names exactly
    assert person["residual"]["value"] == pytest.approx(12 / 29, abs=1e-4)
    assert person["hidden_whole"]["value"] == pytest.approx(2 / 3, abs=1e-4)
    rules = cnec["systems"]["rules"]["coverage"]
    assert rules["person"]["residual"]["value"] == 1.0
    assert rules["person"]["counts"]["text_characters"] == counts["text_characters"] > 0
    assert set(rules) == set(cnec["systems"]["rules"]["scores"]["partial"])
    assert ANY_TYPE in rules

    difference = cnec["comparisons"][0]["coverage"]["person"]
    assert difference["residual"]["delta"] == pytest.approx(12 / 29 - 1, abs=1e-4)
    assert difference["hidden_whole"]["delta"] == pytest.approx(2 / 3, abs=1e-4)

    text = markdown(results)
    assert "### Leak coverage" in text
    assert "| person | rules+gliner | 0.414 [" in text
    assert "Leak coverage, candidate minus baseline:" in text
    assert "\\label{tab:synthetic-cnec-2.0-dtest-coverage}" in latex(results)


def test_tables_of_a_results_file_without_coverage(tmp_path: Path):
    # Results written before leak coverage existed render exactly as they did.
    stored = Path(__file__).resolve().parents[2] / "experiments" / "results"
    shutil.copy(stored / "rq1-dev.json", tmp_path)
    assert main(["tables", str(tmp_path / "rq1-dev.json")]) == 0
    assert (tmp_path / "rq1-dev.md").read_text(encoding="utf-8") == (
        stored / "rq1-dev.md"
    ).read_text(encoding="utf-8")
    assert "Leak coverage" not in (tmp_path / "rq1-dev.tex").read_text(encoding="utf-8")


def test_no_corpus_text_in_the_results(resource_root: Path, tmp_path: Path):
    results = _run(resource_root, tmp_path, ScoredStandIn(FOUND))
    written = json.dumps(results, ensure_ascii=False) + markdown(results) + latex(results)
    for text in ("Novák", "Svobodovi", "Kováč", "Máriu", "example.cz", "777 123 456"):
        assert text not in written


def test_rerun_answers_from_the_cache(resource_root: Path, tmp_path: Path):
    first = _run(resource_root, tmp_path, ScoredStandIn(FOUND))
    assert first["_loads"] == 1
    second = _run(resource_root, tmp_path, ScoredStandIn({}))
    assert second["_loads"] == 0
    for key, corpus in second["corpora"].items():
        cache = corpus["systems"]["rules+gliner"]["cache"]
        assert cache["misses"] == 0, key
        assert (
            corpus["systems"]["rules+gliner"]["scores"]
            == first["corpora"][key]["systems"]["rules+gliner"]["scores"]
        )


def test_tables(resource_root: Path, tmp_path: Path):
    results = _run(resource_root, tmp_path, ScoredStandIn(FOUND))
    text = markdown(results)
    assert "## cnec-2.0/dtest · cs · dev" in text
    assert "### rules → rules+gliner (paired)" in text
    assert "| person | rules+gliner | 1.000 [1.00, 1.00] | 0.667 [" in text
    tex = latex(results)
    assert "\\begin{tabular}" in tex
    assert "rules+gliner" in tex
    assert "\\label{tab:synthetic-cnec-2.0-dtest-partial}" in tex
    assert "uner-sk-snk/dev+tokens" in tex


def test_value_formats():
    assert format_interval({"value": None, "low": None, "high": None}) == UNDEFINED
    assert format_interval({"value": 0.5, "low": None, "high": None}) == "0.500"
    assert format_difference({"delta": 0.1, "low": None, "high": None, "p_value": None}) == "+0.100"
    assert (
        format_difference({"delta": None, "low": None, "high": None, "p_value": None}) == UNDEFINED
    )


class TestConfig:
    def test_test_split_needs_the_final_stage(self):
        config = {**CONFIG, "datasets": [{"id": "cnec-2.0", "split": "etest"}]}
        with pytest.raises(ValueError, match="test data"):
            parse_config(config)
        assert parse_config({**config, "stage": "final"}).stage == "final"

    @pytest.mark.parametrize(
        ("change", "message"),
        [
            ({"colour": "red"}, "unknown keys"),
            ({"stage": "pilot"}, "stage must be"),
            ({"datasets": []}, "no datasets"),
            ({"systems": {}}, "no systems"),
            ({"compare": [["rules", "nametag"]]}, "not configured"),
            ({"resamples": 0}, "resamples must be"),
            ({"datasets": [{"id": "cnec-2.0"}]}, "needs 'id' and 'split'"),
            ({"datasets": [{"id": "conll", "split": "dev"}]}, "unknown dataset"),
            ({"datasets": [{"id": "cnec-2.0", "split": "dev"}]}, "no split"),
        ],
    )
    def test_invalid(self, change: dict, message: str):
        with pytest.raises(ValueError, match=message):
            parse_config({**CONFIG, **change})

    def test_types_restrict_scoring(self, resource_root: Path, tmp_path: Path):
        config = parse_config(
            {**CONFIG, "types": ["person"], "systems": {"rules": {}}, "compare": []}
        )
        results = run(config, resource_root=resource_root, cache_dir=tmp_path)
        assert results["corpora"]["cnec-2.0/dtest"]["scored_types"] == ["person"]

    def test_shipped_configs_parse(self, tmp_path: Path):
        folder = Path(__file__).resolve().parents[2] / "experiments" / "configs"
        # Training configs are checked in test_train; run configs may name the
        # models they train, found under a resource root once trained.
        configs = sorted(set(folder.glob("*.toml")) - set(folder.glob("train-*.toml")))
        assert configs
        for path in sorted(folder.rglob("train-*.toml")):
            model = tomllib.loads(path.read_text(encoding="utf-8"))["model"]
            register(tmp_path, trained_entry(id=model))
            # The same config retrained on MetaCentrum (docs/metacentrum.md, --tag gpu).
            register(tmp_path, trained_entry(id=f"{model}-gpu"))
        for path in configs:
            for system in tomllib.loads(path.read_text(encoding="utf-8"))["systems"].values():
                for seed in system.get("seeds", []):
                    register(tmp_path, trained_entry(id=replicate_id(system["model"], seed)))
        # A checker converted here instead of downloaded (scripts/convert_checker.py).
        converted = "eurollm-22b-instruct-q4"
        register(tmp_path, trained_entry(id=converted, uses=["checker"], engine="llama.cpp"))
        for path in configs:
            assert load_config(path, load_catalog(root=tmp_path)).name == path.stem


def test_command_line(resource_root: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    config = tmp_path / "rules.toml"
    config.write_text(
        'name = "rules-only"\nseed = 3\nresamples = 20\n'
        '[[datasets]]\nid = "cnec-2.0"\nsplit = "dtest"\n[systems.rules]\n',
        encoding="utf-8",
    )
    out = tmp_path / "results"
    root = ["--resource-root", str(resource_root)]
    assert main(["run", "--config", str(config), "--out", str(out), *root]) == 0
    stored = json.loads((out / "rules-only.json").read_text(encoding="utf-8"))
    assert stored["name"] == "rules-only"
    (out / "rules-only.md").unlink()
    assert main(["tables", str(out / "rules-only.json")]) == 0
    assert (out / "rules-only.md").exists()
    assert (out / "rules-only.tex").exists()

    assert main(["datasets", *root]) == 0
    printed = capsys.readouterr().out
    assert "cnec-2.0/dtest (dev, cs): 1 documents" in printed
    assert "cnec-2.0/train: not stored" in printed
    assert "Novák" not in printed


def test_a_final_run_is_not_repeated(
    resource_root: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    config = tmp_path / "final.toml"
    config.write_text(
        'name = "rules-final"\nstage = "final"\nseed = 3\nresamples = 20\n'
        '[[datasets]]\nid = "cnec-2.0"\nsplit = "etest"\n[systems.rules]\n',
        encoding="utf-8",
    )
    out = tmp_path / "results"
    out.mkdir()
    (out / "rules-final.json").write_text("{}", encoding="utf-8")
    root = ["--resource-root", str(resource_root)]
    assert main(["run", "--config", str(config), "--out", str(out), *root]) == 2
    assert "reads the test data once" in capsys.readouterr().err
    assert (out / "rules-final.json").read_text(encoding="utf-8") == "{}"


def test_counting_reads_test_splits_only_when_asked_for(
    resource_root: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    loaded: list[tuple[str, str]] = []

    def load(dataset: str, split: str, *args: Any, **kwargs: Any) -> Corpus:
        loaded.append((dataset, split))
        return load_corpus(dataset, split, *args, **kwargs)

    monkeypatch.setattr("experiments.__main__.load_corpus", load)
    root = ["--resource-root", str(resource_root)]

    assert main(["datasets", *root]) == 0
    printed = capsys.readouterr().out
    assert not [ref for ref in loaded if DATASETS[ref[0]].splits[ref[1]] is Role.TEST]
    assert "cnec-2.0/etest: test data, counted only with --final" in printed
    assert "cnec-2.0/dtest (dev, cs): 1 documents" in printed

    loaded.clear()
    assert main(["datasets", "--final", *root]) == 0
    assert ("cnec-2.0", "etest") in loaded
    assert "cnec-2.0/etest (test, cs): 1 documents" in capsys.readouterr().out


def test_the_earlier_name_and_the_catalog_id_run_one_model(resource_root: Path, tmp_path: Path):
    loads: list[str] = []

    def load(model_id: str) -> ScoredStandIn:
        loads.append(model_id)
        return ScoredStandIn(FOUND)

    config = {
        **CONFIG,
        "compare": [],
        "systems": {
            "rules+gliner": {"model": "gliner"},
            "rules+gliner-multi-v2.1": {"model": "gliner-multi-v2.1"},
        },
    }
    results = run(
        parse_config(config), resource_root=resource_root, cache_dir=tmp_path, load_model=load
    )
    assert loads == ["gliner-multi-v2.1"]
    for corpus in results["corpora"].values():
        systems = corpus["systems"]
        assert systems["rules+gliner"]["scores"] == systems["rules+gliner-multi-v2.1"]["scores"]
        assert systems["rules+gliner-multi-v2.1"]["cache"]["misses"] == 0


def test_a_model_trained_under_the_root_runs_as_a_system(resource_root: Path, tmp_path: Path):
    store_trained(resource_root, trained_entry())
    loads: list[str] = []

    def load(model_id: str) -> ScoredStandIn:
        loads.append(model_id)
        return ScoredStandIn(FOUND)

    config = {**CONFIG, "compare": [], "systems": {"tuned": {"model": "gliner-cs-tuned"}}}
    with pytest.raises(ValueError, match="unknown name model 'gliner-cs-tuned'"):
        parse_config(config)
    catalog = load_catalog(root=resource_root)
    results = run(
        parse_config(config, catalog),
        resource_root=resource_root,
        cache_dir=tmp_path,
        load_model=load,
    )
    assert loads == ["gliner-cs-tuned"]
    assert results["models"]["gliner-cs-tuned"] == trained_entry()["version"]
    # The cache is kept per weights: a model trained again under its id starts afresh.
    assert list(tmp_path.glob(f"gliner-cs-tuned@{trained_entry()['version']}/*/*.json"))


def test_a_trained_models_low_threshold_reads_the_low_cache(resource_root: Path, tmp_path: Path):
    store_trained(resource_root, trained_entry(threshold=0.04))
    stand_in = ScoredStandIn({**FOUND, "Karla Dvořáka": ("person", 0.05)})
    config = {
        **CONFIG,
        "datasets": [{"id": "cnec-2.0", "split": "dtest"}],
        "compare": [],
        "systems": {
            "tuned": {"model": "gliner-cs-tuned"},
            "tuned@0.3": {"model": "gliner-cs-tuned", "threshold": 0.3},
        },
    }
    results = run(
        parse_config(config, load_catalog(root=resource_root)),
        resource_root=resource_root,
        cache_dir=tmp_path / "cache",
        load_model=lambda _: stand_in,
    )
    assert sorted(set(stand_in.thresholds)) == [LOW_CACHE_FLOOR, CACHE_FLOOR]
    assert results["systems"]["tuned"]["threshold"] == 0.04
    assert results["systems"]["tuned"]["cache_floor"] == LOW_CACHE_FLOOR
    assert results["systems"]["tuned@0.3"]["threshold"] == 0.3
    systems = results["corpora"]["cnec-2.0/dtest"]["systems"]
    # Karla Dvořáka (0.05) passes the entry's 0.04, not the system's explicit 0.3.
    assert systems["tuned"]["scores"]["partial"]["person"]["counts"]["gold_matched"] == 3
    assert systems["tuned@0.3"]["scores"]["partial"]["person"]["counts"]["gold_matched"] == 2
    files = sorted(path.name for path in (tmp_path / "cache").rglob("*.json"))
    assert files == ["dtest.json", "dtest@floor0.02.json"]


def test_nametag_and_a_union_run_and_rerun_from_the_cache(resource_root: Path, tmp_path: Path):
    nametag = "nametag3-czech-cnec2.0-240830"
    config = {
        **CONFIG,
        "datasets": [{"id": "cnec-2.0", "split": "dtest"}],
        "compare": [["rules+gliner", "rules+gliner|nametag"]],
        "systems": {
            "rules+gliner": {"model": "gliner"},
            "rules+nametag": {"model": nametag},
            "rules+gliner|nametag": {"model": ["gliner", nametag]},
        },
    }
    loads: list[str] = []

    def load(model_id: str) -> Any:
        loads.append(model_id)
        if model_id == nametag:
            return StandInTagger({("Karla", "Dvořáka"): ("P", 0.95)})
        return ScoredStandIn(FOUND)

    def results() -> dict[str, Any]:
        return run(
            parse_config(config),
            resource_root=resource_root,
            cache_dir=tmp_path / "cache",
            load_model=load,
            load_splitter=lambda _: StandInSplitter(),
        )

    first = results()
    assert sorted(loads) == ["gliner-multi-v2.1", nametag]
    assert set(first["models"]) >= {nametag, "robeczech-base-v1.1-tokenizer"}
    systems = first["corpora"]["cnec-2.0/dtest"]["systems"]
    person = {
        name: system["scores"]["partial"]["person"]["counts"]["gold_matched"]
        for name, system in systems.items()
    }
    assert person == {"rules+gliner": 2, "rules+nametag": 1, "rules+gliner|nametag": 3}
    assert systems["rules+nametag"]["cache"] == {"hits": 0, "misses": 1}

    loads.clear()
    second = results()
    assert loads == []
    for system in second["corpora"]["cnec-2.0/dtest"]["systems"].values():
        assert system["cache"]["misses"] == 0


def test_a_low_threshold_reads_its_own_cache(resource_root: Path, tmp_path: Path):
    nametag = "nametag3-czech-cnec2.0-240830"
    config = {
        **CONFIG,
        "datasets": [{"id": "cnec-2.0", "split": "dtest"}],
        "compare": [["rules+gliner", "rules+gliner@0.04"]],
        "systems": {
            "rules+gliner": {"model": "gliner"},
            "rules+gliner@0.04": {"model": "gliner", "threshold": 0.04},
            "rules+nametag": {"model": nametag},
            "rules+gliner@0.04|nametag": {"model": ["gliner", nametag], "threshold": 0.04},
        },
    }
    gliner = ScoredStandIn({**FOUND, "Karla Dvořáka": ("person", 0.05)})
    loads: list[str] = []

    def load(model_id: str) -> Any:
        loads.append(model_id)
        return StandInTagger({}) if model_id == nametag else gliner

    def results() -> dict[str, Any]:
        return run(
            parse_config(config),
            resource_root=resource_root,
            cache_dir=tmp_path / "cache",
            load_model=load,
            load_splitter=lambda _: StandInSplitter(),
        )

    first = results()
    assert sorted(set(gliner.thresholds)) == [LOW_CACHE_FLOOR, CACHE_FLOOR]
    assert sorted(loads) == ["gliner-multi-v2.1", nametag]  # one tagger for both floors
    systems = first["corpora"]["cnec-2.0/dtest"]["systems"]
    person = {
        name: system["scores"]["partial"]["person"]["counts"]["gold_matched"]
        for name, system in systems.items()
    }
    # Karla Dvořáka (0.05) lies below 0.1: only the low cache holds it.
    assert person["rules+gliner"] == 2
    assert person["rules+gliner@0.04"] == 3
    assert person["rules+gliner@0.04|nametag"] == 3
    assert first["systems"]["rules+gliner@0.04"]["cache_floor"] == LOW_CACHE_FLOOR
    files = sorted(path.name for path in (tmp_path / "cache").rglob("*.json"))
    assert files == ["dtest.json", "dtest.json", "dtest@floor0.02.json"]

    loads.clear()
    second = results()
    assert loads == []
    for system in second["corpora"]["cnec-2.0/dtest"]["systems"].values():
        assert system["cache"]["misses"] == 0


@pytest.fixture
def cuda(monkeypatch: pytest.MonkeyPatch) -> None:
    """A node with an NVIDIA card, as torch would report it; CI has neither."""
    torch = types.SimpleNamespace(
        cuda=types.SimpleNamespace(get_device_name=lambda index: f"NVIDIA L40S #{index}"),
        version=types.SimpleNamespace(cuda="13.0"),
    )
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setattr(run_module, "device_available", lambda device: device != "mps")


@pytest.mark.usefixtures("cuda")
def test_a_gpu_run_has_a_cache_of_its_own_and_records_the_card(resource_root: Path, tmp_path: Path):
    nametag = "nametag3-czech-cnec2.0-240830"
    config = {
        **CONFIG,
        "datasets": [{"id": "cnec-2.0", "split": "dtest"}],
        "compare": [],
        "systems": {"rules+gliner": {"model": "gliner"}, "rules+nametag": {"model": nametag}},
    }
    gliner = ScoredStandIn(FOUND)

    def results(device: str) -> dict[str, Any]:
        return run(
            parse_config(config),
            resource_root=resource_root,
            cache_dir=tmp_path / "cache",
            load_model=lambda model_id: StandInTagger({}) if model_id == nametag else gliner,
            load_splitter=lambda _: StandInSplitter(),
            device=device,
        )

    on_cuda = results("cuda")
    machine = on_cuda["machine"]
    assert (machine["device"], machine["gpu"], machine["cuda"]) == (
        "cuda",
        "NVIDIA L40S #0",
        "13.0",
    )
    files = sorted(path.name for path in (tmp_path / "cache").rglob("*.json"))
    assert files == ["dtest.json", "dtest@cuda.json"]  # NameTag runs on the CPU

    # The CPU never answers from what the GPU predicted, nor the GPU from the CPU's.
    on_cpu = results("cpu")
    assert gliner.calls == 2
    assert on_cpu["machine"]["device"] == "cpu"
    assert "gpu" not in on_cpu["machine"]
    systems = on_cpu["corpora"]["cnec-2.0/dtest"]["systems"]
    assert systems["rules+gliner"]["cache"]["hits"] == 0
    assert systems["rules+nametag"]["cache"]["misses"] == 0
    again = results("cuda")["corpora"]["cnec-2.0/dtest"]["systems"]["rules+gliner"]
    assert again["cache"]["misses"] == 0
    assert gliner.calls == 2


def test_each_nametag_tagset_is_loaded_and_cached_apart(resource_root: Path, tmp_path: Path):
    multilingual = "nametag3-multilingual-260521"
    config = {
        **CONFIG,
        "datasets": [{"id": "cnec-2.0", "split": "dtest"}],
        "compare": [],
        "systems": {
            "conll": {"model": multilingual},
            "onto": {"model": multilingual, "tagset": "onto"},
        },
    }
    loads: list[tuple[str, ...]] = []

    def load(model_id: str, *options: str) -> StandInTagger:
        loads.append((model_id, *options))
        found = {("Jan", "Novák"): ("PERSON", 0.9)} if options == ("onto",) else {}
        return StandInTagger(found)

    def results() -> dict[str, Any]:
        return run(
            parse_config(config),
            resource_root=resource_root,
            cache_dir=tmp_path / "cache",
            load_model=load,
            load_splitter=lambda _: StandInSplitter(),
        )

    first = results()
    assert loads == [(multilingual,), (multilingual, "onto")]
    assert first["systems"]["onto"]["tagset"] == "onto"
    assert "tagset" not in first["systems"]["conll"]
    files = sorted(path.name for path in (tmp_path / "cache").rglob("*.json"))
    assert files == ["dtest.json", "dtest@onto.json"]
    systems = first["corpora"]["cnec-2.0/dtest"]["systems"]
    assert systems["onto"]["scores"]["partial"]["person"]["counts"]["gold_matched"] > 0
    assert systems["conll"]["scores"]["partial"]["person"]["counts"]["gold_matched"] == 0

    again = results()["corpora"]["cnec-2.0/dtest"]["systems"]
    assert again["onto"]["cache"]["misses"] == 0
    assert len(loads) == 2


def test_a_device_torch_cannot_reach_is_refused_before_any_data_is_read(
    resource_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    def no_data(*_: object) -> None:
        raise AssertionError("data read for a device that is not there")

    monkeypatch.setattr(run_module, "device_available", lambda device: False)
    monkeypatch.setattr(run_module, "load_corpus", no_data)
    with pytest.raises(RuntimeError, match="'cuda' is not available"):
        run(parse_config(CONFIG), resource_root=resource_root, cache_dir=tmp_path, device="cuda")
    with pytest.raises(ValueError, match="device must be one of"):
        run(parse_config(CONFIG), resource_root=resource_root, cache_dir=tmp_path, device="rocm")


@pytest.mark.usefixtures("cuda")
def test_the_command_runs_on_the_device_it_is_given(resource_root: Path, tmp_path: Path):
    config = tmp_path / "rules.toml"
    config.write_text(
        'name = "rules-only"\nseed = 3\nresamples = 20\n'
        '[[datasets]]\nid = "cnec-2.0"\nsplit = "dtest"\n[systems.rules]\n',
        encoding="utf-8",
    )
    out = tmp_path / "results"
    arguments = ["--config", str(config), "--out", str(out), "--resource-root", str(resource_root)]
    assert main(["run", *arguments]) == 0
    assert json.loads((out / "rules-only.json").read_text("utf-8"))["machine"]["device"] == "cpu"
    assert main(["run", *arguments, "--device", "cuda"]) == 0
    stored = json.loads((out / "rules-only.json").read_text("utf-8"))["machine"]
    assert (stored["device"], stored["gpu"]) == ("cuda", "NVIDIA L40S #0")
    assert main(["errors", *arguments, "--device", "cuda"]) == 0
    errors = json.loads((out / "rules-only-errors.json").read_text("utf-8"))["machine"]
    assert errors["device"] == "cuda"
