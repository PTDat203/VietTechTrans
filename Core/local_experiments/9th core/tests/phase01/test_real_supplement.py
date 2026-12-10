"""Chỉ fixture viết tay; không gọi runner nhập nguồn hoặc đọc dữ liệu thật."""

from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from .test_pipeline import FixtureCase, ROOT, groups, source_pair

sys.path.insert(0, str(ROOT / "scripts/phase01/sources"))
from import_git_communication import clean_records, eligible_counts, run
from core9.phase01.storage import PipelineError


class RealSupplementTests(FixtureCase):
    def test_cleaning_reuses_exact_pair_and_keeps_real_provenance(self):
        existing = source_pair("existing", group="it_technical")
        duplicate = source_pair("existing", group="it_communication")
        new = source_pair("new", group="it_communication", development=True)
        new["pair"]["context"] = "Ngữ cảnh GIẢ LẬP giữ nguyên"
        bare = source_pair("bare", group="it_communication")
        bare["pair"].update(en="https://example.org/a", vi="https://example.org/a")
        contextual = source_pair("contextual", group="it_communication")
        contextual["pair"].update(en="See https://example.org/a", vi="Xem https://example.org/a")
        mechanical = source_pair("control", group="it_communication")
        mechanical["pair"]["en"] += "\x00"
        one_side = deepcopy(duplicate)
        one_side["pair"]["vi"] = "GIẢ LẬP khác vế VI"
        rows = [duplicate, new, deepcopy(new), bare, contextual, mechanical, one_side]
        before = deepcopy(rows)
        kept, audit = clean_records(rows, [existing])
        self.assertEqual(rows, before)
        self.assertEqual(audit["before"]["received_pairs"], 7)
        self.assertEqual(audit["after"], {"input_pairs": 7, "kept": 3, "accounted_pairs": 7,
            "removed": {"mechanical": 1, "duplicate_reference": 1, "duplicate_import": 1, "bare_url_email": 1}})
        self.assertEqual([r["pair"]["pair_id"] for r in kept],
                         [r["pair"]["pair_id"] for r in (new, contextual, one_side)])
        for actual, original in zip(kept, (new, contextual, one_side)):
            for key in ("en", "vi", "group", "source", "data_type", "development_use"):
                self.assertEqual(actual["pair"][key], original["pair"][key])
            self.assertEqual(list(actual["pair"]["permitted_uses"]), original["pair"]["permitted_uses"])
            self.assertEqual(actual["pair"]["context"], original["pair"].get("context"))
        self.assertTrue(kept[0]["pair"]["development_use"])
        self.assertTrue(all(r["pair"]["data_type"] == "real" for r in kept))

    def test_wrong_type_group_or_ambiguous_reference_stops(self):
        for row in (source_pair("ai", group="it_communication", data_type="ai"), source_pair("wrong-group")):
            with self.assertRaises(PipelineError):
                clean_records([row], [])
        reference = source_pair("alias")
        with self.assertRaises(PipelineError):
            clean_records([], [reference, deepcopy(reference)])

    def test_counts_disjoint_and_development_without_sampling(self):
        rows = [source_pair("development", group="it_communication", development=True),
                source_pair("test-only", group="it_communication", uses=("research", "test")),
                source_pair("shared", group="it_communication")]
        targets = {"validation": groups(0, 2), "test": groups(0, 2)}
        before = deepcopy(rows)
        result = eligible_counts(rows, "research", targets)["it_communication"]
        self.assertEqual(result, {"validation": {"quota": 2, "eligible": 2, "missing": 0},
            "test": {"quota": 2, "eligible": 2, "missing": 0}, "shared": 1, "missing_disjoint": 1})
        self.assertEqual(rows, before)

    def test_execute_required_before_io(self):
        with patch.object(Path, "read_text", side_effect=AssertionError("No I/O")), patch.object(Path, "read_bytes", side_effect=AssertionError("No I/O")):
            with self.assertRaises(PipelineError):
                run()


if __name__ == "__main__":
    unittest.main()
