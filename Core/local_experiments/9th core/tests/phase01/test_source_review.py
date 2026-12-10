"""Quyết định/ứng viên giả lập, không đọc nguồn thật hoặc gọi model."""
from copy import deepcopy

from .test_pipeline import FixtureCase
from core9.phase01.source_po import validate_review_response
from core9.phase01.storage import PipelineError, digest


class SourceReviewTests(FixtureCase):
    def request(self):
        request = {"source_id": "synthetic-po", "start_index": 4, "end_index": 7,
                   "candidates": [{"index": i, "source_id": "synthetic-po",
                       "en": f"SYNTHETIC EN {i}", "vi": f"GIẢ LẬP VI {i}",
                       "group": None, "acceptance_status": "unreviewed"} for i in range(4, 7)]}
        return {**request, "content_sha256": digest(request)}

    def response(self):
        return {"source_id": "synthetic-po", "start_index": 4, "end_index": 7,
                "decisions": [
                    {"index": 4, "decision": "accept", "group": "it_technical", "reason": "SYNTHETIC đủ nghĩa"},
                    {"index": 5, "decision": "reject", "group": None, "reason": "SYNTHETIC nhãn rời"},
                    {"index": 6, "decision": "pending", "group": None, "reason": "SYNTHETIC chưa rõ ngữ cảnh"}]}

    def test_pending_is_unprocessed_and_quality_accept_is_not_eligible(self):
        request, response = self.request(), self.response()
        original = deepcopy((request, response))
        counts = validate_review_response(request, response)
        self.assertEqual(counts, {"candidates": 3, "reviewed": 2, "quality_accepted": 1,
            "quality_rejected": 1, "unprocessed": 1,
            "quality_accepted_by_group": {"it_communication": 0, "it_technical": 1}})
        self.assertNotIn("eligible", counts)
        self.assertEqual((request, response), original)

    def test_source_range_count_and_index_must_match_assigned_request(self):
        variants = []
        for key, value in (("source_id", "other-source"), ("start_index", 0), ("end_index", 8)):
            value_response = self.response(); value_response[key] = value; variants.append(value_response)
        for indices in ([4, 4, 6], [5, 4, 6], [4, 5, 8], [4, 5, True]):
            value_response = self.response()
            for row, index in zip(value_response["decisions"], indices): row["index"] = index
            variants.append(value_response)
        value_response = self.response(); value_response["decisions"].pop(); variants.append(value_response)
        for response in variants:
            with self.subTest(response=response), self.assertRaises(PipelineError):
                validate_review_response(self.request(), response)

    def test_rejects_rewritten_text_unknown_fields_invalid_label_or_reason(self):
        for patch in ({"en": "SYNTHETIC rewritten"}, {"group": "general"},
                      {"group": None}, {"decision": "PASS"}, {"reason": " "}, {"group": []}):
            response = self.response(); response["decisions"][0].update(patch)
            with self.subTest(patch=patch), self.assertRaises(PipelineError):
                validate_review_response(self.request(), response)
        response = self.response(); response["decisions"][1]["group"] = "it_communication"
        with self.assertRaises(PipelineError): validate_review_response(self.request(), response)

    def test_changed_local_request_binding_stops_without_repin(self):
        for field, value in (("en", "SYNTHETIC changed"), ("index", 9), ("group", "it_technical")):
            request = self.request(); request["candidates"][0][field] = value
            with self.subTest(field=field), self.assertRaises(PipelineError):
                validate_review_response(request, self.response())

    def test_bad_request_identity_status_and_count_stop(self):
        for field, value in (("index", True), ("source_id", "other"),
                             ("acceptance_status", "accepted"), ("group", "general")):
            request = self.request(); request["candidates"][0][field] = value
            request.pop("content_sha256"); request["content_sha256"] = digest(request)
            with self.subTest(field=field), self.assertRaises(PipelineError):
                validate_review_response(request, self.response())
        request = self.request(); request["candidates"].pop(); request.pop("content_sha256")
        request["content_sha256"] = digest(request)
        with self.assertRaises(PipelineError): validate_review_response(request, self.response())
