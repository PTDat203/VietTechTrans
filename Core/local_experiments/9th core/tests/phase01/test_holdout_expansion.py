"""Mở rộng membership trên fixture; không mở dữ liệu thật hoặc dùng chúng làm mẫu."""
from copy import deepcopy
from dataclasses import asdict
import json
import hashlib
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

from .test_pipeline import FixtureCase, ROOT, groups, source_pair
from core9.phase01.contracts import HoldoutBinding
from core9.phase01.holdout import choose_holdout, expand_holdout, holdout_payload, validate_holdout, refresh_holdout_evidence
from core9.phase01.holdout_reader import prepare_holdout_expansion
from core9.phase01.storage import PipelineError, atomic_document, canonical, checked_document, digest
from core9.phase01.text_checks import NORMALIZATION_VERSION, pair_key
sys.path.insert(0, str(ROOT / "scripts/phase01/sources"))
import expand_public_holdout as local_expansion
import process_public_review as public_reader


class LocalPublicExpansionTests(FixtureCase):
    def test_local_base_pair_attribution_keeps_full_about_binding_and_membership(self):
        sid = "synthetic-attributed"
        rows = [source_pair("SYNTHETIC attributed-v", group="it_communication", uses=("research", "validation"), development=True),
                source_pair("SYNTHETIC attributed-t", group="it_technical", uses=("research", "test"))]
        evidence = {"rights": "SYNTHETIC research validation/test grant"}
        for i, row in enumerate(rows):
            row["pair"]["context"] = "SYNTHETIC source context"
            row["pair"]["source"].update(project_ref="synthetic-source", source_ref=sid, ordinal=i,
                rights_evidence_ref="rights", attribution_ref="core8-credit:" + row["pair"]["pair_id"])
            evidence[row["pair"]["source"]["attribution_ref"]] = canonical({
                "attribution": "SYNTHETIC owners and sentence IDs", "source_ordinal": i, "upstream_line": i + 10}).decode()
        about = "SYNTHETIC full _about notice and translator credit"
        credit = {"source_id": sid, "documents": {"_about.txt": {
            "sha256": hashlib.sha256(about.encode()).hexdigest(), "text": about}},
            "copyright_header": "SYNTHETIC copyright", "upstream_metadata": None, "notice": "SYNTHETIC unchanged-source notice"}
        evidence["core9-source-credit:" + sid] = canonical(credit).decode()
        base = {"schema_version": 1, "source_project": "synthetic-source", "source_checkpoint_sha256": "a" * 64,
                "records": [], "evidence": {}}
        clean = {**base, "records": rows, "evidence": evidence}
        scope = {"sources": {sid: {"purpose": "research"}}}
        entry = {"source_id": sid, "groups": ["it_communication", "it_technical"]}
        atomic_document(self.ws.root / "data/holdout/projection.json", base)
        paths = []
        for key, value in (("clean", clean), ("scope", scope), ("credit", credit)):
            ref = "data/sources/" + sid + "/" + key + ".json"
            atomic_document(self.ws.root / ref, value)
            entry[key + "_ref"], entry[key + "_sha256"] = ref, digest(value)
            paths.append(self.ws.root / ref)
        old = public_reader.merge_local_accepted(base, clean)
        locked = holdout_payload(choose_holdout({**old, "content_sha256": digest(old)},
            {"validation": groups(0, 1, 0), "test": groups(0, 0, 1)}, seed=17, purpose="research"))
        self.assertNotIn(about, str(locked["evidence"]))
        before = {p: p.read_bytes() for p in paths}
        config = SimpleNamespace(holdout={"supplements": [entry]})
        with patch.object(public_reader, "ROOT", self.ws.root):
            projection = local_expansion.merge_public(public_reader.local_base(config), [])
            binding = HoldoutBinding(self.ws.root / "old-lock.json", digest(locked), NORMALIZATION_VERSION)
            with patch("core9.phase01.holdout.choose_holdout", side_effect=AssertionError("No sampling")):
                updated = refresh_holdout_evidence({**projection, "content_sha256": digest(projection)}, locked, binding)
            for split in ("validation", "test"):
                self.assertEqual(canonical(updated[split]), canonical(locked[split]))
                for pair in updated[split]:
                    ref = pair["source"]["attribution_ref"]
                    notice = json.loads(updated["evidence"][ref])
                    self.assertEqual(notice["attribution"], clean["evidence"][ref])
                    self.assertEqual(notice["source_credit"]["documents"], credit["documents"])
                    self.assertEqual(notice["source_credit"]["supplement_bindings"], entry)
            entry["credit_sha256"] = "0" * 64
            with self.assertRaises(PipelineError): public_reader.local_base(config)
            changed = deepcopy(projection); changed["records"][0]["pair"]["context"] += " changed"
            with self.assertRaises(PipelineError):
                refresh_holdout_evidence({**changed, "content_sha256": digest(changed)}, locked, binding)
        self.assertEqual(before, {p: p.read_bytes() for p in paths})

    def local_fixture(self):
        rows = [source_pair("SYNTHETIC old-v", uses=("research", "validation"), development=True),
                source_pair("SYNTHETIC old-t", uses=("research", "test"))]
        self.base = {"schema_version": 1, "source_project": "synthetic-source", "source_checkpoint_sha256": "a" * 64,
                     "records": rows, "evidence": {"rights": "SYNTHETIC parent permission", "credit": "SYNTHETIC full parent credit"}}
        self.parent = holdout_payload(choose_holdout({**self.base, "content_sha256": digest(self.base)},
            {"validation": groups(1), "test": groups(1)}, seed=17, purpose="research"))
        atomic_document(self.ws.root / "data/holdout/lock.json", self.parent)
        public_rows = [source_pair("SYNTHETIC new-" + str(i), group="it_technical") for i in range(2)]
        for i, row in enumerate(public_rows):
            row["pair"]["source"].update(project_ref=str(self.ws.root), source_ref="synthetic-public", ordinal=i,
                                         rights_evidence_ref="public-rights", attribution_ref="public-credit")
        self.clean = {"schema_version": 1, "source_project": str(self.ws.root), "source_checkpoint_sha256": "b" * 64,
                      "records": public_rows, "evidence": {"public-rights": "SYNTHETIC public grant", "public-credit": "SYNTHETIC public full credit"}}
        self.binding = {"source_id": "synthetic-public", "project_ref": str(self.ws.root), "snapshot_sha256": "b" * 64,
                        "review_sha256": "c" * 64, "rights_sha256": "d" * 64}
        self.ref = "data/sources/review-20261130-v3/processed/synthetic-local/clean.json"
        atomic_document(self.ws.root / self.ref, self.clean)
        self.audit = {"binding": self.binding, "clean_sha256": digest(self.clean)}
        atomic_document((self.ws.root / self.ref).with_name("audit.json"), self.audit)
        atomic_document(self.ws.root / "data/sources/review-20261130-v3/inputs.json",
                        {"candidate_sources": {"synthetic-public": {"metadata_sha256": "b" * 64}}})
        self.entry = {"source_id": "synthetic-public", "clean_ref": self.ref,
                      "clean_sha256": digest(self.clean), "audit_sha256": digest(self.audit)}
        self.plan = {"parent_lock_sha256": digest(self.parent), "base_projection_sha256": digest(self.base), "sources": [self.entry]}
        self.config = SimpleNamespace(root=self.ws.root, policy={"targets": {s: groups(1, 0, 1) for s in ("validation", "test")}},
                                      holdout={"seed": 19, "purpose": "research"},
                                      project={"actions": dict.fromkeys(("holdout", "ai_generation", "processing", "glossary", "export"), False)},
                                      generation={"dispatch_enabled": False})

    def execute(self, plan, name, *, preserve_membership=False):
        ref = "data/holdout/80k-v4/inputs-" + name + ".json"
        atomic_document(self.ws.root / ref, plan)
        with patch.object(local_expansion, "ROOT", self.ws.root), patch.object(public_reader, "ROOT", self.ws.root), \
                patch.object(local_expansion, "_holdout_config", return_value=self.config), \
                patch.object(local_expansion, "load_scaffold", return_value=self.config), \
                patch.object(local_expansion, "local_base", return_value=deepcopy(self.base)):
            return local_expansion.run(ref, "data/holdout/80k-v4/" + name, execute=True, preserve_membership=preserve_membership)

    def test_local_guard_stops_before_reading_source_or_writing_outputs(self):
        with patch.object(Path, "read_bytes", side_effect=AssertionError("No source I/O")), patch.object(local_expansion, "read", side_effect=AssertionError("No source I/O")):
            with self.assertRaises(PipelineError): local_expansion.run("not-read", "not-written")
            with self.assertRaises(PipelineError): local_expansion.run("not-read", "not-written", preserve_membership=True)

    def test_merge_keeps_parent_credit_and_rejects_duplicate_source_or_pair(self):
        self.local_fixture(); before = deepcopy((self.base, self.clean))
        merged = local_expansion.merge_public(self.base, [(self.clean, self.binding)])
        self.assertEqual(merged["evidence"]["credit"], self.base["evidence"]["credit"])
        self.assertEqual(merged["supplement_bindings"]["synthetic-public"]["review_sha256"], "c" * 64)
        self.assertEqual((self.base, self.clean), before)
        with self.assertRaises(PipelineError): local_expansion.merge_public(self.base, [(self.clean, self.binding)] * 2)
        duplicate = deepcopy(self.clean)
        duplicate["records"][0]["pair"].update(en=self.base["records"][0]["pair"]["en"], vi=self.base["records"][0]["pair"]["vi"])
        with self.assertRaises(PipelineError): local_expansion.merge_public(self.base, [(duplicate, self.binding)])

    def test_local_clean_or_audit_pin_mismatch_stops_before_sampling(self):
        self.local_fixture(); bad = deepcopy(self.plan); bad["sources"][0]["audit_sha256"] = "f" * 64
        with patch.object(local_expansion, "expand_holdout", side_effect=AssertionError("Must not sample")):
            with self.assertRaises(PipelineError): self.execute(bad, "bad-pin")
        self.assertFalse((self.ws.root / "data/holdout/80k-v4/bad-pin").exists())

    def test_local_shortage_only_reports_and_full_lock_keeps_parent_on_replay(self):
        self.local_fixture(); short = {**self.plan, "sources": []}
        result = self.execute(short, "short")
        self.assertFalse(result["quota_feasible"])
        self.assertEqual(result["report"]["groups"]["it_technical"]["shortfall_disjoint"], 2)
        self.assertTrue(Path(result["eligibility_ref"]).exists())
        self.assertFalse((self.ws.root / "data/holdout/80k-v4/short/projection.json").exists())
        self.assertFalse((self.ws.root / "data/holdout/80k-v4/short/lock.json").exists())
        result = self.execute(self.plan, "complete")
        self.assertTrue(result["quota_feasible"])
        paths = [Path(result[k]) for k in ("projection_ref", "lock_ref", "eligibility_ref")]
        before = [p.read_bytes() for p in paths]
        child = checked_document(json.loads(paths[1].read_text(encoding="utf-8")))
        for split in ("validation", "test"):
            old = {p["pair_id"]: p for p in self.parent[split]}
            self.assertTrue(old.keys() <= {p["pair_id"] for p in child[split]})
            self.assertTrue(all(canonical(p) == canonical(old[p["pair_id"]]) for p in child[split] if p["pair_id"] in old))
        self.assertEqual(self.execute(self.plan, "complete")["lock_sha256"], result["lock_sha256"])
        self.assertEqual([p.read_bytes() for p in paths], before)
        self.assertFalse(any(p["development_use"] for p in child["test"]))

    def test_credit_refresh_writes_new_version_without_sampling_or_changing_old_bytes(self):
        self.local_fixture()
        first = self.execute(self.plan, "selected-first")
        old_path = Path(first["lock_ref"])
        paths = [Path(first[k]) for k in ("lock_ref", "projection_ref", "eligibility_ref")]
        before = {p: p.read_bytes() for p in paths}
        self.base["evidence"]["credit"] = "SYNTHETIC complete amended credit notice"
        plan = {**self.plan, "base_projection_sha256": digest(self.base),
                "preserved_membership_ref": old_path.relative_to(self.ws.root).as_posix(),
                "preserved_membership_sha256": first["lock_sha256"]}
        self.config.active_holdout = {"status": "pending"}
        with patch.object(local_expansion, "expand_holdout", side_effect=AssertionError("No sampling")):
            result = self.execute(plan, "credit-fixed", preserve_membership=True)
        old = checked_document(json.loads(before[old_path]))
        updated = checked_document(json.loads(Path(result["lock_ref"]).read_bytes()))
        self.assertEqual((canonical(old["validation"]), canonical(old["test"])),
                         (canonical(updated["validation"]), canonical(updated["test"])))
        self.assertEqual(updated["evidence"]["credit"], self.base["evidence"]["credit"])
        self.assertIs(result["report"]["sampling_performed"], False)
        self.assertIs(result["report"]["membership_unchanged"], True)
        self.assertEqual(before, {p: p.read_bytes() for p in paths})
        bad = {**plan, "preserved_membership_sha256": "0" * 64}
        with self.assertRaises(PipelineError): self.execute(bad, "bad-preserved-pin", preserve_membership=True)
        self.assertFalse((self.ws.root / "data/holdout/80k-v4/bad-preserved-pin").exists())


class ExpansionTests(FixtureCase):
    def test_new_selection_does_not_reserve_historical_membership(self):
        self.boot_expansion()
        report, candidate = expand_holdout({**self.projection, "content_sha256": digest(self.projection)}, None,
                                          self.target, seed=19, purpose="research")
        self.assertIsNotNone(candidate)
        self.assertIsNone(report["parent_lock_sha256"])
        self.assertEqual(report["groups"]["general"]["retained"], {"validation": 0, "test": 0})
    def boot_expansion(self, *, rows=None, quotas=None):
        original = [source_pair("old-v", uses=("research", "validation"), development=True),
                    source_pair("old-t", uses=("research", "test"))]
        self.extra = [source_pair("extra-v", uses=("research", "validation"), development=True),
                      source_pair("extra-t", uses=("research", "test")), source_pair("shared")]
        self.projection = {"schema_version": 1, "source_project": "synthetic-source",
            "source_checkpoint_sha256": "a" * 64, "records": original if rows is None else rows,
            "evidence": {"rights": "SYNTHETIC permission", "credit": "SYNTHETIC credit"}}
        parent_source = {**self.projection, "records": original}
        self.parent = holdout_payload(choose_holdout({**parent_source, "content_sha256": digest(parent_source)},
            {"validation": groups(1), "test": groups(1)}, seed=17, purpose="research"))
        if rows is None:
            self.projection["records"] = original + self.extra
        self.target = quotas or {"validation": groups(2), "test": groups(2)}

    def expand(self):
        return expand_holdout({**self.projection, "content_sha256": digest(self.projection)}, self.parent,
                              self.target, seed=19, purpose="research")

    def reader_fixture(self):
        self.project = self.ws.root / "layout/9th core"
        directory = self.project / "configs/phase01"
        directory.mkdir(parents=True)
        for name in ("project.toml", "holdout.json", "policy.json", "generation.json"):
            (directory / name).write_bytes((ROOT / "configs/phase01" / name).read_bytes())
        project = (directory / "project.toml").read_text(encoding="utf-8")
        (directory / "project.toml").write_text(project.replace("holdout = false", "holdout = true"), encoding="utf-8")
        self.parent_path = self.project / "data/holdout/lock.json"
        self.old_projection = self.project / "data/holdout/projection.json"
        atomic_document(self.parent_path, self.parent)
        atomic_document(self.old_projection, {"historical": "SYNTHETIC original projection"})
        self.plan = json.loads((directory / "holdout.json").read_bytes())
        self.plan.update(checkpoint_sha256="a" * 64, purpose="research", source_ids=["fixture-source"], supplements=[], seed=19)
        self.plan["expansion"] = {"parent_lock_sha256": digest(self.parent),
            "projection_ref": "data/holdout/80k-v1/projection.json", "locked_membership_ref": "data/holdout/80k-v1/lock.json",
            "report_ref": "data/holdout/80k-v1/eligibility.json"}
        (directory / "holdout.json").write_bytes(canonical(self.plan))
        policy = json.loads((directory / "policy.json").read_bytes())
        policy["targets"].update(self.target)
        (directory / "policy.json").write_bytes(canonical(policy))
        self.new_area = self.project / "data/holdout/80k-v1"

    def test_preserves_old_split_credit_development_and_only_samples_additions(self):
        self.boot_expansion()
        before = deepcopy(self.parent)
        report, candidate = self.expand()
        self.assertTrue(report["quota_feasible"])
        self.assertEqual(self.parent, before)
        self.assertEqual(report["groups"]["general"]["eligible_total"], dict(validation=3, test=3, unique=5))
        lock = holdout_payload(candidate)
        for split in ("validation", "test"):
            self.assertEqual(lock[split][0], self.parent[split][0])
        keys = [pair_key(p) for split in ("validation", "test") for p in lock[split]]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertTrue(any(p["development_use"] for p in lock["validation"]))
        self.assertFalse(any(p["development_use"] for p in lock["test"]))
        self.assertEqual(lock["evidence"], self.parent["evidence"])
        self.assertEqual(self.expand(), (report, candidate))

    def test_individual_split_enough_but_shared_insufficient_is_not_assigned_to_one_split(self):
        self.boot_expansion(quotas={"validation": groups(3), "test": groups(3)})
        self.projection["records"] = self.projection["records"][:2] + [source_pair(f"shared-{i}") for i in range(3)]
        report, candidate = self.expand()
        self.assertIsNone(candidate)
        g = report["groups"]["general"]
        self.assertEqual(g["additional_quota"], dict(validation=2, test=2))
        self.assertEqual(g["available_after_retaining"]["shared"], 3)
        self.assertEqual(g["shortfall_each_split"], dict(validation=0, test=0))
        self.assertEqual(g["shortfall_disjoint"], 1)

    def add_public_binding(self):
        self.projection["supplement_bindings"] = {"synthetic-public": {
            "project_ref": "synthetic-core9", "snapshot_sha256": "b" * 64,
            "review_sha256": "c" * 64, "rights_sha256": "d" * 64}}
        self.projection["evidence"].update(public_rights="SYNTHETIC explicit unit permission; snapshot b/review c/rights d",
                                           public_credit="SYNTHETIC named public author/translator")
        for row in self.projection["records"][2:]:
            row["pair"]["source"].update(project_ref="synthetic-core9", source_ref="synthetic-public",
                                           rights_evidence_ref="public_rights", attribution_ref="public_credit")

    def test_public_review_keeps_its_project_binding_and_parent_unchanged(self):
        self.boot_expansion(); self.add_public_binding()
        before = deepcopy(self.parent)
        report, candidate = self.expand()
        self.assertTrue(report["quota_feasible"])
        lock = holdout_payload(candidate)
        self.assertEqual(self.parent, before)
        self.assertEqual(lock["source_checkpoint_sha256"], self.parent["source_checkpoint_sha256"])
        for split in ("validation", "test"):
            self.assertEqual(lock[split][0], self.parent[split][0])
            self.assertEqual(lock[split][1]["source"]["project_ref"], "synthetic-core9")
        self.assertEqual(lock["evidence"]["public_credit"], self.projection["evidence"]["public_credit"])
        self.assertEqual(lock["evidence"]["public_rights"], self.projection["evidence"]["public_rights"])
        self.assertFalse(any(row["development_use"] for row in lock["test"]))

    def test_public_source_requires_explicit_project_and_well_formed_pins(self):
        self.boot_expansion(); self.add_public_binding()
        valid = deepcopy(self.projection)
        self.projection.pop("supplement_bindings")
        with self.assertRaises(PipelineError): self.expand()
        for key in ("snapshot_sha256", "review_sha256", "rights_sha256", "project_ref"):
            self.projection = deepcopy(valid)
            self.projection["supplement_bindings"]["synthetic-public"][key] = ""
            with self.subTest(key=key), self.assertRaises(PipelineError): self.expand()
        self.projection = deepcopy(valid)
        self.projection["supplement_bindings"]["synthetic-public"]["project_ref"] = "synthetic-source"
        with self.assertRaises(PipelineError): self.expand()

    def test_public_duplicate_cannot_create_another_membership_or_expand_rights(self):
        self.boot_expansion(); self.add_public_binding()
        old = self.projection["records"][0]["pair"]
        new = self.projection["records"][2]["pair"]
        new.update(en=old["en"], vi=old["vi"])
        with self.assertRaises(PipelineError): self.expand()

    def test_reports_each_group_and_separate_split_shortages(self):
        self.boot_expansion(quotas={"validation": groups(4, 1, 1), "test": groups(3, 1, 1)})
        report, candidate = self.expand()
        self.assertIsNone(candidate)
        self.assertEqual(report["groups"]["general"]["shortfall_each_split"], dict(validation=1, test=0))
        for group in ("it_communication", "it_technical"):
            self.assertEqual(report["groups"][group]["shortfall_disjoint"], 2)
            self.assertEqual(report["groups"][group]["eligible_total"]["unique"], 0)

    def test_parent_rights_identity_context_or_duplicate_change_stops(self):
        self.boot_expansion()
        original = deepcopy(self.projection)
        for kind in ("rights", "context", "duplicate", "checkpoint"):
            self.projection = deepcopy(original)
            if kind == "rights":
                self.projection["records"][0]["pair"]["permitted_uses"] = ["research", "test"]
            elif kind == "context":
                self.projection["records"][0]["pair"]["context"] = "Changed SYNTHETIC context"
            elif kind == "duplicate":
                row = deepcopy(self.projection["records"][0])
                row["pair"]["pair_id"] = "another-id"
                self.projection["records"].append(row)
            else:
                self.projection["source_checkpoint_sha256"] = "b" * 64
            with self.subTest(kind=kind), self.assertRaises(PipelineError):
                self.expand()

    def test_reader_shortage_saves_report_only_no_projection_or_lock(self):
        self.boot_expansion(quotas={"validation": groups(3), "test": groups(3)})
        self.reader_fixture()
        before = (self.parent_path.read_bytes(), self.old_projection.read_bytes())
        with patch("core9.phase01.holdout_reader._source_projection", return_value=self.projection):
            result = prepare_holdout_expansion(self.project, execute=True)
        self.assertFalse(result["quota_feasible"])
        self.assertIsNone(result["lock_ref"])
        self.assertFalse((self.new_area / "projection.json").exists())
        self.assertFalse((self.new_area / "lock.json").exists())
        self.assertTrue((self.new_area / "eligibility.json").exists())
        self.assertEqual(before, (self.parent_path.read_bytes(), self.old_projection.read_bytes()))

    def test_reader_locks_new_session_replays_and_preserves_old_bytes(self):
        self.boot_expansion()
        self.reader_fixture()
        before = (self.parent_path.read_bytes(), self.old_projection.read_bytes())
        with patch("core9.phase01.holdout_reader._source_projection", return_value=self.projection):
            result = prepare_holdout_expansion(self.project, execute=True)
            self.assertEqual(prepare_holdout_expansion(self.project, execute=True), result)
        lock_path = Path(result["lock_ref"])
        lock = validate_holdout(checked_document(json.loads(lock_path.read_bytes())),
            HoldoutBinding(lock_path, result["binding"]["membership_sha256"], NORMALIZATION_VERSION))
        self.assertEqual(len(lock["validation"]), 2)
        self.assertEqual(len(lock["test"]), 2)
        self.assertEqual(before, (self.parent_path.read_bytes(), self.old_projection.read_bytes()))

    def test_guards_and_bad_parent_pin_stop_before_source_io(self):
        with patch("core9.phase01.holdout_reader._read_json", side_effect=AssertionError("No data I/O")):
            with self.assertRaises(PipelineError):
                prepare_holdout_expansion(ROOT)
            with self.assertRaises(PipelineError):
                prepare_holdout_expansion(ROOT, execute=True)
        self.boot_expansion()
        self.reader_fixture()
        self.plan["expansion"]["parent_lock_sha256"] = "0" * 64
        (self.project / "configs/phase01/holdout.json").write_bytes(canonical(self.plan))
        with patch("core9.phase01.holdout_reader._source_projection", side_effect=AssertionError("No source I/O")):
            with self.assertRaises(PipelineError):
                prepare_holdout_expansion(self.project, execute=True)
        self.assertFalse(self.new_area.exists())
