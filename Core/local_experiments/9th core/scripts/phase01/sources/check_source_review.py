"""Kiểm một response theo đúng batch đã giao; chỉ đọc, không duyệt nghĩa/quyền."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from core9.phase01.source_po import validate_review_response
from core9.phase01.storage import PipelineError, checked_document, digest, integer, text, unique_object


SESSIONS = ("review-20261130-v2", "review-20261130-v3", "review-20261130-v4", "review-20261130-v5", "review-20261130-v6", "review-20261130-v7", "review-20261130-v8", "review-20261130-v9", "review-20261130-v10", "review-20261130-v11", "review-20261130-v12", "review-20261130-v13", "review-20261130-v14")


def check_review_range(inputs, source, start, end):
    text(source, "review source")
    integer(start, "review start")
    integer(end, "review end", minimum=start + 1)
    for excluded in inputs.get("excluded_targets", []):
        integer(excluded["start_index"], "excluded start")
        integer(excluded["end_index"], "excluded end", minimum=excluded["start_index"] + 1)
        if excluded["source_id"] == source and max(start, excluded["start_index"]) < min(end, excluded["end_index"]):
            raise PipelineError("Excluded failed target must remain unprocessed; no retry/rebatch")


def check_batch(name, *, session="review-20261130-v2"):
    if session not in SESSIONS:
        raise PipelineError("Review session ngoài phạm vi")
    base = ROOT / "data/sources" / session
    plan = checked_document(json.loads((base / "batches.json").read_text(encoding="utf-8"), object_pairs_hook=unique_object))
    targets = [b for b in plan["batches"] if b["request_ref"] == "requests/" + name]
    if Path(name).name != name or len(targets) != 1:
        raise PipelineError("Batch không thuộc phạm vi đã giao")
    target = targets[0]
    inputs = checked_document(json.loads((base / "inputs.json").read_text(encoding="utf-8"), object_pairs_hook=unique_object))
    if digest(inputs) != plan["inputs_sha256"]:
        raise PipelineError("Review inputs/plan binding changed")
    check_review_range(inputs, target["source_id"], target["start_index"], target["end_index"])
    request = json.loads((base / target["request_ref"]).read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    if digest(checked_document(request)) != target["request_sha256"]:
        raise PipelineError("Request khác pin, không repin")
    response = json.loads((base / target["response_ref"]).read_text(encoding="utf-8-sig"), object_pairs_hook=unique_object)
    return validate_review_response(request, response)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", required=True)
    parser.add_argument("--session", choices=SESSIONS, default=SESSIONS[0])
    args = parser.parse_args()
    print(json.dumps(check_batch(args.batch, session=args.session), ensure_ascii=False))
