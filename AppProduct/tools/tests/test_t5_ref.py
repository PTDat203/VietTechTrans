"""Tests for the evidence bookkeeping of tools/mt/t5_ref.py: which --onnx NAME=PATH compare, bench and ram take, which
saved predictions and teacher-forced files compare reuses, attaches and sets aside (unreadable ones included), how
summarize merges eval shards, which --summary files record embeds (and package_mt.py --quality accepts). Models,
tokenizer, metrics, teacher forcing and ram's child processes are stubs, files live in temporary folders: no ONNX Runtime
session, no evidence/ file is written (one test reads the committed run files when present).

Run from AppProduct with the repo .venv:

    ..\\.venv\\Scripts\\python.exe -m unittest discover -s tools/tests -v
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mt"))

try:
    import t5_ref  # noqa: E402  (imports numpy and onnxruntime)
except ImportError as exc:  # both are in the repo .venv
    t5_ref, MISSING = None, f"t5_ref is not importable: {exc}"
else:
    MISSING = ""

try:
    import package_mt  # noqa: E402  (imports onnx and t5_ref)
except ImportError as exc:
    package_mt, MISSING_PACKAGE_MT = None, f"package_mt is not importable: {exc}"
else:
    MISSING_PACKAGE_MT = ""

DIRECTIONS = ("en_to_vi", "vi_to_en")  # = t5_ref.DIRECTIONS / SETS
SETS = ("general_validation", "selection_validation")
AGREE = {"A": 1, "B": 2}  # teacher-forced steps (of 2) on the HF token per row: top-1 agreement 0.5 on graph A, 1.0 on B


def sample(per_set: int = 1) -> list[dict]:
    """compare's sample with --per-set per_set: rows r1..r<per_set> of each direction and set."""
    return [{"key": f"{d}/{s}/r{i}", "direction": d, "set": s, "row_id": f"r{i}", "source": f"source {s} {i}",
             "reference": f"ref {s} {i}", "baseline": {"student_v1_pytorch": "v1", "student_v1_app_q4r": "v1 q4r"}}
            for d in DIRECTIONS for s in SETS for i in range(1, per_set + 1)]


KEYS = [r["key"] for r in sample()]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def first_format(agree: int, keys: list[str] = KEYS) -> dict:
    """A teacher_forced.json as committed in evidence/phase04/mt_core9_variants: rows only, no identity."""
    return {"reference": "hf_fp32.predictions.jsonl output_ids",
            "rows": {k: {"steps": 2, "agree": agree, "logp": [-0.1 * agree, -0.2]} for k in keys}}


def unreadable(data: bytes) -> str:
    """Why t5_ref.read_json_object refuses a file holding data (a write cut short, a UTF-8 BOM, not an object)."""
    try:
        value = json.loads(data.decode("utf-8"))
    except ValueError as exc:
        return f"unreadable: {exc}"
    assert not isinstance(value, dict), "readable"
    return "unreadable: not a JSON object"


# compare_systems / onnx_specs: the start of the message for a NAME given twice, before the clashing specs.
GIVEN_TWICE = "--onnx NAME given more than once (NAMEs are compared ignoring case, as Windows compares file names): "


def fake_score(hyps, refs, metric_config) -> dict:
    return {"rows": len(hyps), "core9": {"chrF++": 50.0, "BLEU": 20.0}, "phase03": {"chrF++": 50.0, "BLEU": 20.0}}


class FakeOnnx:
    """OnnxT5 stand-in: the graph is the text of its .onnx file."""

    def __init__(self, path, threads=0):
        self.tag = Path(path).read_text(encoding="utf-8")


class FakeHf:
    def __init__(self, candidate=None, use_cache=False, threads=0):
        self.tag = "hf"


@unittest.skipIf(t5_ref is None, MISSING)
class CompareTests(unittest.TestCase):
    """cmd_compare (and write_compare_summary) on a 4-row sample; translating and teacher forcing record the graph."""

    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.out = self.tmp / "compare"
        q4r = self.tmp / "q4r"  # the Phase 03 prediction files sample.json hashes
        q4r.mkdir()
        for d in DIRECTIONS:
            for s in SETS:
                (q4r / f"{d}_{s}.predictions.jsonl").write_text("{}\n", encoding="utf-8")
        self.candidate = self.tmp / "candidate"  # --candidate: what HF fp32 loads, pinned by its manifest.json
        self.candidate.mkdir()
        (self.candidate / "model.safetensors").write_text("weights 1", encoding="utf-8")
        self.write_manifest("weights 1")
        self.translated: list[tuple[str, str]] = []  # (system, graph) of each translation run
        self.forced: list[str] = []  # graph of each teacher-forced run
        self.output_ids: dict[str, list[int]] = {}  # output_ids per model tag (graph text, "hf"); [7, 1] when absent
        self.enterContext(mock.patch.multiple(
            t5_ref, Q4R_DIR=q4r, sample_rows=lambda per_set=100: sample(per_set),
            load_tokenizer=lambda candidate=None: object(), OnnxT5=FakeOnnx, HfT5=FakeHf, onnx_info=self.onnx_info,
            run_rows=self.run_rows, teacher_forced_stats=self.teacher_forced_stats, score=fake_score,
            core9_metric_config=lambda: {}, metric_signatures=lambda metric_config: {},
            paired_bootstrap_chrf=lambda *args, **kwargs: {"delta": 0.0}))
        self.enterContext(mock.patch.dict(sys.modules, {"torch": types.SimpleNamespace(get_num_threads=lambda: 1)}))

    @staticmethod
    def onnx_info(path) -> dict:
        return {"path": str(path), "bytes": Path(path).stat().st_size, "sha256": t5_ref.sha256_file(path), "build": None}

    def run_rows(self, model, tok, rows, label, progress_every=50) -> list[dict]:
        self.translated.append((label, model.tag))
        text = f"{model.tag} translation"
        ids = self.output_ids.get(model.tag, [7, 1])
        return [{k: r[k] for k in r if k != "baseline"} | {
            "src_tokens": 4, "out_tokens": len(ids), "output_ids": list(ids), "eos_found": True, "cap_hit": False,
            "raw_prediction": text, "prediction": text, "app_max_new_tokens": 28, "app_out_tokens": len(ids),
            "app_unfinished": False, "app_prediction": text, "steps": len(ids), "ms_encoder": 1.0, "ms_decoder": 2.0,
            "ms": 3.0 + len(self.translated), "baseline": r["baseline"]} for r in rows]  # timings differ per run

    def teacher_forced_stats(self, model, tok, rows, hf_rows) -> dict:
        self.forced.append(model.tag)
        _ = [hf_rows[r["key"]]["output_ids"] for r in rows]  # what the real one follows (KeyError on another sample)
        return first_format(AGREE[model.tag], [r["key"] for r in rows])

    def build(self, name: str, graph: str) -> None:
        (self.tmp / f"{name}.onnx").write_text(graph, encoding="utf-8")

    def write_manifest(self, weights: str) -> None:
        manifest = {"files": {"model.safetensors": {"bytes": len(weights), "sha256": sha(weights.encode())}}}
        (self.candidate / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    def compare(self, *systems: str, hf: bool = False, redo: bool = False, teacher_forced: bool = False,
                per_set: int = 1, hf_use_cache: bool = False) -> str:
        """cmd_compare as the CLI runs it (--onnx <name>=<tmp>/<name>.onnx, or NAME=PATH as given); returns what it
        printed."""
        onnx = [s if "=" in s else f"{s}={self.tmp / (s + '.onnx')}" for s in systems]
        args = argparse.Namespace(out=self.out, hf=hf, onnx=onnx, per_set=per_set, redo=redo, teacher_forced=teacher_forced,
                                  threads=2, candidate=self.candidate, hf_use_cache=hf_use_cache)
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            self.assertEqual(t5_ref.cmd_compare(args), 0)
        return printed.getvalue()

    def summary(self) -> dict:
        return json.loads((self.out / "summary.json").read_text(encoding="utf-8"))

    def top1(self, name: str) -> list:
        """Teacher-forced top-1 agreement in summary.json per direction (None: left out)."""
        by_direction = self.summary()["systems"][name]["by_direction"]
        return [by_direction[d].get("teacher_forced_vs_hf", {}).get("top1_agree") for d in DIRECTIONS]

    def files(self, pattern: str = "*") -> dict[str, bytes]:
        """Bytes of the files in --out (matching pattern)."""
        return {p.name: p.read_bytes() for p in sorted(self.out.glob(pattern))} if self.out.exists() else {}

    # --- F1: predictions reused although the --onnx file was rebuilt
    def test_predictions_of_a_rebuilt_graph_are_translated_again(self) -> None:
        # The predictions of graph A stayed under x after x.onnx became graph B; the teacher forcing of B was left out
        # of summary.json with advice (rerun compare --teacher-forced) that changed nothing.
        self.build("x", "A")
        self.compare("x", hf=True, teacher_forced=True)
        self.assertEqual(self.top1("x"), [0.5, 0.5])
        self.build("x", "B")
        printed = self.compare("x", hf=True, teacher_forced=True)
        self.assertIn(f"[x] x.meta.json records graph {sha(b'A')}", printed)
        self.assertIn(f"is {sha(b'B')}: translating again", printed)
        self.assertEqual((self.translated[-1], self.forced[-1]), (("x", "B"), "B"))
        system = self.summary()["systems"]["x"]
        self.assertEqual(system["meta"]["sha256"], sha(b"B"))
        self.assertEqual({r["prediction"] for r in t5_ref.read_jsonl(self.out / "x.predictions.jsonl")}, {"B translation"})
        self.assertEqual(self.top1("x"), [1.0, 1.0])
        self.assertNotIn("left out", printed)

    def test_predictions_of_the_same_graph_are_reused(self) -> None:
        self.build("x", "A")
        self.compare("x", hf=True, teacher_forced=True)
        done = (list(self.translated), list(self.forced))
        printed = self.compare("x", hf=True, teacher_forced=True)
        self.assertEqual((self.translated, self.forced), done)  # nothing computed again
        self.assertIn("[hf_fp32] reuse", printed)
        self.assertIn("[x] reuse", printed)
        self.assertEqual(self.top1("x"), [0.5, 0.5])

    def test_advice_on_a_left_out_file_converges(self) -> None:
        # The state F1 left behind: x's predictions from graph A, its teacher forcing (identity recorded) from graph B,
        # the file now at x's path. Rerunning as advised used to reuse both and leave the file out again.
        self.build("x", "A")
        self.compare("x", hf=True)
        self.build("x", "B")
        t5_ref.write_json(self.out / "x.teacher_forced.json", {
            "model_sha256": sha(b"B"), "hf_predictions_sha256": t5_ref.sha256_file(self.out / "hf_fp32.predictions.jsonl"),
            "keys_sha256": t5_ref.keys_sha256(KEYS), **first_format(AGREE["B"])})
        printed = self.compare()  # summary only: which side is stale is not known here
        self.assertIn(f"[x] x.teacher_forced.json was computed on graph {sha(b'B')}, the predictions on {sha(b'A')}: "
                      "left out (rerun compare --teacher-forced --onnx x=PATH)", printed)
        self.assertEqual(self.top1("x"), [None, None])
        self.compare("x", teacher_forced=True)  # as advised
        self.assertEqual((self.translated[-1], self.forced), (("x", "B"), []))  # B's teacher forcing kept
        self.assertEqual(self.top1("x"), [1.0, 1.0])

    def test_missing_onnx_file_stops_compare(self) -> None:
        with self.assertRaises(SystemExit) as raised:
            self.compare("x")
        self.assertIn("no such --onnx file: x=", str(raised.exception))
        self.assertEqual((self.translated, self.out.exists()), ([], False))

    # --- N2: one NAME for two graphs
    def test_a_name_given_twice_stops_compare(self) -> None:
        # compare --onnx x=a.onnx --onnx x=b.onnx wrote both graphs' predictions to x.* and recorded the teacher forcing
        # of a.onnx under b.onnx's hash, next to b.onnx's predictions, where later runs kept attaching it.
        self.build("a", "A")
        self.build("b", "B")
        a, b = self.tmp / "a.onnx", self.tmp / "b.onnx"
        with self.assertRaises(SystemExit) as raised:
            self.compare(f"x={a}", f"x={b}", hf=True, teacher_forced=True)
        self.assertIn(f"{GIVEN_TWICE}x={a}, x={b}; each graph needs its own NAME", str(raised.exception))
        self.assertEqual((self.translated, self.forced, self.out.exists()), ([], [], False))  # stopped before any work
        for spec, message in ((f"hf_fp32={a}", "hf_fp32 names the HF fp32 reference (--hf)"),
                              ("x", "expected NAME=PATH"), (f"={a}", "expected NAME=PATH"), ("x=", "expected NAME=PATH")):
            with self.subTest(spec=spec):
                with self.assertRaises(SystemExit) as raised:
                    t5_ref.compare_systems([spec], hf=False)
                self.assertIn(f"--onnx {spec}: {message}", str(raised.exception))
        self.compare(f"x={a}", f"y={b}", f"z={b}", hf=True, teacher_forced=True)  # one graph per NAME (a file may have two)
        self.assertEqual(self.forced, ["A", "B", "B"])
        self.assertEqual([self.top1(n) for n in "xyz"], [[0.5, 0.5], [1.0, 1.0], [1.0, 1.0]])

    # --- R3-1: a NAME is a file name in --out, which Windows compares ignoring case
    def test_names_equal_ignoring_case_stop_compare(self) -> None:
        # On Windows, compare --onnx HF_FP32=a.onnx (no --hf) overwrote hf_fp32.predictions.jsonl and hf_fp32.meta.json
        # with graph a's output (the ~10-minute HF reference); --onnx x=a.onnx --onnx X=b.onnx shared the files x.*: both
        # were translated and teacher-forced on every run and summary.json kept one of them.
        self.build("a", "A")
        self.build("b", "B")
        a, b = self.tmp / "a.onnx", self.tmp / "b.onnx"
        self.compare(f"x={a}", hf=True, teacher_forced=True)
        before = (list(self.translated), list(self.forced), self.files())
        for specs, flags, message in (
                ([f"HF_FP32={a}"], {}, f"--onnx HF_FP32={a}: hf_fp32 names the HF fp32 reference (--hf), give the graph "
                                       "another NAME (NAMEs are compared ignoring case)"),
                ([f"x={a}", f"X={b}"], {"hf": True, "teacher_forced": True},
                 f"{GIVEN_TWICE}x={a}, X={b}; each graph needs its own NAME"),
                ([f"x={a}", f"y={b}", f"Y={a}", f"X={a}"], {"hf": True}, f"{GIVEN_TWICE}x={a}, X={a}; y={b}, Y={a}; each graph")):
            with self.subTest(specs=specs):
                with self.assertRaises(SystemExit) as raised:
                    self.compare(*specs, **flags)
                self.assertIn(f"compare: {message}", str(raised.exception))
                self.assertEqual((self.translated, self.forced, self.files()), before)  # stopped before any work
        self.compare(f"x={a}", f"Y={b}", hf=True, teacher_forced=True)  # NAMEs that differ beyond case, in any case
        self.assertEqual(sorted(self.summary()["systems"]), ["Y", "hf_fp32", "x"])
        self.assertEqual((self.top1("x"), self.top1("Y"), self.forced), ([0.5, 0.5], [1.0, 1.0], ["A", "B"]))

    def test_names_unusable_in_a_windows_file_name_stop_compare(self) -> None:
        # A NAME with a path separator put its files in a subfolder of --out or outside it, where the summary never looks;
        # one with ':' (a drive, or a stream of a stray file), *?"<>| or a control character failed only when the
        # predictions were written, after the translation; before Windows 11, NUL.predictions.jsonl is the device NUL.
        self.build("a", "A")
        a = self.tmp / "a.onnx"
        for name, problem in (("sub/x", "holds '/'"), ("..\\x", "holds '\\\\'"), ("x:y", "holds ':'"),
                              ('q4*"b"', "holds '\"' '*'"), ("a\tb", "holds '\\t'"), ("nul", "starts with the device name NUL"),
                              ("Com1.v2", "starts with the device name COM1")):
            with self.subTest(name=name):
                with self.assertRaises(SystemExit) as raised:
                    self.compare(f"{name}={a}", hf=True)
                self.assertIn(f"compare: --onnx {name}={a}: NAME {problem}, which a Windows file name cannot",
                              str(raised.exception))
                self.assertEqual((self.translated, self.out.exists()), ([], False))
        # The NAMEs of the committed evidence and the README, and other usable ones, pass.
        names = ["fp32", "q4r_b16c", "q44_b16c", "q44_b32c", "q4re8_b16c", "q4_b16c", "q4r_b16c_a0", "q4r_b32c", "q8_b32",
                 "Q44.b16c-v2 (rebuilt)", "console", "nul_x"]
        self.assertEqual(t5_ref.compare_systems([f"{n}={a}" for n in names], hf=True),
                         [("hf_fp32", None)] + [(n, str(a)) for n in names])

    # --- F2 / N3: teacher-forced files of the first format (no identity) when predictions are written again
    def test_first_format_file_of_a_replaced_graph_is_renamed_stale(self) -> None:
        # compare --redo (no --teacher-forced) attached the first-format file of graph A to the new predictions of
        # graph B, and record copied it into run.json. Round 1 deleted it; the evidence folders are not in git, so it is
        # now renamed <name>.teacher_forced.stale.json, which nothing reads.
        self.build("x", "A")
        self.compare("x", hf=True)
        t5_ref.write_json(self.out / "x.teacher_forced.json", first_format(AGREE["A"]))
        self.compare("x")
        self.assertEqual(self.top1("x"), [0.5, 0.5])  # attached while nothing is translated again
        first = (self.out / "x.teacher_forced.json").read_bytes()
        t5_ref.write_json(self.out / "x.teacher_forced.stale.json", {"set aside": "earlier"})
        self.build("x", "B")
        printed = self.compare("x", redo=True)
        self.assertIn("[x] x.teacher_forced.json renamed to x.teacher_forced.stale.json (first format, no identity): "
                      f"computed on graph {sha(b'A')}, x is now {sha(b'B')}", printed)
        self.assertEqual(self.files("x.teacher_forced*.json"), {"x.teacher_forced.stale.json": first})  # older one replaced
        self.assertEqual(self.top1("x"), [None, None])
        self.compare("x")
        self.assertEqual(self.top1("x"), [None, None])  # never attached
        self.compare("x", teacher_forced=True)
        self.assertEqual((self.forced, self.top1("x")), (["B"], [1.0, 1.0]))
        self.assertEqual((self.out / "x.teacher_forced.stale.json").read_bytes(), first)  # never read nor rewritten

    def test_redo_on_the_same_graph_keeps_the_first_format_file(self) -> None:
        # compare --redo on an unchanged graph removed its first-format file, which still held: teacher forcing depends
        # only on the graph and the HF output_ids.
        self.build("x", "A")
        self.compare("x", hf=True)
        t5_ref.write_json(self.out / "x.teacher_forced.json", first_format(AGREE["A"]))
        kept = self.files("x.teacher_forced*.json")
        printed = self.compare("x", redo=True)
        self.assertEqual(self.translated[-1], ("x", "A"))  # translated again
        self.assertNotIn("renamed", printed)
        self.assertEqual(self.files("x.teacher_forced*.json"), kept)
        self.assertEqual(self.top1("x"), [0.5, 0.5])

    def test_hf_translated_again_to_the_same_ids_keeps_first_format_files(self) -> None:
        # compare --hf --redo removed every first-format file even when HF fp32 gave the same output_ids again (a
        # deterministic run), the paths that teacher forcing follows.
        self.build("fp32", "A")
        self.build("x", "B")
        self.compare("fp32", "x", hf=True)
        for name, graph in (("fp32", "A"), ("x", "B")):
            t5_ref.write_json(self.out / f"{name}.teacher_forced.json", first_format(AGREE[graph]))
        kept = self.files("*.teacher_forced*.json")
        printed = self.compare(hf=True, redo=True)
        self.assertEqual(self.translated[-1], ("hf_fp32", "hf"))
        self.assertNotIn("renamed", printed)
        self.assertEqual(self.files("*.teacher_forced*.json"), kept)
        self.assertEqual((self.top1("fp32"), self.top1("x")), ([0.5, 0.5], [1.0, 1.0]))

    def test_teacher_forcing_along_replaced_hf_predictions_is_left_out(self) -> None:
        # HF predictions translated again to other output_ids (compare --hf --redo) left the teacher forcing along the
        # old ones attached: x's file records the old hf_predictions_sha256, y's is of the first format.
        self.build("x", "A")
        self.build("y", "A")
        self.compare("x", "y", hf=True, teacher_forced=True)
        t5_ref.write_json(self.out / "y.teacher_forced.json", first_format(AGREE["A"]))
        self.compare()
        self.assertEqual((self.top1("x"), self.top1("y")), ([0.5, 0.5], [0.5, 0.5]))
        before = self.files("*.teacher_forced*.json")
        self.output_ids["hf"] = [8, 1]
        printed = self.compare(hf=True, redo=True)
        self.assertIn("[hf_fp32] y.teacher_forced.json renamed to y.teacher_forced.stale.json (first format, no identity): "
                      "the HF fp32 output_ids changed on 4 of 4 rows", printed)
        self.assertIn("[x] x.teacher_forced.json follows other HF fp32 predictions than hf_fp32.predictions.jsonl: "
                      "left out (rerun compare --teacher-forced --onnx x=PATH)", printed)
        # The file with an identity stays where it is (rejected by it); the first-format one is only renamed.
        set_aside = {"x.teacher_forced.json": before["x.teacher_forced.json"],
                     "y.teacher_forced.stale.json": before["y.teacher_forced.json"]}
        self.assertEqual(self.files("*.teacher_forced*.json"), set_aside)
        self.assertEqual((self.top1("x"), self.top1("y")), ([None, None], [None, None]))
        self.output_ids["hf"] = [9, 1]
        self.assertNotIn("renamed", self.compare(hf=True, redo=True))  # a .stale.json is no live file: left alone
        self.assertEqual(self.files("*.teacher_forced*.json"), set_aside)
        self.compare("x", "y", teacher_forced=True)
        self.assertEqual(self.forced[-2:], ["A", "A"])
        self.assertEqual((self.top1("x"), self.top1("y")), ([0.5, 0.5], [0.5, 0.5]))
        self.assertEqual((self.out / "y.teacher_forced.stale.json").read_bytes(), before["y.teacher_forced.json"])

    def test_first_format_files_are_kept_while_nothing_is_translated_again(self) -> None:
        # The committed evidence: first-format files computed after every prediction file, fp32's as the reference.
        self.build("fp32", "A")
        self.build("x", "B")
        self.compare("fp32", "x", hf=True)
        for name, graph in (("fp32", "A"), ("x", "B")):
            t5_ref.write_json(self.out / f"{name}.teacher_forced.json", first_format(AGREE[graph]))
        files = self.files("*.teacher_forced*.json")
        done = list(self.translated)
        self.compare("fp32", "x", hf=True, teacher_forced=True)
        self.assertEqual((self.translated, self.forced), (done, []))
        self.assertEqual(self.files("*.teacher_forced*.json"), files)
        self.assertEqual((self.top1("fp32"), self.top1("x")), ([0.5, 0.5], [1.0, 1.0]))
        tf = self.summary()["systems"]["x"]["by_direction"]["en_to_vi"]["teacher_forced_vs_hf"]
        self.assertAlmostEqual(tf["mean_abs_dlogp_vs_fp32"], 0.05)  # |-0.2 - -0.1| on half of the steps

    # --- R3-3: the other two ways the HF output_ids can no longer be checked
    def test_first_format_files_without_previous_hf_predictions_are_renamed_stale(self) -> None:
        # With hf_fp32.predictions.jsonl gone, nothing tells which HF output_ids they followed.
        self.build("fp32", "A")
        self.build("x", "B")
        self.compare("fp32", "x", hf=True)
        for name, graph in (("fp32", "A"), ("x", "B")):
            t5_ref.write_json(self.out / f"{name}.teacher_forced.json", first_format(AGREE[graph]))
        before = self.files("*.teacher_forced.json")
        (self.out / "hf_fp32.predictions.jsonl").unlink()
        printed = self.compare(hf=True)
        for name in ("fp32", "x"):
            self.assertIn(f"[hf_fp32] {name}.teacher_forced.json renamed to {name}.teacher_forced.stale.json (first format, "
                          "no identity): no previous HF fp32 predictions to check it against", printed)
        self.assertEqual(self.files("*.teacher_forced*.json"),
                         {name.replace(".json", ".stale.json"): data for name, data in before.items()})
        self.assertEqual((self.top1("fp32"), self.top1("x")), ([None, None], [None, None]))

    def test_first_format_files_of_another_hf_sample_are_renamed_stale(self) -> None:
        # compare --hf --per-set 2 after a --per-set 1 run: the HF output_ids of the new rows were never followed.
        self.build("x", "A")
        self.compare("x", hf=True)
        t5_ref.write_json(self.out / "x.teacher_forced.json", first_format(AGREE["A"]))
        first = (self.out / "x.teacher_forced.json").read_bytes()
        printed = self.compare("x", hf=True, teacher_forced=True, per_set=2)
        self.assertIn("[hf_fp32] x.teacher_forced.json renamed to x.teacher_forced.stale.json (first format, no identity): "
                      "the previous HF fp32 predictions held another sample", printed)
        self.assertEqual((self.out / "x.teacher_forced.stale.json").read_bytes(), first)
        self.assertEqual((self.forced, self.top1("x")), (["A"], [0.5, 0.5]))  # computed again on the new sample

    # --- R3-2: a teacher_forced.json that cannot be read (a write cut short, a UTF-8 BOM, another JSON value)
    def test_unreadable_teacher_forced_files_are_set_aside_after_the_translation(self) -> None:
        # set_aside_first_format parsed them unguarded after the translation and before the predictions were written:
        # compare stopped and the translation was lost; when the HF output_ids changed, one such file of any system threw
        # away the HF fp32 translation (~10 min).
        self.build("fp32", "A")
        for name in ("x", "y", "z"):
            self.build(name, "B")
        self.compare("fp32", "x", "y", "z", hf=True)
        first = json.dumps(first_format(AGREE["B"]), indent=2).encode("utf-8")
        # A BOM, a write cut short, another JSON value, and UTF-16 as PowerShell 5.1 saves it (no UTF-8 at all, so
        # read_text raises UnicodeDecodeError rather than JSONDecodeError).
        bad = {"fp32": b"\xef\xbb\xbf" + first, "x": first[:40], "y": b"[1, 2]\n", "z": first.decode("utf-8").encode("utf-16")}
        for name, data in bad.items():
            (self.out / f"{name}.teacher_forced.json").write_bytes(data)
        self.output_ids["hf"] = [8, 1]
        printed = self.compare(hf=True, redo=True)  # other HF output_ids: every system's file is stale
        for name, data in bad.items():
            self.assertIn(f"[hf_fp32] {name}.teacher_forced.json renamed to {name}.teacher_forced.stale.json "
                          f"({unreadable(data)}): the HF fp32 output_ids changed on 4 of 4 rows", printed)
        self.assertIn("(unreadable: Unexpected UTF-8 BOM (decode using utf-8-sig): line 1 column 1 (char 0))", printed)
        self.assertIn("(unreadable: 'utf-8' codec can't decode byte 0xff in position 0: invalid start byte)", printed)
        self.assertEqual(self.files("*.teacher_forced*.json"),
                         {f"{name}.teacher_forced.stale.json": data for name, data in bad.items()})  # bytes kept
        self.assertEqual({r["output_ids"][0] for r in t5_ref.read_jsonl(self.out / "hf_fp32.predictions.jsonl")}, {8})
        (self.out / "x.teacher_forced.json").write_bytes(first[:40])
        self.build("x", "A")  # a graph rebuilt: its unreadable file goes the same way, its predictions are written
        printed = self.compare("x")
        self.assertIn(f"[x] x.teacher_forced.json renamed to x.teacher_forced.stale.json ({unreadable(first[:40])}): "
                      f"computed on graph {sha(b'B')}, x is now {sha(b'A')}", printed)
        self.assertEqual((self.translated[-1], self.summary()["systems"]["x"]["meta"]["sha256"]), (("x", "A"), sha(b"A")))
        self.assertEqual([self.top1(n) for n in ("fp32", "x", "y", "z")], [[None, None]] * 4)

    def test_unreadable_teacher_forced_file_is_left_out_then_computed_again(self) -> None:
        # The summary step parsed every teacher_forced.json unguarded (fp32's also as the reference), and so did
        # compare --teacher-forced before deciding to compute one again: every run stopped at the same file.
        self.build("fp32", "A")
        self.build("x", "B")
        self.compare("fp32", "x", hf=True, teacher_forced=True)
        good = {name: (self.out / f"{name}.teacher_forced.json").read_bytes() for name in ("fp32", "x")}
        bad = {"fp32": good["fp32"][: len(good["fp32"]) // 2], "x": b"\xef\xbb\xbf" + good["x"]}  # cut short; a BOM
        for name, data in bad.items():
            (self.out / f"{name}.teacher_forced.json").write_bytes(data)
        printed = self.compare()  # the summary only
        for name, data in bad.items():
            self.assertIn(f"[{name}] {name}.teacher_forced.json {unreadable(data)}: left out (rerun compare --teacher-forced "
                          f"--onnx {name}=PATH)", printed)
        self.assertEqual((self.top1("fp32"), self.top1("x")), ([None, None], [None, None]))
        translated = list(self.translated)
        printed = self.compare("fp32", "x", teacher_forced=True)  # as advised
        for name, data in bad.items():
            self.assertIn(f"[{name}] {name}.teacher_forced.json {unreadable(data)}: computing it again", printed)
        self.assertEqual((self.translated, self.forced[-2:]), (translated, ["A", "B"]))  # teacher forcing only
        self.assertEqual(self.files("*.teacher_forced*.json"), {f"{n}.teacher_forced.json": d for n, d in good.items()})
        self.assertEqual((self.top1("fp32"), self.top1("x")), ([0.5, 0.5], [1.0, 1.0]))
        (self.out / "fp32.teacher_forced.json").write_bytes(b"\xef\xbb\xbf" + good["fp32"])
        self.compare()  # fp32's file is also the reference of mean_abs_dlogp_vs_fp32: an unreadable one is none
        self.assertEqual((self.top1("fp32"), self.top1("x")), ([None, None], [1.0, 1.0]))
        tf = self.summary()["systems"]["x"]["by_direction"]["en_to_vi"]["teacher_forced_vs_hf"]
        self.assertNotIn("mean_abs_dlogp_vs_fp32", tf)

    # --- P1: teacher forcing without HF fp32 predictions of this sample
    def test_teacher_forcing_without_hf_predictions_of_this_sample_stops_early(self) -> None:
        # compare --teacher-forced without --hf, the HF predictions being of another sample (another --per-set),
        # translated every system again and then crashed with a KeyError in teacher_forced_stats.
        self.build("x", "A")
        self.compare("x", hf=True)
        before = (list(self.translated), self.files())
        with self.assertRaises(SystemExit) as raised:
            self.compare("x", teacher_forced=True, per_set=2)
        self.assertIn("hf_fp32.predictions.jsonl holds another sample; add --hf to translate this sample (--per-set 2) "
                      "with HF fp32 first", str(raised.exception))
        self.assertEqual((self.translated, self.files()), before)  # stopped before any work, sample files included
        self.compare("x", hf=True, teacher_forced=True, per_set=2)  # as advised
        self.assertEqual((self.translated[-2:], self.forced), ([("hf_fp32", "hf"), ("x", "A")], ["A"]))
        self.assertEqual(self.top1("x"), [0.5, 0.5])

    def test_teacher_forcing_without_any_hf_predictions_stops_early(self) -> None:
        # It used to skip the teacher forcing without a word.
        self.build("x", "A")
        with self.assertRaises(SystemExit) as raised:
            self.compare("x", teacher_forced=True)
        self.assertIn("hf_fp32.predictions.jsonl does not exist; add --hf", str(raised.exception))
        self.assertEqual((self.translated, self.out.exists()), ([], False))

    # --- P2: what the saved HF fp32 predictions were computed with
    def test_hf_predictions_of_another_use_cache_or_candidate_are_translated_again(self) -> None:
        # compare --hf reused hf_fp32.predictions.jsonl whatever --hf-use-cache and --candidate said.
        self.build("x", "A")
        self.compare("x", hf=True)
        candidate = json.loads((self.out / "hf_fp32.meta.json").read_text(encoding="utf-8"))["candidate"]
        self.assertEqual((candidate["manifest_sha256"], candidate["bytes"]),
                         (t5_ref.sha256_file(self.candidate / "manifest.json"), {"model.safetensors": 9}))
        t5_ref.write_json(self.out / "x.teacher_forced.json", first_format(AGREE["A"]))
        printed = self.compare(hf=True, hf_use_cache=True)
        self.assertIn("[hf_fp32] hf_fp32.meta.json records use_cache=False, this run asks for use_cache=True: "
                      "translating again", printed)
        self.assertEqual(self.top1("x"), [0.5, 0.5])  # the same HF output_ids: x's teacher forcing still holds
        self.assertIn("[hf_fp32] reuse", self.compare(hf=True, hf_use_cache=True))
        self.write_manifest("weights 2")  # another candidate, which translates differently
        self.output_ids["hf"] = [8, 1]
        printed = self.compare(hf=True, hf_use_cache=True)
        self.assertIn("differs (manifest_sha256): translating again", printed)
        self.assertIn("[hf_fp32] x.teacher_forced.json renamed to x.teacher_forced.stale.json", printed)
        (self.candidate / "model.safetensors").write_text("weights 2 + 1", encoding="utf-8")  # swapped, manifest kept
        self.assertIn(f"--candidate {t5_ref.rel(self.candidate)} differs (bytes): translating again",
                      self.compare(hf=True, hf_use_cache=True))
        self.assertIn("[hf_fp32] reuse", self.compare(hf=True, hf_use_cache=True))
        self.assertEqual(self.translated, [("hf_fp32", "hf"), ("x", "A")] + [("hf_fp32", "hf")] * 3)

    def test_hf_meta_without_candidate_is_reused(self) -> None:
        # The committed hf_fp32.meta.json records use_cache but no candidate. Translating HF fp32 again takes ~10 min,
        # so such a meta (or none) is trusted on the candidate; use_cache is still checked, the candidate written anew.
        self.compare(hf=True)
        meta_path = self.out / "hf_fp32.meta.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        del meta["candidate"]
        t5_ref.write_json(meta_path, meta)
        self.write_manifest("weights 2")
        self.assertIn("[hf_fp32] reuse", self.compare(hf=True))
        meta_path.unlink()
        self.assertIn("[hf_fp32] reuse", self.compare(hf=True))
        t5_ref.write_json(meta_path, meta)
        self.assertEqual(self.translated, [("hf_fp32", "hf")])
        self.assertIn("use_cache=False, this run asks for use_cache=True: translating again",
                      self.compare(hf=True, hf_use_cache=True))
        self.assertEqual(json.loads(meta_path.read_text(encoding="utf-8"))["candidate"]["manifest_sha256"],
                         t5_ref.sha256_file(self.candidate / "manifest.json"))

    def test_hf_predictions_of_a_candidate_without_manifest_follow_the_file_sizes(self) -> None:
        # Without manifest.json, candidate_identity records the size of each file in the folder.
        (self.candidate / "manifest.json").unlink()
        self.compare(hf=True)
        candidate = json.loads((self.out / "hf_fp32.meta.json").read_text(encoding="utf-8"))["candidate"]
        self.assertEqual((candidate["manifest_sha256"], candidate["bytes"]), (None, {"model.safetensors": 9}))
        self.assertIn("[hf_fp32] reuse", self.compare(hf=True))
        (self.candidate / "model.safetensors").write_text("weights 10", encoding="utf-8")  # one byte more
        self.assertIn(f"hf_fp32.meta.json records candidate {t5_ref.rel(self.candidate)}, --candidate "
                      f"{t5_ref.rel(self.candidate)} differs (bytes): translating again", self.compare(hf=True))
        self.assertIn("[hf_fp32] reuse", self.compare(hf=True))
        (self.candidate / "config.json").write_text("{}", encoding="utf-8")  # one file more
        self.assertIn("differs (bytes): translating again", self.compare(hf=True))
        self.assertEqual(self.translated, [("hf_fp32", "hf")] * 3)


@unittest.skipIf(t5_ref is None, MISSING)
class WriteJsonTests(unittest.TestCase):
    def test_a_write_stopped_halfway_leaves_the_previous_file_whole(self) -> None:
        # write_json wrote in place: a run stopped while writing left a meta, summary or teacher_forced.json cut short,
        # which later runs could not read.
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "x.teacher_forced.json"
        t5_ref.write_json(path, {"rows": {"a": 1}})
        before = path.read_bytes()
        self.assertEqual(before, b'{\n  "rows": {\n    "a": 1\n  }\n}\n')  # the format as before: indent 2, LF
        with mock.patch.object(t5_ref.os, "replace", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                t5_ref.write_json(path, {"rows": {"a": 2}})
        self.assertEqual(path.read_bytes(), before)
        viet = "Vi" + chr(0x1EC7) + "t"
        t5_ref.write_json(path, {"rows": viet})
        self.assertEqual(path.read_bytes(), f'{{\n  "rows": "{viet}"\n}}\n'.encode("utf-8"))  # UTF-8, not escaped
        self.assertEqual([p.name for p in path.parent.iterdir()], [path.name])  # no <name>.running left


@unittest.skipIf(t5_ref is None, MISSING)
class BenchRamTests(unittest.TestCase):
    """bench and ram read --onnx NAME=PATH with compare's check (t5_ref.onnx_specs). Tokenizer, sessions, decoding and
    ram's child processes are stubs whose timings and memory follow the length of the graph's text."""

    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.a, self.b = self.tmp / "a.onnx", self.tmp / "b.onnx"
        self.a.write_text("A", encoding="utf-8")
        self.b.write_text("BB", encoding="utf-8")
        self.work: list[tuple[str, str]] = []  # (step, graph file) of each step that takes time
        self.enterContext(mock.patch.multiple(
            t5_ref, load_tokenizer=self.load_tokenizer, sample_rows=lambda per_set=100: sample(per_set),
            OnnxT5=self.session, greedy=self.greedy, runtime_info=lambda: {"python": "stub"}))
        self.enterContext(mock.patch("subprocess.run", self.child))

    def load_tokenizer(self, candidate=None):
        self.work.append(("tokenizer", ""))
        return lambda text: {"input_ids": [5] * len(text.split())}

    def session(self, path, threads=0):
        self.work.append(("session", Path(path).name))
        return types.SimpleNamespace(graph=Path(path).read_text(encoding="utf-8"))

    @staticmethod
    def greedy(model, src_ids, start_id=0, eos_id=1, max_new_tokens=391):
        steps = len(model.graph) + len(src_ids)
        return t5_ref.GreedyResult([1], True, False, steps, ms_encoder=1.0, ms_decoder=3.0 * len(model.graph) * steps)

    def child(self, cmd, **kwargs):
        path = Path(cmd[cmd.index("--child") + 1])
        self.work.append(("child", path.name))
        mb = 100.0 * len(path.read_text(encoding="utf-8"))
        return subprocess.CompletedProcess(cmd, 0, json.dumps({"rss_mb": mb, "private_mb": mb / 2, "peak_rss_mb": mb}) + "\n", "")

    def run_command(self, command: str, *specs: str) -> dict:
        out = self.tmp / f"{command}.json"
        args = argparse.Namespace(onnx=list(specs), out=out, candidate=self.tmp, threads=2, n=4, rounds=3, per_set=1,
                                  child=None)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(getattr(t5_ref, f"cmd_{command}")(args), 0)
        result = json.loads(out.read_text(encoding="utf-8"))
        del result["created_at_utc"]
        return result

    def test_a_name_given_twice_stops_bench_and_ram_before_any_work(self) -> None:
        # Both read --onnx with dict(spec.split("=", 1) ...): a NAME given twice kept its last PATH, so bench timed and
        # ram measured one of the graphs; a spec without "=" stopped with a ValueError, a missing file only at its turn.
        a, b, c = self.a, self.b, self.tmp / "c.onnx"
        for command in ("bench", "ram"):
            for specs, message in (([f"x={a}", f"x={b}"], f"{GIVEN_TWICE}x={a}, x={b}; each graph needs its own NAME"),
                                   ([f"x={a}", f"y={a}", f"X={b}"], f"{GIVEN_TWICE}x={a}, X={b}; each graph"),
                                   ([f"x={a}", "y"], "--onnx y: expected NAME=PATH"),
                                   ([f"x={a}", f"y:z={b}"], f"--onnx y:z={b}: NAME holds ':'"),
                                   ([f"x={a}", f"y={c}"], f"no such --onnx file: y={c}")):
                with self.subTest(command=command, specs=specs):
                    with self.assertRaises(SystemExit) as raised:
                        self.run_command(command, *specs)
                    self.assertIn(f"{command}: {message}", str(raised.exception))
                    self.assertEqual((self.work, (self.tmp / f"{command}.json").exists()), ([], False))

    def test_bench_and_ram_report_every_name(self) -> None:
        a, b = self.a, self.b
        rounds = {"A": {"ms_per_step": 3.0, "ms_per_sentence": 16.0, "ms_encoder": 1.0, "steps": 20.0},  # 4 sentences of
                  "BB": {"ms_per_step": 6.0, "ms_per_sentence": 37.0, "ms_encoder": 1.0, "steps": 24.0}}  # 4 ids each

        def timed(path: Path) -> dict:
            r = rounds[path.read_text(encoding="utf-8")]
            return {"path": t5_ref.rel(path), "bytes": path.stat().st_size, **{k: r[k] for k in list(r)[:3]}, "rounds": [r] * 3}

        bench = self.run_command("bench", f"y={b}", f"x={a}", f"hf_fp32={a}")  # hf_fp32 is only a label here
        self.assertEqual(list(bench["models"]), ["y", "x", "hf_fp32"])
        self.assertEqual(bench, {"sentences": 4, "rounds": 3, "intra_op_threads": 2,
                                 "session": "ORT_ENABLE_ALL, inter_op 1, allow_spinning 0 (as the app)",
                                 "runtime": {"python": "stub"}, "models": {"y": timed(b), "x": timed(a), "hf_fp32": timed(a)}})
        sessions = [graph for step, graph in self.work if step == "session"]  # the order rotates each round
        self.assertEqual(sessions, ["b.onnx", "a.onnx", "a.onnx"] + ["a.onnx", "a.onnx", "b.onnx"] + ["a.onnx", "b.onnx", "a.onnx"])
        ram = self.run_command("ram", f"y={b}", f"x={a}")
        self.assertEqual(list(ram["models"]), ["y", "x"])
        self.assertEqual(ram, {"method": t5_ref.cmd_ram.__doc__.split("\n")[0] + " ...", "sentence": t5_ref.RAM_SENTENCE,
                               "intra_op_threads": 2, "runtime": {"python": "stub"}, "models": {
                                   "y": {"path": t5_ref.rel(b), "bytes": 2, "rss_mb": 200.0, "private_mb": 100.0, "peak_rss_mb": 200.0},
                                   "x": {"path": t5_ref.rel(a), "bytes": 1, "rss_mb": 100.0, "private_mb": 50.0, "peak_rss_mb": 100.0}}})
        self.assertEqual([w for w in self.work if w[0] == "child"], [("child", "b.onnx"), ("child", "a.onnx")])


@unittest.skipIf(t5_ref is None, MISSING)
class TeacherForcedIdentityTests(unittest.TestCase):
    def test_each_recorded_identity_is_checked(self) -> None:
        mismatch = t5_ref.teacher_forced_mismatch
        old = first_format(1)
        new = {"model_sha256": "g", "hf_predictions_sha256": "h", "keys_sha256": t5_ref.keys_sha256(KEYS), **old}
        self.assertIsNone(mismatch(old, KEYS, "g", "h"))  # first format: only its rows can be checked
        self.assertIsNone(mismatch(new, KEYS, "g", "h"))
        self.assertEqual(mismatch(new, KEYS, "g2", "h"), "was computed on graph g, the predictions on g2")
        self.assertIn("other HF fp32 predictions", mismatch(new, KEYS, "g", "h2"))
        self.assertIn("other HF fp32 predictions", mismatch(new, KEYS, "g", None))  # no HF predictions any more
        self.assertEqual(mismatch(new | {"keys_sha256": "k"}, KEYS, "g", "h"), "covers another sample")
        self.assertEqual(mismatch(old, KEYS[1:], "g", "h"), "covers another sample")


@unittest.skipIf(t5_ref is None, MISSING)
class MergedSourcesTests(unittest.TestCase):
    """summarize's check of eval shards (merged_sources) on prediction files with their metas."""

    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def shard(self, name: str, keys: list[str], **meta) -> Path:
        path = self.tmp / f"{name}.predictions.jsonl"
        t5_ref.write_jsonl(path, [{"key": k} for k in keys])
        t5_ref.write_json(self.tmp / f"{name}.predictions.meta.json", {
            "kind": "onnx", "sha256": "g", "input": "in.jsonl", "input_sha256": "i", "direction": "en_to_vi",
            "rows": len(keys), **meta})
        return path

    def merge(self, *paths: Path):
        return t5_ref.merged_sources(list(paths), [t5_ref.read_jsonl(p) for p in paths])

    def test_shards_run_with_different_limits_are_refused(self) -> None:
        # Shard 0/2 of --limit 4 and shard 1/2 of the whole file (or of --limit 6) passed the 0..n-1 check; the summary
        # recorded the last limit it saw.
        for limit in (None, 6):
            with self.subTest(limit=limit):
                a = self.shard("a.s0of2", ["en_to_vi/0", "en_to_vi/2"], shard="0/2", limit=4)
                b = self.shard("a.s1of2", ["en_to_vi/1", "en_to_vi/3", "en_to_vi/5"], shard="1/2",
                               **({"limit": limit} if limit else {}))
                with self.assertRaises(SystemExit) as raised:
                    self.merge(a, b)
                self.assertIn("in.jsonl: files run with different --direction / --limit", str(raised.exception))
                self.assertIn("a.s0of2.predictions.jsonl (direction en_to_vi, limit 4)", str(raised.exception))
                self.assertIn(f"a.s1of2.predictions.jsonl (direction en_to_vi, limit {limit})", str(raised.exception))

    def test_shards_run_with_different_directions_are_refused(self) -> None:
        a = self.shard("a.s0of2", ["en_to_vi/0", "en_to_vi/2"], shard="0/2")
        b = self.shard("a.s1of2", ["vi_to_en/1", "vi_to_en/3"], shard="1/2", direction="vi_to_en")
        with self.assertRaises(SystemExit) as raised:
            self.merge(a, b)
        self.assertIn("a.s1of2.predictions.jsonl (direction vi_to_en, limit None)", str(raised.exception))

    def test_shards_of_one_run_merge(self) -> None:
        a = self.shard("a.s0of2", ["en_to_vi/0", "en_to_vi/2"], shard="0/2", limit=4)
        b = self.shard("a.s1of2", ["en_to_vi/1", "en_to_vi/3"], shard="1/2", limit=4)
        other = self.shard("b", ["vi_to_en/0"], input="other.jsonl", input_sha256="j", direction="vi_to_en")
        self.assertEqual(self.merge(a, other, b), ("g", [
            {"input": "in.jsonl", "input_sha256": "i", "direction": "en_to_vi", "rows": 4, "shards": 2, "limit": 4},
            {"input": "other.jsonl", "input_sha256": "j", "direction": "vi_to_en", "rows": 1, "shards": 1}]))


# Committed run files and the --summary files they were recorded from (evidence/phase04/mt_core9_variants/README.md,
# after the full evaluation in evidence/phase04/mt_core9_q44_b16c); not in git everywhere yet.
COMMITTED_RUNS = ("evidence/phase04/mt_core9_variants/run_q44_b16c.json", "evidence/phase04/mt_core9_q44_b16c/run.json")
# Shapes of the JSON files of verify, bench, ram and sensitivity: no predictions summarized.
OTHER_JSON = {
    "verify_fp32.json": {"onnx": {"path": "fp32.onnx", "sha256": "0" * 64}, "hf": {"dtype": "float32"},
                         "directions": {"en_to_vi": {"n": 40, "greedy_ids_equal_hf": 40}},
                         "teacher_forced_max_logprob_diff": 1e-6},
    "bench_a4.json": {"sentences": 40, "rounds": 3, "models": {"q44_b16c": {"path": "q44_b16c.onnx", "ms_per_step": 20.0}}},
    "ram.json": {"method": "Memory of one ONNX Runtime session ...", "models": {"q44_b16c": {"rss_mb": 500.0}}},
    "sensitivity.json": {"block": 16, "clip": True, "configs": {"q4r_weights": {"en_to_vi": {"top1_agree": 0.9}}}},
}


@unittest.skipIf(t5_ref is None, MISSING)
class RecordTests(unittest.TestCase):
    MODEL = "f" * 64

    def setUp(self) -> None:
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def write(self, name: str, data) -> Path:
        t5_ref.write_json(self.tmp / name, data)
        return self.tmp / name

    def prediction_file(self, name: str, graph: str | None) -> dict:
        """An eval prediction file with its <name>.predictions.meta.json (graph None: no meta), as a summary lists it."""
        path = self.tmp / f"{name}.predictions.jsonl"
        t5_ref.write_jsonl(path, [{"key": name}])
        if graph is not None:
            self.write(f"{name}.predictions.meta.json", {"kind": "onnx", "sha256": graph})
        return {"path": t5_ref.rel(path), "sha256": t5_ref.sha256_file(path)}

    def test_eval_summary_of_another_graph_is_refused(self) -> None:
        # record embedded it as is (package_mt.py --quality refuses it).
        for graph in ("0" * 64, None, "absent"):
            with self.subTest(graph=graph):
                data = {"rows": 2, "by_direction": {}} | ({} if graph == "absent" else {"model_sha256": graph})
                with self.assertRaises(SystemExit) as raised:
                    t5_ref.summary_entry(self.write("other.summary.json", data), self.MODEL)
                self.assertIn(f"summarizes predictions of {graph if graph == '0' * 64 else 'no recorded graph'}, "
                              f"not of the recorded model ({self.MODEL})", str(raised.exception))

    def test_eval_summary_of_the_recorded_graph_is_embedded(self) -> None:
        data = {"rows": 2, "model_sha256": self.MODEL, "inputs": [], "by_direction": {"en_to_vi": {}}}
        path = self.write("mine.summary.json", data)
        self.assertEqual(t5_ref.summary_entry(path, self.MODEL),
                         {"path": t5_ref.rel(path), "sha256": sha(path.read_bytes()), "content": data})

    def test_eval_summary_without_model_sha256_is_traced_through_its_prediction_metas(self) -> None:
        # As package_mt.py --quality: a summary written before summaries named their graph is of the model when the
        # <name>.predictions.meta.json of every prediction file it lists records the model.
        mine = [self.prediction_file("a", self.MODEL), self.prediction_file("b", self.MODEL)]
        data = {"rows": 2, "files": mine, "by_direction": {"en_to_vi": {}}}
        self.assertEqual(t5_ref.summary_entry(self.write("old.summary.json", data), self.MODEL)["content"], data)
        for name, graph, shown in (("c", "0" * 64, "0" * 64), ("d", None, "no recorded graph")):
            with self.subTest(file=name):
                path = self.write("old.summary.json", data | {"files": mine + [self.prediction_file(name, graph)]})
                with self.assertRaises(SystemExit) as raised:
                    t5_ref.summary_entry(path, self.MODEL)
                self.assertIn(f"summarizes predictions of {', '.join(sorted([self.MODEL, shown]))}, not of the recorded "
                              f"model ({self.MODEL})", str(raised.exception))

    def test_verify_bench_ram_json_is_embedded_unchanged(self) -> None:
        # Round 1 refused every --summary without "systems" whose model_sha256 was not the recorded model, so record
        # stopped at verify_fp32.json with the inputs of evidence/phase04/mt_core9_variants/run_q44_b16c.json.
        for name, data in (OTHER_JSON | {"list.json": [1, 2]}).items():
            with self.subTest(name=name):
                path = self.write(name, data)
                self.assertEqual(t5_ref.summary_entry(path, self.MODEL),
                                 {"path": t5_ref.rel(path), "sha256": sha(path.read_bytes()), "content": data})

    def test_committed_run_files_are_reproduced(self) -> None:
        # record with the inputs of each committed run file gives its summaries block again (the rest of run.json is the
        # model, the candidate and the runtime); round 1 stopped at verify_fp32.json.
        for run_rel in COMMITTED_RUNS:
            with self.subTest(run=run_rel):
                run_path = t5_ref.APP / run_rel
                run = json.loads(run_path.read_text(encoding="utf-8")) if run_path.is_file() else None
                inputs = [t5_ref.REPO / s["path"] for s in run["summaries"]] if run else []
                if not run or not all(p.is_file() for p in inputs):
                    self.skipTest(f"{run_rel} or its --summary files are not on this machine")
                self.assertEqual([t5_ref.summary_entry(p, run["model_sha256"]) for p in inputs], run["summaries"])

    def test_compare_summary_keeps_hf_and_the_recorded_system(self) -> None:
        path = self.write("summary.json", {"systems": {"hf_fp32": {"meta": {"kind": "hf"}}, "a": {"meta": {"sha256": self.MODEL}},
                                                       "b": {"meta": {"sha256": "0" * 64}}},
                                           "student_v1": {}, "metric_config": {}})
        content = t5_ref.summary_entry(path, self.MODEL)["content"]
        self.assertEqual((list(content["systems"]), content["recorded_model_in_summary"]), (["hf_fp32", "a"], True))

    def test_record_stops_before_writing_run_json(self) -> None:
        candidate = self.tmp / "candidate"
        candidate.mkdir()
        (candidate / "manifest.json").write_text('{"files": {}}\n', encoding="utf-8")
        mine = self.write("mine.summary.json", {"model_sha256": self.MODEL, "by_direction": {}})
        other = self.write("other.summary.json", {"model_sha256": "0" * 64, "by_direction": {}})
        verify = self.write("verify_fp32.json", OTHER_JSON["verify_fp32.json"])
        out = self.tmp / "run.json"
        args = argparse.Namespace(onnx=self.tmp / "model.onnx", variant="q44", summary=[mine, verify, other], out=out,
                                  candidate=candidate)
        info = {"path": "model.onnx", "bytes": 1, "sha256": self.MODEL, "build": None}
        with mock.patch.multiple(t5_ref, onnx_info=lambda path: info, HANDOFF=self.write("handoff.json", {})):
            with self.assertRaises(SystemExit):
                t5_ref.cmd_record(args)
            self.assertFalse(out.exists())
            args.summary = [mine, verify]
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(t5_ref.cmd_record(args), 0)
        run = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual((run["model_sha256"], [s["content"] for s in run["summaries"]]),
                         (self.MODEL, [{"model_sha256": self.MODEL, "by_direction": {}}, OTHER_JSON["verify_fp32.json"]]))


@unittest.skipIf(t5_ref is None or package_mt is None, MISSING or MISSING_PACKAGE_MT)
class SharedSummaryRulesTests(unittest.TestCase):
    """record (t5_ref.summary_entry) and package_mt.py --quality (core9_exported) tell summaries apart and trace them
    to their graph with the same helpers (t5_ref.summary_kind, t5_ref.summary_graphs)."""

    MODEL = "f" * 64

    def test_record_and_package_mt_take_the_same_summaries(self) -> None:
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        pred = folder / "old.predictions.jsonl"
        t5_ref.write_jsonl(pred, [{"key": "en_to_vi/0"}])
        t5_ref.write_json(folder / "old.predictions.meta.json", {"sha256": self.MODEL})
        summaries = {
            "new.summary.json": {"model_sha256": self.MODEL, "files": [], "by_direction": {"en_to_vi": {}}},
            "old.summary.json": {"files": [{"path": t5_ref.rel(pred)}], "by_direction": {"en_to_vi": {}}},
            "summary.json": {"systems": {"hf_fp32": {"meta": {"kind": "hf"}, "by_direction": {}},
                                         "q": {"meta": {"sha256": self.MODEL}, "by_direction": {}}}}}
        for name, data in summaries.items():
            t5_ref.write_json(folder / name, data)
        exported = package_mt.core9_exported(folder, self.MODEL)
        self.assertEqual([e["file"].rsplit("/", 1)[-1] for e in exported["summaries"]], sorted(summaries))
        for name in summaries:
            t5_ref.summary_entry(folder / name, self.MODEL)  # accepted too
        for name, data, refused in (
                ("other.summary.json", {"model_sha256": "0" * 64, "by_direction": {}}, "predictions come from"),
                ("bench.summary.json", OTHER_JSON["bench_a4.json"], "is not a t5_ref.py summary")):
            with self.subTest(name=name):
                t5_ref.write_json(folder / name, data)
                with self.assertRaises(SystemExit) as raised:
                    package_mt.core9_exported(folder, self.MODEL)
                self.assertIn(refused, str(raised.exception))
                if t5_ref.summary_kind(data) == "eval":
                    with self.assertRaises(SystemExit):
                        t5_ref.summary_entry(folder / name, self.MODEL)
                else:  # not a summary of predictions: package_mt takes none, record keeps it as it is
                    self.assertEqual(t5_ref.summary_entry(folder / name, self.MODEL)["content"], data)
                (folder / name).unlink()


if __name__ == "__main__":
    unittest.main()
