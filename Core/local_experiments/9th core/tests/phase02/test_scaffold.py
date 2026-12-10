"""Phase2 contracts on synthetic metadata only; no model or official dataset access."""

from copy import deepcopy
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from core9.phase01.storage import PipelineError
from core9.phase02.cli import main
from core9.phase02.configuration import build_plan, load_config
from core9.phase02.contracts import RESUME_FILE_ROLES, validate_resume_manifest, validate_test_gate
from core9.phase02.data import directed_examples


class Phase02ScaffoldTests(unittest.TestCase):
    def setUp(self):
        # Reading the new config is allowed; all file mutations stay in a temporary project.
        self.config = json.loads((ROOT / "configs/phase02/teacher.json").read_text(encoding="utf-8"))
        base = ROOT / "tests/.synthetic_runs"
        base.mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix="phase02-", dir=base)
        self.addCleanup(self.temp.cleanup)
        self.project = Path(self.temp.name)

    def config_path(self, value=None, raw=None):
        path = self.project / "config.json"
        path.write_text(raw if raw is not None else json.dumps(value or self.config), encoding="utf-8")
        return path

    def cli(self, args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = main(args)
        return code, json.loads(output.getvalue())

    def resume(self):
        binding = {"run_id": "synthetic-run", "base_revision": "1" * 40,
                   "tokenizer_revision": "2" * 40, "run_config_sha256": "3" * 64,
                   "dataset_manifest_sha256": "4" * 64}
        manifest = {"schema_version": 1, "kind": "training_resume", "completed": True,
                    "binding": deepcopy(binding), "cursor": {"epoch_index": 0, "optimizer_step": 10,
                    "next_sample_index": 80, "accumulation_step": 0},
                    "files": {role: {"ref": role + ".fixture", "sha256": "5" * 64}
                              for role in RESUME_FILE_ROLES}}
        return manifest, binding

    def freeze(self):
        identities = {"selected_adapter_sha256": "1" * 64, "merged_artifact_sha256": "2" * 64,
                      "tokenizer_artifact_sha256": "3" * 64, "inference_config_sha256": "4" * 64,
                      "metric_config_sha256": "5" * 64}
        return {"schema_version": 1, "kind": "teacher_merged_freeze", "run_id": "synthetic-run",
                "base_revision": "6" * 40, "directions": ["en_to_vi", "vi_to_en"], **identities,
                "validation_verification": {"split": "validation", "status": "accepted",
                                            "run_id": "synthetic-run", "base_revision": "6" * 40,
                                            "report_sha256": "7" * 64, **identities}}

    def test_plan_counts_pending_and_merge_order_without_data_io(self):
        with patch.object(Path, "open", side_effect=AssertionError("No data I/O")):
            plan = build_plan(self.config)
        self.assertEqual(plan["planned"], {"train_pairs": None, "directed_examples_per_epoch": None,
                         "effective_batch": 8, "optimizer_updates_per_epoch": None,
                         "max_optimizer_updates": None})
        self.assertFalse(plan["ready_for_training"])
        self.assertFalse(plan["dataset_validated"])
        self.assertIn("model.revision", plan["pending_bindings"])
        ordered = [plan["stages"].index(s) for s in
                   ("select", "merge", "verify-merged-validation", "freeze", "test", "handoff")]
        self.assertEqual(ordered, sorted(ordered))

    def test_config_load_cli_plan_writes_no_artifacts(self):
        path = self.config_path()
        before = list(self.project.iterdir())
        code, output = self.cli(["plan", "--config", str(path)])
        self.assertEqual(code, 0)
        self.assertEqual(output["kind"], "phase02_plan")
        self.assertFalse(output["execution_enabled"])
        self.assertEqual(before, list(self.project.iterdir()))

    def test_capabilities_no_io(self):
        with patch.object(Path, "open", side_effect=AssertionError("No I/O")):
            code, output = self.cli(["capabilities"])
        self.assertEqual(code, 0)
        self.assertFalse(output["runtime_available"])
        self.assertEqual(output["implemented_commands"], ["capabilities", "plan", "dataset-check"])

    def test_config_cannot_enable_runtime(self):
        self.config["execution_enabled"] = True
        with self.assertRaises(PipelineError):
            build_plan(self.config)

    def test_config_rejects_duplicate_and_nonfinite_json(self):
        for raw in ('{"schema_version":1,"schema_version":1}', '{"x":NaN}', '{"x":Infinity}'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                load_config(self.config_path(raw=raw))

    def test_config_rejects_unknown_fields_and_policy_drift(self):
        for section, key, value in (("lora", "unknown", 1), ("model", "adapter_count", 2),
                                    ("training", "truncation", True), ("training", "micro_batch_size", True),
                                    ("evaluation", "glossary_in_generation", True)):
            config = deepcopy(self.config)
            config[section][key] = value
            with self.subTest(section=section, key=key), self.assertRaises(PipelineError):
                build_plan(config)

    def test_r4_recipe_preserves_gates_and_rejects_unselected_rank_alpha(self):
        self.config['lora'].update(r=4, alpha=8)
        self.config['runtime']['gradient_checkpointing'] = True
        plan = build_plan(self.config)
        self.assertFalse(plan['ready_for_training'])
        self.assertFalse(plan['execution_enabled'])
        self.assertFalse(plan['model_loaded'])
        self.assertEqual(plan['planned']['effective_batch'], 8)
        for rank, alpha in ((4, 16), (8, 8), (16, 32), (True, 8), (4, 8.0)):
            config = deepcopy(self.config)
            config['lora'].update(r=rank, alpha=alpha)
            with self.subTest(rank=rank, alpha=alpha), self.assertRaises(PipelineError):
                build_plan(config)

    def test_cap_policy_is_explicit_and_legacy_config_retains_stop(self):
        self.assertEqual(self.config['evaluation']['cap_hit_policy'],'record_and_score')
        legacy=deepcopy(self.config);legacy['evaluation'].pop('cap_hit_policy')
        self.assertFalse(build_plan(legacy)['ready_for_training'])
        for value in ('skip',True,None):
            config=deepcopy(self.config);config['evaluation']['cap_hit_policy']=value
            with self.subTest(value=value), self.assertRaises(PipelineError):
                build_plan(config)

    def test_config_rejects_bad_dataset_pin_or_ref(self):
        for ref, pin in (("data/export.json", None), ("../escape", "0" * 64),
                         ("C:/outside.json", "0" * 64), ("data/export.json", "bad")):
            config = deepcopy(self.config)
            config["dataset"].update(manifest_ref=ref, manifest_sha256=pin)
            with self.subTest(ref=ref, pin=pin), self.assertRaises(PipelineError):
                build_plan(config)

    def test_pinning_metadata_does_not_claim_dataset_validated(self):
        self.config["model"].update(revision="1" * 40, tokenizer_revision="2" * 40)
        self.config["dataset"].update(manifest_ref="exports/phase01/fixture/manifest.json", manifest_sha256="3" * 64,
                                     manifest_file_sha256="4" * 64)
        plan = build_plan(self.config)
        self.assertFalse(plan["dataset_validated"])
        self.assertFalse(plan["ready_for_training"])

    def test_pairs_two_directions_keep_text_group_and_no_mutation(self):
        pairs = [{"pair_id": "synthetic-1", "group": "it_technical",
                  "en": 'SYNTHETIC C++  "x"\nline', "vi": "GIẢ LẬP  C++ e\u0301"}]
        before = deepcopy(pairs)
        result = list(directed_examples(pairs))
        self.assertEqual([(x.direction, x.source, x.target) for x in result], [
            ("en_to_vi", "en: " + pairs[0]["en"], "vi: " + pairs[0]["vi"]),
            ("vi_to_en", "vi: " + pairs[0]["vi"], "en: " + pairs[0]["en"])])
        self.assertEqual(pairs, before)
        self.assertEqual([x.group for x in result], ["it_technical"] * 2)
        self.assertEqual([x.pair_id for x in result], ["synthetic-1"] * 2)

    def test_pair_contract_validates_entire_input_before_first_yield(self):
        valid = {"pair_id": "synthetic-1", "group": "general", "en": "SYNTHETIC", "vi": "GIẢ LẬP"}
        for tail in ({**valid, "group": "other"}, {**valid, "vi": ""}, deepcopy(valid)):
            with self.subTest(tail=tail), self.assertRaises(PipelineError):
                next(directed_examples([valid, tail]))

    def test_resume_metadata_valid_at_boundary_without_io(self):
        manifest, binding = self.resume()
        before = deepcopy(manifest)
        with patch.object(Path, "open", side_effect=AssertionError("Metadata only")):
            validate_resume_manifest(manifest, binding)
        self.assertEqual(manifest, before)

    def test_resume_rejects_model_only_or_missing_state(self):
        for role in RESUME_FILE_ROLES:
            manifest, binding = self.resume()
            del manifest["files"][role]
            with self.subTest(role=role), self.assertRaises(PipelineError):
                validate_resume_manifest(manifest, binding)

    def test_resume_rejects_changed_binding(self):
        for key in ("run_id", "base_revision", "tokenizer_revision", "run_config_sha256", "dataset_manifest_sha256"):
            manifest, binding = self.resume()
            manifest["binding"][key] = "changed"
            with self.subTest(key=key), self.assertRaises(PipelineError):
                validate_resume_manifest(manifest, binding)

    def test_resume_rejects_partial_save_merged_kind_or_mid_accumulation(self):
        for key, value in (("completed", False), ("kind", "merged_teacher"), ("schema_version", True)):
            manifest, binding = self.resume()
            manifest[key] = value
            with self.subTest(key=key), self.assertRaises(PipelineError):
                validate_resume_manifest(manifest, binding)
        manifest, binding = self.resume()
        manifest["cursor"]["accumulation_step"] = 1
        with self.assertRaises(PipelineError):
            validate_resume_manifest(manifest, binding)

    def test_resume_rejects_bad_cursor_hash_and_path(self):
        manifest, binding = self.resume()
        for cursor in (-1, True):
            manifest["cursor"]["optimizer_step"] = cursor
            with self.assertRaises(PipelineError):
                validate_resume_manifest(manifest, binding)
        for path in ("../escape", "/absolute", "C:/absolute", "x\\y"):
            manifest, binding = self.resume()
            manifest["files"]["optimizer"]["ref"] = path
            with self.subTest(path=path), self.assertRaises(PipelineError):
                validate_resume_manifest(manifest, binding)
        manifest, binding = self.resume()
        manifest["files"]["optimizer"]["sha256"] = "bad"
        with self.assertRaises(PipelineError):
            validate_resume_manifest(manifest, binding)

    def test_test_gate_accepts_consistent_metadata_only(self):
        record = self.freeze()
        before = deepcopy(record)
        with patch.object(Path, "open", side_effect=AssertionError("No actual test I/O")):
            validate_test_gate(record)
        self.assertEqual(record, before)

    def test_test_gate_rejects_using_test_as_merge_verification(self):
        record = self.freeze()
        record["validation_verification"]["split"] = "test"
        with self.assertRaises(PipelineError):
            validate_test_gate(record)

    def test_test_gate_rejects_any_artifact_or_config_changed_after_verification(self):
        for key in ("selected_adapter_sha256", "merged_artifact_sha256", "tokenizer_artifact_sha256",
                    "inference_config_sha256", "metric_config_sha256", "run_id", "base_revision"):
            record = self.freeze()
            record[key] = "f" * 64
            with self.subTest(key=key), self.assertRaises(PipelineError):
                validate_test_gate(record)

    def test_test_gate_rejects_unverified_or_single_direction_teacher(self):
        for field, value in (("kind", "adapter_checkpoint"), ("directions", ["en_to_vi"])):
            record = self.freeze()
            record[field] = value
            with self.subTest(field=field), self.assertRaises(PipelineError):
                validate_test_gate(record)
        record = self.freeze()
        record["validation_verification"]["status"] = "pending"
        with self.assertRaises(PipelineError):
            validate_test_gate(record)


if __name__ == "__main__":
    unittest.main()
