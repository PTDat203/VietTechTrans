"""Map nguồn thật đã duyệt nghĩa/group và quyền; không sinh cặp hoặc cấp quyền."""
from dataclasses import asdict
import re

from .accepted_source import clean_accepted_records
from .contracts import PairRecord, SourceLocator
from .source_po import validate_review_response
from .storage import PipelineError, canonical, checked_document, digest, exact_shape, text


def project_reviewed_public(candidates, review_batches, unit_rights, binding, *, purpose, references):
    """Thuần/in-memory; caller kiểm pin file nguồn/request/quyền trước I/O output.

    Quyền thiếu vẫn pending, không thành rejection chất lượng. Không lấy license
    package, nhãn nguồn hoặc quality_accept để tự điền quyền của từng unit.
    """
    exact_shape(binding, ("source_id", "project_ref", "snapshot_sha256", "review_sha256", "rights_sha256"), "public source binding")
    for name in ("source_id", "project_ref"):
        text(binding[name], name)
    text(purpose, "public source purpose")
    for name in ("snapshot_sha256", "review_sha256", "rights_sha256"):
        if not isinstance(binding[name], str) or not re.fullmatch("[0-9a-f]{64}", binding[name]):
            raise PipelineError("Invalid public source binding pin")
    if not isinstance(candidates, list) or not isinstance(unit_rights, dict):
        raise PipelineError("Invalid public candidates/unit rights")
    for index, row in enumerate(candidates):
        if (not isinstance(row, dict) or row.get("source_id") != binding["source_id"] or
                row.get("group") is not None or row.get("acceptance_status") != "unreviewed"):
            raise PipelineError("Public candidate identity/status changed")
    if any(type(i) is not int or i < 0 or i >= len(candidates) for i in unit_rights):
        raise PipelineError("Unit rights outside assigned source")
    decisions = {}
    for request, response in review_batches:
        validate_review_response(request, response)
        target = checked_document(request)
        if target["source_id"] != binding["source_id"]:
            raise PipelineError("Review from another source")
        for row in target["candidates"]:
            index = row["index"]
            if index >= len(candidates) or canonical(row) != canonical({"index": index, **candidates[index]}):
                raise PipelineError("Review target differs from original candidate/locator")
        for decision in response["decisions"]:
            if decision["index"] in decisions:
                raise PipelineError("Overlapping review ranges; do not count twice")
            decisions[decision["index"]] = decision
    records, evidence = [], {}
    counts = dict(candidates=len(candidates), reviewed=0, quality_accepted=0, quality_rejected=0,
                  unprocessed=0, rights_pending=0, accepted=0, eligible=0, normalized_pairs=0)
    for index, candidate in enumerate(candidates):
        decision = decisions.get(index)
        if decision is None or decision["decision"] == "pending":
            counts["unprocessed"] += 1
            continue
        counts["reviewed"] += 1
        if decision["decision"] == "reject":
            counts["quality_rejected"] += 1
            continue
        counts["quality_accepted"] += 1
        rights = unit_rights.get(index)
        if rights is None:
            counts["rights_pending"] += 1
            continue
        exact_shape(rights, ("permitted_uses", "development_use", "rights_evidence", "credit"), "unit rights")
        uses = rights["permitted_uses"]
        if (not isinstance(uses, list) or not uses or
                any(not isinstance(u, str) or not u.strip() for u in uses) or
                len(uses) != len(set(uses)) or set(uses) - {purpose, "validation", "test"} or
                type(rights["development_use"]) is not bool):
            raise PipelineError("Invalid explicit unit permission/development")
        text(rights["rights_evidence"], "unit rights evidence")
        text(rights["credit"], "unit credit")
        pair_id = f"real9-{binding['source_id']}-{index}"
        rights_ref = "rights:public:" + digest({"source_id": binding["source_id"], "evidence": rights["rights_evidence"]})
        credit_ref = "credit:" + pair_id
        evidence[rights_ref], evidence[credit_ref] = rights["rights_evidence"], rights["credit"]
        pair = PairRecord(pair_id, candidate["en"], candidate["vi"], decision["group"], "real", rights["development_use"], tuple(uses),
                          SourceLocator(binding["project_ref"], binding["source_id"], index, rights_ref, credit_ref),
                          candidate.get("context"))
        records.append({"status": "accepted", "pair": asdict(pair)})
    kept, audit = clean_accepted_records(records, references, groups=("it_communication", "it_technical"), normalize=True)
    counts["normalized_pairs"] = audit["after"]["normalized_pairs"]
    counts["accepted"] = len(kept)
    counts["eligible"] = sum(purpose in row["pair"]["permitted_uses"] and
        ("validation" in row["pair"]["permitted_uses"] or
         "test" in row["pair"]["permitted_uses"] and not row["pair"]["development_use"]) for row in kept)
    refs = {row["pair"]["source"][name] for row in kept for name in ("rights_evidence_ref", "attribution_ref")}
    projection = {"schema_version": 1, "source_project": binding["project_ref"],
                  "source_checkpoint_sha256": binding["snapshot_sha256"], "records": kept,
                  "evidence": {ref: evidence[ref] for ref in refs}}
    return projection, {**counts, "mechanical_exact": audit}
