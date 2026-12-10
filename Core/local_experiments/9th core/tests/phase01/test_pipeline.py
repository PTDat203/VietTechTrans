"""Handwritten synthetic fixtures only; stdlib unittest, no model/source access."""

from copy import deepcopy
from dataclasses import asdict, replace
import hashlib
import io
import contextlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import unicodedata

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from core9.phase01.cli import main
from core9.phase01.audit import audit_before
from core9.phase01.configuration import load_scaffold
from core9.phase01.contracts import GROUPS, GenerationRequest
from core9.phase01.generation import (RUBRIC, create_run, load_run, plan_supplement,
                                      prepare_batch, progress, request_payload)
from core9.phase01.glossary import collect_candidates, export_glossary
from core9.phase01.holdout import lock_holdout, read_holdout, select_holdout
from core9.phase01.processing import (AIContractError, batch_report, cleanup_response, discard_failed_batch,
                                      export_dataset, finalize_train, parse_response, process_batch)
from core9.phase01.storage import PipelineError, SyntheticWorkspace, canonical, digest
from core9.phase01.text_checks import is_bare_url_or_email_pair, normalize_text, pair_key


def groups(general=0, it_communication=0, it_technical=0):
    return dict(general=general, it_communication=it_communication, it_technical=it_technical)


def source_pair(name, *, group="general", uses=("research", "validation", "test"),
                development=False, data_type="real", status="accepted"):
    return {"status": status, "pair": {
        "pair_id": name, "en": f"SYNTHETIC EN {name}", "vi": f"SYNTHETIC VI {name}",
        "group": group, "data_type": data_type, "development_use": development,
        "permitted_uses": list(uses), "source": {"project_ref": "synthetic-source",
        "source_ref": "fixture-source", "ordinal": 0, "rights_evidence_ref": "rights",
        "attribution_ref": "credit"}}}


def ai_pair(en="SYNTHETIC train EN", vi="SYNTHETIC train VI", group="general"):
    return dict(en=en, vi=vi, group=group)


class FixtureCase(unittest.TestCase):
    def setUp(self):
        base = ROOT / "tests" / ".synthetic_runs"
        base.mkdir(exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(prefix="fixture-", dir=base)
        self.ws = SyntheticWorkspace(Path(self.temporary.name))
        self.source = self.ws.root / "source.json"
        self.rows = [source_pair("holdout-v", uses=("research", "validation"), development=True),
                     source_pair("holdout-t", uses=("research", "test"))]
        self.quotas = {"validation": groups(1), "test": groups(1)}

    def tearDown(self):
        self.assertTrue(self.ws.root.resolve().is_relative_to(ROOT / "tests" / ".synthetic_runs"))
        self.temporary.cleanup()

    def write(self, relative, value):
        path = self.ws.path(relative)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(canonical(value))
        return path

    def snapshot(self, rows=None, evidence=None):
        return self.write("source.json", {"schema_version": 1, "source_project": "synthetic-source",
            "records": self.rows if rows is None else rows,
            "evidence": {"rights": "SYNTHETIC research/validation/test permission",
                         "credit": "SYNTHETIC attribution", "unselected": "not copied"}
                         if evidence is None else evidence})

    def select(self, rows=None, quotas=None, seed=17):
        self.snapshot(rows)
        return select_holdout(self.source, self.quotas if quotas is None else quotas,
                              seed=seed, purpose="research", workspace=self.ws)

    def boot(self, targets=None, *, max_batches=10, batch_pair_limit=20, request_byte_limit=10000):
        candidate = self.select()
        self.holdout = lock_holdout(candidate, self.ws.root / "holdout.json", workspace=self.ws)
        self.targets = groups(1) if targets is None else targets
        self.ref = create_run(self.holdout, self.targets, max_batches=max_batches,
                              batch_pair_limit=batch_pair_limit, request_byte_limit=request_byte_limit,
                              workspace=self.ws)

    def request(self, name="batch1", count=1, group="general", runtime_ready=True):
        return prepare_batch(name, group, count, holdout=self.holdout,
                              runtime_ready=runtime_ready, workspace=self.ws)

    def response(self, request, pairs, **extra):
        return self.write(f"responses/{request.batch_id}.json",
                          dict(batch_id=request.batch_id, pairs=pairs, **extra))

    def process(self, request, pairs):
        path = self.response(request, pairs)
        return process_batch(request, path, holdout=self.holdout,
                              accepted_train_ref=self.ref, workspace=self.ws)

    def finalized(self, pairs=None):
        self.boot()
        request = self.request()
        self.process(request, [ai_pair("SYNTHETIC cache term", "SYNTHETIC bộ nhớ đệm")] if pairs is None else pairs)
        finalize_train(self.ref, self.targets, workspace=self.ws)
        return request



class DesignTests(FixtureCase):
    def test_project_guards_and_cli_are_read_only(self):
        paths = list((ROOT / "configs" / "phase01").iterdir())
        # Chỉ metadata; suite synthetic không đọc các cặp thật đã nhập riêng.
        paths += [ROOT / area / "README.md" for area in ("data", "jobs/phase01", "artifacts/phase01", "exports/phase01")
                  if (ROOT / area / "README.md").is_file()]
        before = {p: p.read_bytes() for p in paths}
        config = load_scaffold(ROOT)
        self.assertEqual(len(config.project["actions"]), 5)
        self.assertTrue(all(v is False for v in config.project["actions"].values()))
        self.assertIs(config.generation["dispatch_enabled"], False)
        self.assertEqual(config.project["models"]["project"], {"model": "gpt-6.1-sol", "effort": "high"})
        self.assertEqual(config.project["models"]["generation"]["model"], "gpt-6-luna")
        self.assertEqual(config.policy["targets"]["train"], groups(24000, 24000, 24000))
        self.assertEqual(config.policy["targets"]["validation"], groups(1334, 1333, 1333))
        self.assertEqual(config.policy["targets"]["test"], groups(1333, 1334, 1333))
        self.assertRegex(config.holdout["checkpoint_sha256"], r"^[0-9a-f]{64}$")
        for command in ("check-config", "status"):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(main([command]), 0)
            result = json.loads(output.getvalue())
            self.assertIs(result["ready_for_data"], False)
            self.assertIs(result["pipeline_implemented"], True)
            self.assertEqual(result["implementation_validation"], "synthetic_only")
            self.assertEqual(result["data_commands"], [])
            if command == "status":
                self.assertEqual(result["active_holdout"], config.active_holdout)
                self.assertEqual(result["holdout_membership_ref"], config.active_holdout["membership_ref"])
                self.assertIs(result["holdout_preparation"]["active_lock_verified"], False)
                self.assertIn("historical_expansion", result["holdout_preparation"])
                self.assertNotIn("expansion", result["holdout_preparation"])
                self.assertEqual(result["historical_holdout_ref"], "data/holdout/lock.json")
        self.assertEqual(before, {p: p.read_bytes() for p in paths})
        self.assertFalse(any(n == "core8" or n.startswith("core8.") for n in sys.modules))

    def test_real_entry_points_stop_before_io(self):
        calls = [lambda: select_holdout(Path("does-not-exist"), {}, seed=0, purpose="research"),
                 lambda: lock_holdout(None, Path("does-not-exist")),
                 lambda: prepare_batch("x", "general", 1, holdout=None),
                 lambda: process_batch(None, Path("does-not-exist"), holdout=None, accepted_train_ref=Path("x")),
                 lambda: finalize_train(Path("x"), {}), lambda: export_dataset(Path("x"), Path("y")),
                 lambda: batch_report(None),
                 lambda: collect_candidates(Path("x"), destination=Path("y"), settings={}),
                 lambda: export_glossary(Path("x"), destination=Path("a"))]
        with patch.object(Path, "read_bytes", side_effect=AssertionError("I/O before guard")):
            for call in calls:
                with self.assertRaises(NotImplementedError):
                    call()

    def test_workspace_cannot_escape_or_use_real_data_path(self):
        with self.assertRaises(PipelineError):
            SyntheticWorkspace(ROOT / "data")
        with self.assertRaises(PipelineError):
            self.ws.path("../../outside")


class HoldoutTests(FixtureCase):
    def test_eligibility_and_metadata_preserved(self):
        rows = self.rows + [source_pair("pending", status="pending"), source_pair("ai", data_type="ai"),
                            source_pair("unpermitted", uses=("validation", "test")),
                            source_pair("development-test-only", development=True, uses=("research", "test"))]
        candidate = self.select(rows)
        self.assertEqual([p.pair_id for p in candidate.validation], ["holdout-v"])
        self.assertEqual([p.pair_id for p in candidate.test], ["holdout-t"])
        self.assertEqual(candidate.evidence, {"rights": "SYNTHETIC research/validation/test permission", "credit": "SYNTHETIC attribution"})
        binding = lock_holdout(candidate, self.ws.root / "holdout.json", workspace=self.ws)
        locked = read_holdout(binding, workspace=self.ws)
        self.assertEqual(locked["validation"][0]["source"], asdict(candidate.validation[0].source))
        self.assertTrue(locked["validation"][0]["development_use"])
        self.assertFalse(locked["test"][0]["development_use"])

    def test_feasible_overlap_does_not_starve_test(self):
        rows = [source_pair("shared"), source_pair("validation-only", uses=("research", "validation"))]
        for seed in range(8):
            candidate = self.select(rows, seed=seed)
            self.assertEqual([p.pair_id for p in candidate.validation], ["validation-only"])
            self.assertEqual([p.pair_id for p in candidate.test], ["shared"])

    def test_seed_and_three_group_membership(self):
        rows = [source_pair(f"{g}-{i}", group=g) for g in GROUPS for i in range(6)]
        quotas = {"validation": groups(2, 2, 2), "test": groups(2, 2, 2)}
        a = self.select(rows, quotas, 51)
        b = self.select(list(reversed(rows)), quotas, 51)
        self.assertEqual(a.validation, b.validation)
        self.assertEqual(a.test, b.test)
        self.assertFalse({pair_key(asdict(p)) for p in a.validation} & {pair_key(asdict(p)) for p in a.test})
        self.assertEqual(len(a.validation), 6)
        self.assertEqual(len(a.test), 6)

    def test_insufficient_quota_and_unknown_quota_stop(self):
        for quotas in ({"validation": groups(2), "test": groups(1)},
                       {"validation": groups(None), "test": groups(1)},
                       {"validation": groups(True), "test": groups(1)}):
            with self.assertRaises(PipelineError):
                self.select(quotas=quotas)
        self.assertFalse((self.ws.root / "holdout.json").exists())

    def test_quota_shortage_reports_split_counts_and_shared_deficit(self):
        cases = [
            (self.rows, 2, 1, 1, 1, 1, 0, 0, 1),
            (self.rows, 1, 2, 1, 1, 0, 1, 0, 1),
            ([source_pair("shared-only")], 1, 1, 1, 1, 0, 0, 1, 2),
        ]
        for rows, v, t, v_eligible, t_eligible, v_missing, t_missing, shared, needed in cases:
            with self.subTest(validation=v, test=t, shared=shared):
                with self.assertRaises(PipelineError) as error:
                    self.select(rows, {"validation": groups(v), "test": groups(t)})
                self.assertEqual(str(error.exception),
                    f"Không đủ holdout rời nhau cho group=general; "
                    f"validation(quota={v}, eligible={v_eligible}, thiếu riêng={v_missing}); "
                    f"test(quota={t}, eligible={t_eligible}, thiếu riêng={t_missing}); "
                    f"shared={shared}, cần từ shared={needed}, thiếu chung/disjoint=1 "
                    "(không gán cho một split).")
                self.assertFalse((self.ws.root / "holdout.json").exists())

    def test_duplicate_alias_cross_group_or_development_cannot_launder(self):
        for field, changed in (("pair_id", "alias"), ("group", "it_technical"), ("development_use", True)):
            rows = deepcopy(self.rows)
            duplicate = deepcopy(rows[1])
            duplicate["pair"][field] = changed
            with self.assertRaises(PipelineError):
                self.select(rows + [duplicate])

    def test_missing_credit_stops_and_candidate_cannot_be_forged(self):
        self.snapshot(evidence={"rights": "fixture permission"})
        with self.assertRaises(PipelineError):
            select_holdout(self.source, self.quotas, seed=1, purpose="research", workspace=self.ws)
        candidate = self.select()
        with self.assertRaises(PipelineError):
            lock_holdout(replace(candidate, test=candidate.validation), self.ws.root / "holdout.json", workspace=self.ws)

    def test_lock_immutable_and_source_change_is_not_train_dependency(self):
        self.boot()
        before = self.holdout.membership_ref.read_bytes()
        self.snapshot(self.rows + [source_pair("unrelated")])
        self.assertEqual(read_holdout(self.holdout, workspace=self.ws)["test"][0]["pair_id"], "holdout-t")
        self.process(self.request(), [ai_pair()])
        self.assertEqual(before, self.holdout.membership_ref.read_bytes())
        candidate = self.select(self.rows + [source_pair("unrelated")])
        with self.assertRaises(PipelineError):
            lock_holdout(candidate, self.holdout.membership_ref, workspace=self.ws)


class RequestTests(FixtureCase):
    def test_payload_whitelist_no_holdout_and_local_hash(self):
        self.boot()
        request = self.request()
        payload = request_payload(request, workspace=self.ws)
        self.assertEqual(set(payload), {"batch_id", "group", "requested_pairs", "rubric"})
        self.assertEqual(payload["rubric"], RUBRIC)
        for pair in self.rows:
            for field in ("pair_id", "en", "vi"):
                self.assertNotIn(pair["pair"][field], json.dumps(payload))
        job = load_run(self.ws)["jobs"][request.batch_id]
        self.assertEqual(job["request_sha256"], digest(payload))
        self.assertNotIn("input_sha256", payload)

    def test_contract_rejects_entire_batch_and_tracks_known_count(self):
        target = GenerationRequest("target", "general", 2)
        valid = {"batch_id": "target", "pairs": [ai_pair()]}
        invalid = [({**valid, "batch_id": "other"}, 1), ({**valid, "input_sha256": "x"}, 1),
                   ({"batch_id": "target"}, None), ({**valid, "pairs": {}}, None),
                   ({**valid, "pairs": [ai_pair(), ai_pair(group="it_technical")]}, 2),
                   ({**valid, "pairs": [ai_pair(), {**ai_pair(), "comment": "x"}]}, 2),
                   ({**valid, "pairs": [{**ai_pair(), "en": 3}]}, 1),
                   ({**valid, "pairs": [ai_pair()] * 3}, 3)]
        for value, expected in invalid:
            with self.subTest(value=value), self.assertRaises(AIContractError) as context:
                parse_response(canonical(value), target)
            self.assertEqual(context.exception.generated, expected)
        for raw in (b'{bad', b'\xff', b'{"batch_id":"target","pairs":[],"pairs":[]}', b'[' * 2000 + b']' * 2000):
            with self.assertRaises(AIContractError) as context:
                parse_response(raw, target)
            self.assertIsNone(context.exception.generated)
        self.assertEqual(len(parse_response(canonical(valid), target).pairs), 1)
        self.assertEqual(parse_response(b'{"batch_id":"target","pairs":[]}', target).pairs, ())

    def test_bad_batch_discards_whole_target_no_partial_accept(self):
        self.boot(groups(2))
        request = self.request(count=2)
        outcome = self.process(request, [ai_pair(), ai_pair(group="it_technical")])
        self.assertEqual(outcome.status, "discarded")
        self.assertEqual(outcome.counts.generated, 2)
        self.assertEqual(outcome.counts.ai_unprocessed, 2)
        self.assertEqual(load_run(self.ws)["accepted"], [])
        self.assertEqual(progress(workspace=self.ws)["stop_reason"], "ai_batch_error")

    def test_unreadable_ai_count_unknown_not_requested_quantity(self):
        self.boot(groups(7))
        request = self.request(count=7)
        path = self.response(request, [])
        path.write_bytes(b'{bad')
        result = process_batch(request, path, holdout=self.holdout, accepted_train_ref=self.ref, workspace=self.ws)
        self.assertEqual(result.status, "discarded")
        self.assertIsNone(result.counts.generated)
        self.assertIsNone(result.counts.ai_unprocessed)
        self.assertEqual(result.counts.accepted, 0)

    def test_scope_runtime_and_byte_limits_stop_before_job(self):
        self.boot(groups(2), batch_pair_limit=1, request_byte_limit=20)
        for call in (lambda: self.request(runtime_ready=False), lambda: self.request(count=2),
                     lambda: self.request(group="it_technical"), lambda: self.request()):
            before = self.ref.read_bytes()
            with self.assertRaises(PipelineError):
                call()
            self.assertEqual(before, self.ref.read_bytes())
        self.assertEqual(load_run(self.ws)["jobs"], {})

    def test_request_and_local_scope_hash_cannot_be_repinned(self):
        self.boot(groups(3))
        request = self.request()
        with self.assertRaises(PipelineError):
            request_payload(replace(request, requested_pairs=2), workspace=self.ws)
        state = load_run(self.ws)
        state["targets"]["general"] = 4
        with self.ws.writer():
            self.ws.write(self.ref, state)
        with self.assertRaises(PipelineError):
            load_run(self.ws)


class TextTests(unittest.TestCase):
    def test_nfc_prose_and_literal_bytes(self):
        nfd = unicodedata.normalize("NFD", "café")
        value = f'{nfd} `{nfd}` "{nfd}" /tmp/{nfd} key_{nfd}'
        normalized = normalize_text(value)
        self.assertTrue(normalized.startswith("café "))
        for literal in (f'`{nfd}`', f'"{nfd}"', f'/tmp/{nfd}', f'key_{nfd}'):
            self.assertIn(literal, normalized)
        self.assertEqual(normalize_text(normalized), normalized)

    def test_backtick_runs_apostrophes_and_controls(self):
        self.assertEqual(normalize_text("don't change ``x`y``"), "don't change ``x`y``")
        for value in ("`unterminated", "``x```", "\0", "x\u200b", "\ud800", "\ufffd", "  "):
            with self.subTest(value=repr(value)), self.assertRaises(PipelineError):
                normalize_text(value)
        self.assertEqual(normalize_text(" x\t\n"), " x\t\n")

    def test_bare_url_email_only_both_bare_locators_and_no_other_heuristics(self):
        self.assertTrue(is_bare_url_or_email_pair(ai_pair("https://a.example/path", "https://b.example/path")))
        self.assertTrue(is_bare_url_or_email_pair(ai_pair("a@example.test", "b@example.test")))
        for pair in (ai_pair("Visit https://a.example", "https://b.example"),
                     ai_pair('"https://a.example"', '"https://b.example"'),
                     ai_pair("`a@example.test`", "`b@example.test`"),
                     ai_pair("https://a.example/?x=1", "https://b.example/?x=1"),
                     ai_pair("OK", "OK"), ai_pair("API", "api"), ai_pair("x", "tieng viet khong dau")):
            self.assertFalse(is_bare_url_or_email_pair(pair))


class AuditTests(FixtureCase):
    def test_before_signals_and_after_counts_are_actual_and_distinct(self):
        self.boot(groups(8))
        request = self.request(count=8)
        pairs = [ai_pair("", "trống"), ai_pair("x\0", "ký tự"), ai_pair("`hở", "literal"),
                 ai_pair("https://a.example", "https://b.example"),
                 ai_pair("https://a.example", "https://b.example"),
                 ai_pair("Open https://a.example", "Mở https://b.example"),
                 ai_pair('"https://a.example"', '"https://b.example"'), ai_pair("OK", "OK")]
        self.process(request, pairs)
        report = batch_report(request, workspace=self.ws)["audit"]
        self.assertEqual(report["before"], {"status": "recorded", "received_pairs": 8,
            "groups": groups(8), "signals": {"blank_pairs": 1, "unusual_character_pairs": 1,
            "unsafe_literal_pairs": 1, "duplicate_raw_pairs": 1, "bare_url_email_pairs": 2}})
        self.assertEqual(report["after"], {"input_pairs": 8, "removed": {"mechanical": 3,
            "holdout_overlap": 0, "duplicate_train": 1, "bare_url_email": 1, "ai_unprocessed": 0},
            "kept": 3, "accounted_pairs": 8, "balance_matches": True,
            "clean_by_group": groups(3), "remaining_by_group": groups(5), "quota_met": False})
        self.assertEqual(len(load_run(self.ws)["accepted"]), 3)
        self.assertNotIn("https://a.example", json.dumps(report))
        with self.assertRaises(PipelineError):
            finalize_train(self.ref, self.targets, workspace=self.ws)

    def test_pre_audit_does_not_normalize_or_mutate_raw(self):
        request = GenerationRequest("audit-only", "general", 2)
        raw_text = unicodedata.normalize("NFD", "café")
        pairs = [ai_pair(raw_text, "GIẢ LẬP"), ai_pair(raw_text, "GIẢ LẬP")]
        batch = parse_response(canonical({"batch_id": request.batch_id, "pairs": pairs}), request)
        before = asdict(batch)
        report = audit_before(batch)
        self.assertEqual(report["signals"]["duplicate_raw_pairs"], 1)
        self.assertEqual(before, asdict(batch))
        self.assertEqual(batch.pairs[0].en, raw_text)

    def test_priority_uses_one_reason_even_when_audit_signals_overlap(self):
        self.rows[1]["pair"].update(en="https://held.example", vi="https://giu.example")
        self.boot(groups(4))
        request = self.request(count=4)
        self.process(request, [ai_pair("https://held.example", "https://giu.example")] * 2 +
                     [ai_pair("a@example.test", "b@example.test")] * 2)
        audit = batch_report(request, workspace=self.ws)["audit"]
        self.assertEqual(audit["before"]["signals"]["bare_url_email_pairs"], 4)
        self.assertEqual(audit["before"]["signals"]["duplicate_raw_pairs"], 2)
        self.assertEqual(audit["after"]["removed"], {"mechanical": 0, "holdout_overlap": 2,
                         "duplicate_train": 1, "bare_url_email": 1, "ai_unprocessed": 0})
        self.assertEqual(audit["after"]["accounted_pairs"], 4)
        self.assertEqual(audit["after"]["kept"], 0)

    def test_historical_clean_quota_and_cross_batch_duplicates(self):
        self.boot(groups(3))
        first = self.request()
        self.process(first, [ai_pair()])
        report_first = batch_report(first, workspace=self.ws)
        second = self.request("batch2", 2)
        self.process(second, [ai_pair(), ai_pair("mới EN", "mới VI")])
        self.assertEqual(batch_report(first, workspace=self.ws), report_first)
        after = batch_report(second, workspace=self.ws)["audit"]["after"]
        self.assertEqual(after["removed"]["duplicate_train"], 1)
        self.assertEqual(after["clean_by_group"], groups(2))
        self.assertEqual(after["remaining_by_group"], groups(1))
        self.assertFalse(after["quota_met"])

    def test_unknown_output_is_not_a_successful_zero_audit(self):
        self.boot(groups(7))
        request = self.request(count=7)
        path = self.response(request, [])
        path.write_bytes(b'{bad')
        process_batch(request, path, holdout=self.holdout, accepted_train_ref=self.ref, workspace=self.ws)
        report = batch_report(request, workspace=self.ws)["audit"]
        self.assertEqual(report["before"], {"status": "not_run_contract", "received_pairs": None,
                                           "groups": None, "signals": None})
        for key in ("input_pairs", "accounted_pairs", "balance_matches"):
            self.assertIsNone(report["after"][key])
        self.assertEqual(report["after"]["remaining_by_group"], groups(7))

    def test_invalid_contract_skips_pair_audit_without_saving_partial_pairs(self):
        self.boot(groups(2))
        request = self.request(count=2)
        self.process(request, [ai_pair(), ai_pair(group="it_technical")])
        report = batch_report(request, workspace=self.ws)["audit"]
        self.assertEqual(report["before"]["status"], "not_run_contract")
        self.assertEqual(report["before"]["received_pairs"], 2)
        self.assertIsNone(report["before"]["groups"])
        self.assertEqual(report["after"]["removed"]["ai_unprocessed"], 2)
        self.assertTrue(report["after"]["balance_matches"])
        self.assertEqual(report["after"]["kept"], 0)

    def test_checkpoint_error_does_not_publish_audit_before_atomic_commit(self):
        self.boot()
        request = self.request()
        path = self.response(request, [ai_pair()])
        with patch("core9.phase01.storage.os.replace", side_effect=PermissionError("fixture denial")):
            with self.assertRaises(PermissionError):
                process_batch(request, path, holdout=self.holdout, accepted_train_ref=self.ref, workspace=self.ws)
        self.assertEqual(batch_report(request, workspace=self.ws), {"batch_id": request.batch_id, "status": "pending", "audit": None})
        process_batch(request, path, holdout=self.holdout, accepted_train_ref=self.ref, workspace=self.ws)
        self.assertEqual(batch_report(request, workspace=self.ws)["audit"]["after"]["kept"], 1)

    def test_audit_survives_cleanup_replay_export_and_rejects_corruption(self):
        request = self.finalized()
        report = batch_report(request, workspace=self.ws)
        exported = export_dataset(self.ref, self.ws.root / "dataset.json", workspace=self.ws)
        self.assertEqual(self.ws.read(exported, checked=True)["batches"][request.batch_id]["audit"], report["audit"])
        cleanup_response(request, exported, workspace=self.ws)
        process_batch(request, self.ws.root / "responses" / "batch1.json", holdout=self.holdout,
                      accepted_train_ref=self.ref, workspace=self.ws)
        self.assertEqual(batch_report(request, workspace=self.ws), report)
        state = load_run(self.ws)
        state["jobs"][request.batch_id]["audit"]["after"]["remaining_by_group"]["general"] = 1
        with self.ws.writer():
            self.ws.write(self.ref, state)
        with self.assertRaises(PipelineError):
            load_run(self.ws)


class ProcessingTests(FixtureCase):
    def test_deep_json_discards_target_with_unknown_counts(self):
        self.boot()
        request = self.request()
        path = self.response(request, [])
        path.write_bytes(b'[' * 2000 + b']' * 2000)
        result = process_batch(request, path, holdout=self.holdout, accepted_train_ref=self.ref, workspace=self.ws)
        self.assertEqual(result.status, "discarded")
        self.assertIsNone(result.counts.generated)
        self.assertEqual(load_run(self.ws)["accepted"], [])

    def test_normalized_holdout_overlap_does_not_count_as_train(self):
        self.rows[1]["pair"]["en"] = unicodedata.normalize("NFD", "SYNTHETIC café")
        self.rows[1]["pair"]["vi"] = "SYNTHETIC thử"
        self.boot(groups(2))
        result = self.process(self.request(count=2), [ai_pair("SYNTHETIC café", "SYNTHETIC thử"), ai_pair()])
        self.assertEqual(result.counts.holdout_overlap, 1)
        self.assertEqual(result.counts.accepted, 1)

    def test_filter_order_counts_and_exact_pair_semantics(self):
        self.boot(groups(10))
        request = self.request(count=10)
        held = read_holdout(self.holdout, workspace=self.ws)["test"][0]
        pairs = [ai_pair("", "blank"), ai_pair("a\0", "control"), ai_pair(held["en"], held["vi"]),
                 ai_pair("SYNTHETIC A", "SYNTHETIC B"), ai_pair("SYNTHETIC A", "SYNTHETIC B"),
                 ai_pair("SYNTHETIC A", "SYNTHETIC C"), ai_pair("SYNTHETIC A suffix", "SYNTHETIC B suffix"),
                 ai_pair("https://a.example", "https://b.example"), ai_pair("OK", "OK"),
                 ai_pair("abc", "tieng viet khong dau")]
        result = self.process(request, pairs)
        self.assertEqual(asdict(result.counts), dict(generated=10, mechanical=2, holdout_overlap=1,
                         duplicate_train=1, screened_out=1, accepted=5, ai_unprocessed=0))
        state = load_run(self.ws)
        self.assertEqual(len(state["accepted"]), 5)
        self.assertEqual(state["jobs"][request.batch_id]["counts"]["accepted"], 5)
        serialized = json.dumps(state)
        self.assertNotIn("rejected", serialized)
        self.assertNotIn("https://a.example", serialized)

    def test_cross_batch_exact_and_normalized_overlap(self):
        self.boot(groups(4))
        nfd = unicodedata.normalize("NFD", "café")
        self.process(self.request(), [ai_pair(nfd, "SYNTHETIC VI café")])
        result = self.process(self.request("batch2", 3), [ai_pair("café", "SYNTHETIC VI café"),
                        ai_pair("café", "different VI"), ai_pair("different EN", "SYNTHETIC VI café")])
        self.assertEqual(result.counts.duplicate_train, 1)
        self.assertEqual(result.counts.accepted, 2)
        self.assertEqual(len(load_run(self.ws)["accepted"]), 3)

    def test_wrong_response_batch_cannot_select_other_target(self):
        self.boot()
        request = self.request()
        path = self.write("responses/batch1.json", {"batch_id": "other", "pairs": [ai_pair()]})
        outcome = process_batch(request, path, holdout=self.holdout, accepted_train_ref=self.ref, workspace=self.ws)
        self.assertEqual(outcome.batch_id, "batch1")
        self.assertEqual(outcome.status, "discarded")
        self.assertEqual(set(load_run(self.ws)["jobs"]), {"batch1"})

    def test_zero_output_commits_zero_and_stops_immediately(self):
        self.boot()
        outcome = self.process(self.request(), [])
        self.assertEqual(outcome.status, "committed")
        self.assertEqual(outcome.counts.generated, 0)
        self.assertEqual(progress(workspace=self.ws)["stop_reason"], "zero_progress")
        with self.assertRaises(PipelineError):
            self.request("batch2")
        with self.assertRaises(PipelineError):
            finalize_train(self.ref, self.targets, workspace=self.ws)

    def test_valid_all_filtered_batch_also_stops(self):
        self.boot()
        result = self.process(self.request(), [ai_pair("\0", "invalid")])
        self.assertEqual(result.counts.mechanical, 1)
        self.assertEqual(result.counts.accepted, 0)
        self.assertEqual(progress(workspace=self.ws)["stop_reason"], "zero_progress")

    def test_missing_io_and_checkpoint_permission_failure_remain_pending(self):
        self.boot()
        request = self.request()
        path = self.ws.root / "responses" / "batch1.json"
        before = self.ref.read_bytes()
        with self.assertRaises(FileNotFoundError):
            process_batch(request, path, holdout=self.holdout, accepted_train_ref=self.ref, workspace=self.ws)
        self.assertEqual(before, self.ref.read_bytes())
        self.response(request, [ai_pair()])
        with patch.object(Path, "read_bytes", side_effect=PermissionError("synthetic response denial")):
            with self.assertRaises(PermissionError):
                process_batch(request, path, holdout=self.holdout, accepted_train_ref=self.ref, workspace=self.ws)
        self.assertEqual(before, self.ref.read_bytes())
        with patch("core9.phase01.storage.os.replace", side_effect=PermissionError("synthetic checkpoint denial")):
            with self.assertRaises(PermissionError):
                process_batch(request, path, holdout=self.holdout, accepted_train_ref=self.ref, workspace=self.ws)
        self.assertEqual(before, self.ref.read_bytes())
        self.assertEqual(progress(workspace=self.ws)["pending"], [request.batch_id])
        self.assertEqual(load_run(self.ws)["accepted"], [])
        self.assertEqual(list(self.ws.root.glob('*.tmp')), [])
        self.assertEqual(process_batch(request, path, holdout=self.holdout, accepted_train_ref=self.ref, workspace=self.ws).counts.accepted, 1)

    def test_replay_resume_and_no_double_count_after_raw_cleanup(self):
        request = self.finalized()
        exported = export_dataset(self.ref, self.ws.root / "dataset.json", workspace=self.ws)
        before = self.ref.read_bytes()
        cleanup_response(request, exported, workspace=self.ws)
        path = self.ws.root / "responses" / "batch1.json"
        self.assertFalse(path.exists())
        replay = process_batch(request, path, holdout=self.holdout, accepted_train_ref=self.ref, workspace=self.ws)
        self.assertEqual(replay.counts.accepted, 1)
        self.assertEqual(before, self.ref.read_bytes())
        self.assertEqual(len(load_run(self.ws)["accepted"]), 1)

    def test_one_writer_reader_block_and_no_stale_lock_recovery(self):
        self.boot()
        other = SyntheticWorkspace(self.ws.root)
        with self.ws.writer():
            with self.assertRaises(FileExistsError):
                with other.writer():
                    self.fail("Second writer entered")
            with self.assertRaises(PipelineError):
                load_run(other)
        self.write(".writer", "synthetic stale owner")
        with self.assertRaises(FileExistsError):
            self.request()
        self.assertTrue((self.ws.root / ".writer").exists())

    def test_holdout_or_checkpoint_corruption_stops_pending(self):
        self.boot()
        self.request()
        original = self.holdout.membership_ref.read_bytes()
        self.holdout.membership_ref.write_bytes(original + b' ')
        # Whitespace is harmless under canonical binding; actual content changes are not.
        self.assertEqual(progress(workspace=self.ws)["pending"], ["batch1"])
        value = self.ws.read(self.holdout.membership_ref, checked=True)
        value["test"][0]["vi"] += " CHANGED"
        with self.ws.writer():
            self.ws.write(self.holdout.membership_ref, value)
        with self.assertRaises(PipelineError):
            load_run(self.ws)


class OperationsTests(FixtureCase):
    def test_checkpoint_checksum_corruption_is_not_repaired(self):
        self.boot()
        self.request()
        damaged = self.ref.read_bytes().replace(b'"schema_version":2', b'"schema_version":3')
        self.ref.write_bytes(damaged)
        with self.assertRaises(PipelineError):
            load_run(self.ws)
        self.assertEqual(self.ref.read_bytes(), damaged)

    def test_missing_stop_invariant_cannot_resume(self):
        self.boot()
        self.process(self.request(), [])
        state = load_run(self.ws)
        state["stop_reason"] = None
        with self.ws.writer():
            self.ws.write(self.ref, state)
        with self.assertRaises(PipelineError):
            load_run(self.ws)
        with self.assertRaises(PipelineError):
            self.request("batch2")

    def test_missing_ai_error_stop_and_corrupt_counts_are_rejected(self):
        self.boot()
        request = self.request()
        discard_failed_batch(request, workspace=self.ws)
        state = load_run(self.ws)
        altered = deepcopy(state)
        altered["stop_reason"] = None
        with self.ws.writer():
            self.ws.write(self.ref, altered)
        with self.assertRaises(PipelineError):
            load_run(self.ws)
        altered = deepcopy(state)
        altered["jobs"][request.batch_id]["counts"]["accepted"] = 1
        with self.ws.writer():
            self.ws.write(self.ref, altered)
        with self.assertRaises(PipelineError):
            load_run(self.ws)

    def test_terminal_cleanup_after_partial_run_stops_without_fake_finalize(self):
        self.boot(groups(2))
        first = self.request()
        self.process(first, [ai_pair()])
        second = self.request("batch2")
        self.process(second, [ai_pair("", "filtered")])
        before = self.ref.read_bytes()
        cleanup_response(first, workspace=self.ws)
        cleanup_response(second, workspace=self.ws)
        self.assertEqual(before, self.ref.read_bytes())
        self.assertFalse((self.ws.root / "responses" / "batch1.json").exists())
        self.assertFalse((self.ws.root / "responses" / "batch2.json").exists())
        self.assertEqual(len(load_run(self.ws)["accepted"]), 1)
        self.assertIsNone(load_run(self.ws)["finalized"])
        with self.assertRaises(PipelineError):
            finalize_train(self.ref, self.targets, workspace=self.ws)

    def test_discard_cleanup_and_replay_preserve_counts(self):
        self.boot()
        request = self.request()
        self.process(request, [ai_pair(group="it_technical")])
        before = self.ref.read_bytes()
        cleanup_response(request, workspace=self.ws)
        result = process_batch(request, self.ws.root / "responses" / "batch1.json", holdout=self.holdout,
                               accepted_train_ref=self.ref, workspace=self.ws)
        self.assertEqual(result.status, "discarded")
        self.assertEqual(result.counts.ai_unprocessed, 1)
        self.assertEqual(before, self.ref.read_bytes())

    def test_pending_raw_response_is_not_cleaned(self):
        self.boot()
        request = self.request()
        path = self.response(request, [ai_pair()])
        with self.assertRaises(PipelineError):
            cleanup_response(request, workspace=self.ws)
        self.assertTrue(path.exists())

    def test_supplement_only_missing_groups_and_budget_is_finite(self):
        self.assertEqual(plan_supplement(groups(2, 1), groups(1, 1)), groups(1))
        self.boot(groups(3), max_batches=1)
        self.process(self.request(count=2), [ai_pair()])
        self.assertEqual(progress(workspace=self.ws), {"remaining": groups(2), "pending": [], "stop_reason": "batch_budget", "complete": False})
        with self.assertRaises(PipelineError):
            self.request("batch2")
        self.assertEqual(len(load_run(self.ws)["jobs"]), 1)

    def test_pending_request_resume_blocks_new_batch(self):
        self.boot(groups(2))
        request = self.request()
        payload = request_payload(request, workspace=self.ws)
        with self.assertRaises(PipelineError):
            self.request("batch2")
        with self.assertRaises(PipelineError):
            self.request()
        self.assertEqual(payload, request_payload(request, workspace=SyntheticWorkspace(self.ws.root)))
        self.process(request, [ai_pair()])
        self.assertEqual(progress(workspace=self.ws)["remaining"], groups(1))

    def test_explicit_ai_failure_no_retry_or_fallback(self):
        self.boot()
        request = self.request()
        result = discard_failed_batch(request, workspace=self.ws)
        self.assertEqual(result.status, "discarded")
        self.assertIsNone(result.counts.generated)
        self.assertEqual(result.counts.accepted, 0)
        before = self.ref.read_bytes()
        self.assertEqual(discard_failed_batch(request, workspace=self.ws), result)
        self.assertEqual(before, self.ref.read_bytes())
        with self.assertRaises(PipelineError):
            self.request("batch2")

    def test_finalize_export_incomplete_pending_and_immutable(self):
        self.boot(groups(2))
        with self.assertRaises(PipelineError):
            finalize_train(self.ref, self.targets, workspace=self.ws)
        with self.assertRaises(PipelineError):
            export_dataset(self.ref, self.ws.root / "dataset.json", workspace=self.ws)
        request = self.request(count=2)
        with self.assertRaises(PipelineError):
            finalize_train(self.ref, self.targets, workspace=self.ws)
        self.process(request, [ai_pair("a", "b"), ai_pair("c", "d")])
        finalize_train(self.ref, self.targets, workspace=self.ws)
        exported = export_dataset(self.ref, self.ws.root / "dataset.json", workspace=self.ws)
        first = exported.read_bytes()
        payload = self.ws.read(exported, checked=True)
        self.assertEqual(payload["holdout"], read_holdout(self.holdout, workspace=self.ws))
        self.assertEqual(payload["train"], load_run(self.ws)["accepted"])
        self.assertEqual(payload["train_counts"], groups(2))
        self.assertEqual(export_dataset(self.ref, exported, workspace=self.ws), exported)
        self.assertEqual(first, exported.read_bytes())
        with self.assertRaises(PipelineError):
            self.request("batch2")
        changed = deepcopy(payload)
        changed["holdout"]["evidence"]["credit"] = "tampered"
        with self.ws.writer():
            self.ws.write(exported, changed)
        with self.assertRaises(PipelineError):
            cleanup_response(request, exported, workspace=self.ws)
        self.assertTrue((self.ws.root / "responses" / "batch1.json").exists())


class NotebookTests(FixtureCase):
    def test_demo_rejects_wrong_project_before_writing(self):
        from .demo_cleaning import run_demo
        with patch.object(Path, "mkdir", side_effect=AssertionError("Không được ghi sai project")):
            with self.assertRaises(ValueError):
                run_demo(self.ws.root)

    def test_notebook_executes_shared_pipeline_and_actual_audits(self):
        notebook = json.loads((ROOT / "notebooks/phase01/lam_sach.ipynb").read_text(encoding="utf-8"))
        namespace, output = {}, io.StringIO()
        with contextlib.redirect_stdout(output):
            for i, cell in enumerate(notebook["cells"]):
                if cell["cell_type"] == "code" and cell.get("metadata", {}).get("core9_scope") != "official_evidence":
                    exec(compile("".join(cell["source"]), f"notebook-cell-{i}", "exec"), namespace)
        result = namespace["ket_qua"]
        self.assertEqual(len(result["steps"]), 10)
        self.assertEqual(result["steps"][7], "Loại cặp chỉ chứa địa chỉ URL/email")
        first, second = [report["audit"] for report in result["batches"]]
        self.assertEqual(first["before"]["received_pairs"], 10)
        self.assertEqual(first["after"]["kept"], 4)
        self.assertEqual(first["after"]["remaining_by_group"], groups(6))
        self.assertEqual(first["after"]["removed"], {"mechanical": 2, "holdout_overlap": 1,
            "duplicate_train": 1, "bare_url_email": 2, "ai_unprocessed": 0})
        self.assertEqual(second["after"]["kept"], 6)
        self.assertEqual(second["after"]["remaining_by_group"], groups())
        self.assertEqual(result["export"]["train_counts"], groups(10))
        self.assertTrue(result["synthetic"])
        self.assertIn("Số cặp thực nhận", output.getvalue())
        saved_output = "".join("".join(item["text"]) for cell in notebook["cells"]
                              if cell["cell_type"] == "code" and cell.get("metadata", {}).get("core9_scope") != "official_evidence" for item in cell["outputs"])
        self.assertEqual(output.getvalue(), saved_output)
        self.assertEqual(len({cell["id"] for cell in notebook["cells"]}), len(notebook["cells"]))
        self.assertEqual(list((ROOT / "tests" / ".synthetic_runs").iterdir()), [self.ws.root])


class FlowTests(FixtureCase):
    def test_end_to_end_supplement_export_cleanup(self):
        self.boot(groups(2, 1, 1), max_batches=5)
        first = self.request("general1", 2)
        one = self.process(first, [ai_pair("SYNTHETIC cache", "SYNTHETIC bộ nhớ đệm")])
        self.assertEqual(one.counts.generated, 1)
        self.assertEqual(progress(workspace=self.ws)["remaining"], groups(1, 1, 1))
        for name, group in (("general2", "general"), ("communication", "it_communication"), ("technical", "it_technical")):
            self.process(self.request(name, 1, group), [ai_pair(f"SYNTHETIC EN {name}", f"SYNTHETIC VI {name}", group)])
        self.assertTrue(progress(workspace=self.ws)["complete"])
        self.assertEqual(len(load_run(self.ws)["accepted"]), 4)
        finalize_train(self.ref, self.targets, workspace=self.ws)
        dataset = export_dataset(self.ref, self.ws.root / "dataset.json", workspace=self.ws)
        before = dataset.read_bytes()
        cleanup_response(first, dataset, workspace=self.ws)
        self.assertEqual(before, dataset.read_bytes())
        self.assertEqual(self.ws.read(dataset, checked=True)["holdout"]["evidence"]["credit"], "SYNTHETIC attribution")
        self.assertEqual(len(load_run(self.ws)["accepted"]), 4)
        self.assertTrue(all(x is False for x in load_scaffold(ROOT).project["actions"].values()))


if __name__ == "__main__":
    unittest.main()
