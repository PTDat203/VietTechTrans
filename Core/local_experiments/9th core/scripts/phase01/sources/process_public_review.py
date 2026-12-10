"""Ghi clean nguồn thật từ các quyết định đã kiểm; không chọn holdout hoặc sinh train."""
import argparse
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import sys
import tarfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from core9.phase01.configuration import load_scaffold
from core9.phase01.holdout import _accepted_source, record_from_dict
from core9.phase01.holdout_reader import _safe_path
from core9.phase01.public_source import project_reviewed_public
from core9.phase01.storage import PipelineError, atomic_document, canonical, checked_document, digest, exclusive_writer, unique_object
from check_source_review import SESSIONS, check_review_range

AREA = "data/sources/review-20261130-v2"
GNOME = "gnome-user-docs-43-vi-s01"
DEBIAN = "debian-installation-guide-20250803-deb13u1-vi-s01"
WGET = "gnu-wget-1-25-0-vi-s01"
COREUTILS = "gnu-coreutils-8-30-vi-s01"
TAR = "gnu-tar-1-35-vi-s01"
PARTED = "gnu-parted-3-6-vi-s01"
MAKE = "gnu-make-4-4-1-vi-s01"
BASH = "gnu-bash-5-2-vi-s01"
FINDUTILS = "gnu-findutils-4-9-0-vi-s01"
GREP = "gnu-grep-3-11-vi-s01"
DIFFUTILS = "gnu-diffutils-3-10-vi-s01"
GLIB = "glib-2-74-6-vi-s01"
GETTEXT = "gnu-gettext-tools-0-22-5-vi-s01"
EDS = "evolution-data-server-3-46-4-vi-s01"
RIGHTS_RESPONSES = {"rights-final-response.json": None,
                   "rights-supplement-response.json": COREUTILS,
                   "eds-additional-rights-response.json": EDS}


def read(path, *, checked=True):
    value = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_object)
    return checked_document(value) if checked else value


def merge_local_accepted(base, value):
    """Giữ full credit của projection cha nếu import cũ chỉ mang header gốc."""
    if (value["source_project"] != base["source_project"] or
            value["source_checkpoint_sha256"] != base["source_checkpoint_sha256"]):
        raise PipelineError("Accepted local khác project/checkpoint cha")
    result = {**base, "evidence": dict(base["evidence"])}
    by_id = {r["pair"]["pair_id"]: r for r in base["records"]}
    all_known = bool(value["records"]) and all(r["pair"]["pair_id"] in by_id for r in value["records"])
    for row in value["records"]:
        identity = row["pair"]["pair_id"]
        if identity in by_id and canonical(by_id[identity]) != canonical(row):
            raise PipelineError("Alias accepted local thay provenance/quyền")
        by_id[identity] = row
    for key, evidence in value["evidence"].items():
        previous = base["evidence"].get(key)
        if previous is not None and previous != evidence:
            try:
                expanded = json.loads(previous, object_pairs_hook=unique_object)
            except ValueError:
                expanded = None
            # Projection Git đã khóa có full COPYING/README/binding, còn
            # clean nhập trước đó chỉ có đúng copyright_header ấy. Không
            # ghi đè/thu gọn evidence cha, không hợp nhất quyền của alias.
            if (all_known and isinstance(expanded, dict) and
                    set(expanded) == {"COPYING", "README.upstream.md", "copyright_header", "download_metadata", "supplement_bindings"} and
                    expanded["copyright_header"] == evidence):
                continue
            raise PipelineError("Evidence local xung đột")
        result["evidence"][key] = evidence
    result["records"] = list(by_id.values())
    return result


def local_base(config):
    """Chỉ đọc projection/clean đã giữ ở9th, không đọc lại checkpoint8th."""
    base = read(ROOT / "data/holdout/projection.json")
    for source in config.holdout["supplements"]:
        documents = {}
        for ref, pin in (("clean_ref", "clean_sha256"), ("scope_ref", "scope_sha256"), ("credit_ref", "credit_sha256")):
            value = read(_safe_path(ROOT, source[ref], prefix="data/sources"))
            if digest(value) != source[pin]:
                raise PipelineError("Nguồn accepted local khác pin")
            documents[ref] = value
        clean, credit = documents["clean_ref"], documents["credit_ref"]
        credit_ref = "core9-source-credit:" + source["source_id"]
        if credit_ref in clean["evidence"]:
            if (credit["source_id"] != source["source_id"] or
                    clean["evidence"][credit_ref] != canonical(credit).decode("utf-8")):
                raise PipelineError("Full source credit khác tài liệu đã pin")
            evidence = dict(clean["evidence"])
            full_credit = {**credit, "supplement_bindings": source}
            for row in clean["records"]:
                pair = row["pair"]
                attribution = pair["source"]["attribution_ref"]
                if pair["source"]["source_ref"] != source["source_id"] or not attribution:
                    raise PipelineError("Source/attribution của accepted supplement sai")
                if attribution != credit_ref:
                    evidence[attribution] = canonical({"attribution": clean["evidence"][attribution],
                        "source_credit": full_credit}).decode("utf-8")
            clean = {**clean, "evidence": evidence}
        base = merge_local_accepted(base, clean)
    _accepted_source({**base, "content_sha256": digest(base)})
    return base


def source_rights(source, candidates, meta, credit, base, purpose, *, response_name="rights-final-response.json"):
    """Map bằng chứng đúng unit; thiếu bằng chứng giữ pending, I/O lỗi phải dừng."""
    response_path = rights_response_path(source, base, response_name)
    directory = response_path.parent
    response = read(response_path, checked=False)
    matching = [r for r in response["sources"] if r["source_id"] == source]
    if len(matching) != 1:
        raise PipelineError("Rights response khác source target")
    common = {"source_id": source, "snapshot_sha256": digest(meta), "purpose": purpose,
              "scope": "internal evaluation only; keep original licenses; no public distribution authorization inferred",
              "development_use_basis": "New source used for eligibility review only, not project training/tuning or synthetic fixtures."}
    by_index = {}
    if source == EDS and response_name == "eds-additional-rights-response.json":
        rights, basis = application_rights(candidates, meta, credit, matching[0], directory, purpose)
        return rights, {**common, **basis}
    if source in (WGET, COREUTILS, TAR, PARTED, MAKE, BASH, FINDUTILS, GREP, DIFFUTILS, GLIB, GETTEXT):
        additional = None
        if response_name == "rights-supplement-response.json":
            request = read(base / "rights-supplement-request.json")
            additional = read(base / "rights/coreutils-src-test-header.json")
            if (request["source_id"] != source or request["snapshot_sha256"] != digest(meta) or
                    request["credit_sha256"] != digest(credit) or request["purpose"] != purpose or
                    request["additional_unit_header_ref"] != (base / "rights/coreutils-src-test-header.json").relative_to(ROOT).as_posix() or
                    request["additional_unit_header_sha256"] != digest(additional) or
                    request["previous_rights_response_bytes_sha256"] != hashlib.sha256((base / "rights-final-response.json").read_bytes()).hexdigest()):
                raise PipelineError("Additional rights evidence khác target đã pin")
        return gnu_rights(source, candidates, meta, credit, matching[0], purpose, additional_header=additional), {**common, "scope_decision": matching[0], **({"additional_unit_header_sha256": digest(additional)} if additional else {})}
    if source == GNOME:
        scope = read(base / "gnome-use-scope-response.json", checked=False)
        if scope["source_id"] != source or scope["unit_rights_status"] != "supported_for_stated_scope_per_unit":
            return {}, {"scope": scope}
        common.update(scope_decision=scope, english_license=read(base / "rights/gnome/cc-by-sa-3.0.json"),
                      vietnamese_license=read(base / "rights/gnome/cc-by-3.0.json"), po_header=credit["po_header"])
        grant = canonical(common).decode("utf-8")
        for index, row in enumerate(candidates):
            pages, supported = {}, bool(row["references"])
            for reference in row["references"]:
                page = reference.split(":", 1)[0]
                if not page.startswith("C/") or PurePosixPath(page).suffix != ".page" or len(PurePosixPath(page).parts) != 2:
                    supported = False; break
                name = PurePosixPath(page).stem + ".json"
                header = read(base / "rights/gnome" / name)
                url = f"https://raw.githubusercontent.com/GNOME/gnome-user-docs/{meta['commit']}/gnome-help/{page}"
                if (header["source_id"] != source or header["commit"] != meta["commit"] or
                        header["page"] != page or header["url"] != url):
                    raise PipelineError("Header khác unit/snapshot")
                if header["status"] == "not_found_at_snapshot":
                    supported = False; break
                if header["status"] != "header_available":
                    raise PipelineError("Unknown header state")
                nodes = [ET.fromstring(v) for v in header["metadata_xml"]]
                legal = any(n.tag.rsplit("}", 1)[-1] == "include" and n.get("href") == "legal.xml" for n in nodes)
                names = [n for credit_node in nodes if credit_node.tag.rsplit("}", 1)[-1] == "credit"
                         for n in credit_node.iter() if n.tag.rsplit("}", 1)[-1] == "name" and "".join(n.itertext()).strip()]
                if not legal or not names:
                    supported = False; break
                title = read(base / "rights/gnome-titles" / name)
                if (title["source_id"] != source or title["page"] != page or title["commit"] != meta["commit"] or
                        title["url"] != url or title["header_document_sha256"] != digest(header) or not title["work_title"].strip()):
                    raise PipelineError("Title/credit khác header binding")
                pages[page] = {"header": header, "title": title}
            if supported:
                notice = {"source_id": source, "candidate_index": index,
                    "po_locator": {k: row[k] for k in ("entry_ordinal", "po_line", "references", "comments", "context")},
                    "po_header": credit["po_header"], "page_credits": pages}
                by_index[index] = {"permitted_uses": [purpose, "validation", "test"], "development_use": False,
                    "rights_evidence": grant, "credit": canonical(notice).decode("utf-8")}
    elif source == DEBIAN and matching[0]["unit_rights_status"] == "supported_by_local_evidence":
        original = ROOT / "data/sources" / source / "original"
        common.update(scope_decision=matching[0], manual_grant=read(base / "rights" / source / "manual-license.json"),
                      copyright=credit["copyright"], full_gpl_po=(original / "po/vi/gpl.po").read_text(encoding="utf-8"))
        grant = canonical(common).decode("utf-8")
        for index, row in enumerate(candidates):
            header = credit["headers"][row["po_path"]]
            notice = {"source_id": source, "candidate_index": index, "po_path": row["po_path"],
                "po_header": header, "locator": {k: row[k] for k in ("entry_ordinal", "po_line", "references", "comments", "context")}}
            by_index[index] = {"permitted_uses": [purpose, "validation", "test"], "development_use": False,
                "rights_evidence": grant, "credit": canonical(notice).decode("utf-8")}
    return by_index, common


def check_rights_response(source, name):
    if name not in RIGHTS_RESPONSES or RIGHTS_RESPONSES[name] not in (None, source):
        raise PipelineError("Rights response ngoài target nguồn được giao")


def rights_response_path(source, base, name):
    check_rights_response(source, name)
    directory = ROOT / "data/sources/review-20261130-v3/rights" if name == "eds-additional-rights-response.json" else base
    return directory / name


def application_rights(candidates, meta, credit, decision, base, purpose):
    """EDS: chỉ scope request đã pin và parent unit được chứng minh chính xác."""
    if decision["unit_rights_status"] != "supported_for_stated_scope_per_unit":
        return {}, {"scope_decision": decision}
    request = read(base / "eds-additional-rights-request.json")
    proof_path = _safe_path(ROOT, request["unit_proofs_ref"], prefix="data/sources/review-20261130-v3/rights/" + EDS)
    policy_path = _safe_path(ROOT, request["policy_ref"], prefix="data/sources/review-20261130-v3/rights")
    proof, policy = read(proof_path), read(policy_path)
    expected = {"source_id": EDS, "snapshot_sha256": digest(meta), "credit_sha256": digest(credit),
                "purpose": purpose, "unit_proofs_sha256": digest(proof), "policy_sha256": digest(policy)}
    if any(request[k] != v or decision[k] != v for k, v in expected.items()):
        raise PipelineError("EDS rights khác request/snapshot/proof/policy được giao")
    original = ROOT / "data/sources" / EDS
    verify_originals(original, meta)
    candidate_raw = (original / "candidates.jsonl").read_bytes()
    archive_raw = (proof_path.parent / "source-snapshot.tar.gz").read_bytes()
    receipt = read(proof_path.parent / "download.json")
    if (proof["commit"] != meta["commit"] or receipt["commit"] != meta["commit"] or receipt["source_id"] != EDS or
            receipt["bytes"] != len(archive_raw) or receipt["url"] != "https://codeload.github.com/GNOME/evolution-data-server/tar.gz/" + meta["commit"] or
            hashlib.sha256(archive_raw).hexdigest() != proof["archive_sha256"] or receipt["sha256"] != proof["archive_sha256"]):
        raise PipelineError("EDS parent archive khác commit/pin")
    from collect_rights_headers import application_unit_proofs
    rebuilt = application_unit_proofs(candidates, archive_raw, source_id=EDS, commit=meta["commit"])
    rebuilt.update(candidate_bytes_sha256=hashlib.sha256(candidate_raw).hexdigest(), snapshot_sha256=digest(meta))
    if digest(rebuilt) != digest(proof):
        raise PipelineError("EDS parent proof khác source bytes; không sửa hoặc repin")
    policy_raw_path = _safe_path(ROOT, Path(policy["document_ref"]).as_posix(), prefix="data/sources/review-20261130-v3/rights")
    policy_raw = policy_raw_path.read_bytes()
    if len(policy_raw) != policy["bytes"] or hashlib.sha256(policy_raw).hexdigest() != policy["sha256"]:
        raise PipelineError("GNOME translation policy khác pin")
    indices = request["candidate_scope_indices"]
    expected_indices = {int(i) for i, p in proof["candidate_unit_proofs"].items() if p["status"] == "exact_parent_unit_found"}
    if (not isinstance(indices, list) or any(type(i) is not int for i in indices) or
            len(indices) != len(set(indices)) or set(indices) != expected_indices):
        raise PipelineError("EDS rights scope khác target local")
    bad_advisory_ref = "data/sources/" + EDS + "/original/source-headers.json"
    resolution = {"unit_proofs_ref": request["unit_proofs_ref"], "policy_ref": request["policy_ref"],
                  "basis": "Read only request-assigned refs and hashes; response evidence_refs are advisory text, never I/O targets."}
    if any(bad_advisory_ref in r for r in decision.get("evidence_refs", [])):
        resolution["unused_advisory_reference_mismatch"] = {"reported": bad_advisory_ref,
            "actual_header_location": request["unit_proofs_ref"] + "#/units", "used_for_binding": False}
    basis = {"scope_decision": decision, "request_sha256": digest(request), "proof_sha256": digest(proof),
             "policy_sha256": digest(policy), "evidence_resolution": resolution}
    grant = canonical({**basis, "source_id": EDS, "snapshot_sha256": digest(meta), "purpose": purpose,
        "scope": "Only the request-assigned exact parent units for internal evaluation; no public release permission inferred",
        "translation_policy": policy_raw.decode("utf-8"), "original_license": credit["license"], "po_header": credit["po_header"]}).decode("utf-8")
    result = {}
    for index in sorted(indices):
        row, item = candidates[index], proof["candidate_unit_proofs"][str(index)]
        if item["candidate_en_sha256"] != hashlib.sha256(row["en"].encode("utf-8")).hexdigest():
            raise PipelineError("EDS unit proof khác candidate target")
        units = {}
        for ref in row["references"]:
            paths = item["references"][ref]["exact_en_matching_paths"]
            if len(paths) != 1:
                raise PipelineError("EDS rights dùng mapping không chính xác")
            unit = proof["units"][paths[0]]
            comment = " ".join(re.sub(r"(?m)^[ \t]*\*[ \t]?", "", unit.get("copyright_header", "")).split())
            if unit["status"] != "unit_available" or not any(s in comment for s in ("GNU Lesser General Public License", "GNU Library General Public License")):
                break  # Chưa có grant được scope hỗ trợ; giữ pending, không tự cấp.
            units[paths[0]] = unit
        else:
            if units:
                notice = {"source_id": EDS, "commit": meta["commit"], "candidate_index": index,
                    "po_header": credit["po_header"], "parent_units": units,
                    "locator": {k: row[k] for k in ("entry_ordinal", "po_line", "references", "comments", "context")}}
                result[index] = {"permitted_uses": [purpose, "validation", "test"], "development_use": False,
                    "rights_evidence": grant, "credit": canonical(notice).decode("utf-8")}
    return result, basis


def verify_originals(directory, metadata):
    """Chỉ đọc đúng danh sách artifact đã pin; không quét nguồn/workspace."""
    for name, pin in metadata["files"].items():
        path = _safe_path(directory, "original/" + name, prefix="original")
        raw = path.read_bytes()
        if len(raw) != pin["bytes"] or hashlib.sha256(raw).hexdigest() != pin["sha256"]:
            raise PipelineError("Original khác snapshot đã pin; không repin")


def gnu_rights(source, candidates, meta, credit, decision, purpose, *, additional_header=None):
    """Quyền từng unit từ grant PO, bản release khớp cặp và header GPL3+."""
    if source not in (WGET, COREUTILS, TAR, PARTED, MAKE, BASH, FINDUTILS, GREP, DIFFUTILS, GLIB, GETTEXT):
        raise PipelineError("GNU rights ngoài source được giao")
    if decision["unit_rights_status"] != "supported_for_stated_scope_per_unit":
        return {}
    if (decision["snapshot_sha256"] != digest(meta) or decision["credit_sha256"] != digest(credit) or
            decision["purpose"] != purpose):
        raise PipelineError("Wget rights decision khác snapshot/credit/purpose đã giao")
    directory = ROOT / "data/sources" / source
    verify_originals(directory, meta)
    headers = read(directory / "original/source-headers.json", checked=False)
    if headers["source_id"] != source:
        raise PipelineError("Wget unit headers khác source")
    if additional_header is not None:
        item = additional_header
        previous = headers["units"].get("src/test.c")
        if (source != COREUTILS or item["source_id"] != source or item["snapshot_sha256"] != digest(meta) or
                item["unit_path"] != "src/test.c" or previous is None or
                item["archive_sha256"] != meta["files"]["coreutils-8.30.tar.xz"]["sha256"] or
                item["previous_header_document_sha256"] != hashlib.sha256((directory / "original/source-headers.json").read_bytes()).hexdigest() or
                item["archive_member_sha256"] != previous["archive_member_sha256"] or
                not item["copyright_header"].startswith(previous["copyright_header"].rstrip())):
            raise PipelineError("Additional header khác đúng unit/snapshot; không thay metadata cũ")
        with tarfile.open(directory / "original/coreutils-8.30.tar.xz", mode="r:xz") as archive:
            member = archive.getmember("coreutils-8.30/src/test.c")
            if not member.isfile() or member.size > 2_000_000:
                raise PipelineError("Additional copyright unit không đọc an toàn được")
            raw = archive.extractfile(member).read()
        actual_header = re.match(br"\s*(?:/\*.*?\*/\s*)*", raw, re.S).group().decode("utf-8")
        if hashlib.sha256(raw).hexdigest() != item["archive_member_sha256"] or actual_header != item["copyright_header"]:
            raise PipelineError("Additional notice khác chính nội dung unit đã pin")
        headers["units"]["src/test.c"] = {**previous, "copyright_header": item["copyright_header"]}
    package = {WGET: "wget", COREUTILS: "coreutils", TAR: "tar", PARTED: "parted", MAKE: "make", BASH: "bash", FINDUTILS: "findutils", GREP: "grep", DIFFUTILS: "diffutils", GLIB: "glib", GETTEXT: "gettext"}[source]
    if not any(f"same license as the {package} package" in c for c in credit["po_header"]["comments"]):
        raise PipelineError("PO thiếu grant theo package đã dùng làm căn cứ")
    evidence = canonical({"source_id": source, "snapshot_sha256": digest(meta), "decision": decision,
        "purpose": purpose, "scope": "internal evaluation only; no public release authorization inferred",
        "po_header": credit["po_header"], "full_license": credit["license"],
        "readme": credit["package_readme"], "authors": credit["package_authors"],
        "package_po_comparison": meta["package_po_comparison"],
        **({"additional_unit_header": additional_header} if additional_header is not None else {})}).decode("utf-8")
    result = {}
    for index, row in enumerate(candidates):
        units = {}
        for locator in row["references"]:
            name = locator.split(":", 1)[0]
            unit = headers["units"].get(name)
            if unit is None:
                break
            grant = " ".join(unit["copyright_header"].split())
            supported = ("SPDX-License-Identifier: LGPL-2.1-or-later" in grant if source == GLIB else
                         all(s in grant for s in ("GNU General Public License", "either version 3", "any later version")))
            if not supported:
                break
            units[name] = unit
        else:
            if units:
                notice = {"source_id": source, "candidate_index": index, "work_title": meta["package"] + " " + meta["version"],
                    "po_header": credit["po_header"], "unit_headers": units,
                    "locator": {k: row[k] for k in ("entry_ordinal", "po_line", "references", "comments", "context")}}
                result[index] = {"permitted_uses": [purpose, "validation", "test"], "development_use": False,
                    "rights_evidence": evidence, "credit": canonical(notice).decode("utf-8")}
    return result


def public_reference(ref, *, source, expected_metadata):
    prefixes = ["data/sources/" + s + "/processed" for s in SESSIONS]
    prefix = next((p for p in prefixes if ref.startswith(p + "/")), None)
    if prefix is None:
        raise PipelineError("Reference ngoài phiên nguồn được giao")
    path = _safe_path(ROOT, ref, prefix=prefix)
    if path.name != "clean.json":
        raise PipelineError("Reference phải là clean kèm audit của nguồn đã xử lý")
    value, audit = read(path), read(path.with_name("audit.json"))
    binding = audit["binding"]
    identity = binding["source_id"]
    if (identity == source or identity not in expected_metadata or digest(value) != audit["clean_sha256"] or
            binding["project_ref"] != str(ROOT) or value["source_project"] != str(ROOT) or
            value["source_checkpoint_sha256"] != binding["snapshot_sha256"] or
            binding["snapshot_sha256"] != expected_metadata[identity]["metadata_sha256"]):
        raise PipelineError("Reference source/project/snapshot/audit khác phạm vi")
    for row in value["records"]:
        pair = record_from_dict(row["pair"])
        if (row["status"] != "accepted" or pair.data_type != "real" or pair.source.project_ref != str(ROOT) or
                pair.source.source_ref != identity or pair.group not in ("it_communication", "it_technical")):
            raise PipelineError("Reference không phải nguồn real đã duyệt đúng project")
    return value["records"], {"source_id": identity, "clean_sha256": digest(value), "audit_sha256": digest(audit)}


def reference_metadata(inputs, refs):
    """Tham chiếu nguồn thu thập sau qua scope local được caller giao rõ.

    Chỉ bổ sung metadata để so exact; không đổi scope nguồn đang xử lý, không
    nhập thêm record hoặc hợp nhất quyền. Không sửa input lịch sử để repin.
    """
    expected, pins = dict(inputs["candidate_sources"]), {}
    allowed = {"data/sources/" + session + "/inputs.json" for session in SESSIONS}
    for ref in refs:
        if ref not in allowed or ref in pins:
            raise PipelineError("Reference scope ngoài phiên chỉ định hoặc bị lặp")
        path = ROOT / ref
        scope, plan = read(path), read(path.with_name("batches.json"))
        if plan["inputs_sha256"] != digest(scope) or not isinstance(scope["candidate_sources"], dict):
            raise PipelineError("Reference scope/plan khác pin")
        for identity, metadata in scope["candidate_sources"].items():
            previous = expected.get(identity)
            fields = ("metadata_sha256", "credit_sha256", "candidate_bytes_sha256")
            if any(k not in metadata or previous is not None and previous.get(k) != metadata[k] for k in fields):
                raise PipelineError("Reference scope thay snapshot/credit/candidates đã biết")
            expected[identity] = metadata
        pins[ref] = digest(scope)
    return expected, pins


def inherited_reviews(inputs, source, limit):
    """Chỉ dùng lại verdict đã pin; không giao lại target cũ hoặc cứu batch lỗi."""
    batches, pins = [], {}
    for target in inputs.get("inherited_reviews", []):
        if target["source_id"] != source or target["end_index"] > limit:
            continue
        check_review_range(inputs, source, target["start_index"], target["end_index"])
        request_path = _safe_path(ROOT, target["request_ref"], prefix=AREA + "/requests")
        response_path = _safe_path(ROOT, target["response_ref"], prefix=AREA + "/decisions")
        request = read(request_path, checked=False)
        raw = response_path.read_bytes()
        if (digest(checked_document(request)) != target["request_sha256"] or
                hashlib.sha256(raw).hexdigest() != target["response_bytes_sha256"]):
            raise PipelineError("Inherited review binding changed; no repin")
        batches.append((request, json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_object)))
        pins[target["response_ref"]] = {"request_sha256": target["request_sha256"],
                                        "response_bytes_sha256": target["response_bytes_sha256"]}
    return batches, pins


def run(source, output, *, execute=False, end_index=None, reference_clean_refs=(), session="review-20261130-v2", rights_response_name="rights-final-response.json", reference_input_refs=()):
    if execute is not True:
        raise PipelineError("Chưa giao xử lý nguồn; chưa I/O")
    if source not in (GNOME, DEBIAN, WGET, COREUTILS, TAR, PARTED, MAKE, BASH, FINDUTILS, GREP, DIFFUTILS, GLIB, GETTEXT, "evolution-3-46-4-vi-s01", EDS):
        raise PipelineError("Source ngoài phạm vi được giao")
    check_rights_response(source, rights_response_name)
    if session not in SESSIONS:
        raise PipelineError("Review session ngoài phạm vi")
    area = "data/sources/" + session
    destination = _safe_path(ROOT, output, prefix=area + "/processed")
    config = load_scaffold(ROOT)
    base = ROOT / area
    inputs, plan = read(base / "inputs.json"), read(base / "batches.json")
    if plan["inputs_sha256"] != digest(inputs):
        raise PipelineError("Review plan binding changed")
    preflight = read(ROOT / inputs["preflight_ref"])
    if digest(preflight) != inputs["preflight_sha256"]:
        raise PipelineError("Preflight binding changed")
    for ref, pin in inputs.get("preserved_previous_files", {}).items():
        path = _safe_path(ROOT, ref, prefix=AREA)
        if hashlib.sha256(path.read_bytes()).hexdigest() != pin:
            raise PipelineError("Previous review file changed; no reset/repin")
    for ref, pin in preflight["inputs_preserved_byte_sha256"].items():
        if hashlib.sha256((ROOT / ref).read_bytes()).hexdigest() != pin:
            raise PipelineError("Protected local input changed; no repin: " + ref)
    directory = ROOT / "data/sources" / source
    meta, credit = read(directory / "download-metadata.json"), read(directory / "credit.json")
    expected = inputs["candidate_sources"][source]
    if (meta["source_id"] != source or credit["source_id"] != source or
            digest(meta) != expected["metadata_sha256"] or digest(credit) != expected["credit_sha256"]):
        raise PipelineError("Source/credit khác target metadata đã pin")
    if source in (WGET, COREUTILS, TAR, PARTED, MAKE, BASH, FINDUTILS, GREP, DIFFUTILS, GLIB, GETTEXT):
        verify_originals(directory, meta)
    candidate_raw = (directory / "candidates.jsonl").read_bytes()
    if hashlib.sha256(candidate_raw).hexdigest() != inputs["candidate_sources"][source]["candidate_bytes_sha256"]:
        raise PipelineError("Candidate bytes differ from target")
    candidates = [json.loads(line, object_pairs_hook=unique_object) for line in candidate_raw.decode("utf-8").splitlines()]
    limit = len(candidates) if end_index is None else end_index
    if type(limit) is not int or not 0 < limit <= len(candidates):
        raise PipelineError("Invalid explicit source review boundary")
    batches, review_pins = inherited_reviews(inputs, source, limit)
    for target in plan["batches"]:
        if target["source_id"] != source or target["end_index"] > limit:
            continue
        check_review_range(inputs, source, target["start_index"], target["end_index"])
        response_ref = base / target["response_ref"]
        if not response_ref.exists():
            continue
        request = read(base / target["request_ref"], checked=False)
        if digest(checked_document(request)) != target["request_sha256"]:
            raise PipelineError("Assigned review request changed")
        response_raw = response_ref.read_bytes()
        note_ref = base / "errors" / Path(target["response_ref"]).name
        if note_ref.exists():
            note = read(note_ref)
            if note["request_sha256"] != target["request_sha256"] or note["response_bytes_sha256"] != hashlib.sha256(response_raw).hexdigest():
                raise PipelineError("Discarded review binding changed")
            continue  # Không cứu partial decisions; toàn target vẫn unprocessed.
        response = json.loads(response_raw.decode("utf-8-sig"), object_pairs_hook=unique_object)
        batches.append((request, response))
        review_pins[target["response_ref"]] = {"request_sha256": target["request_sha256"],
                                               "response_bytes_sha256": hashlib.sha256(response_raw).hexdigest()}
    rights_ref = inputs.get("rights_ref", area)
    if rights_ref not in (AREA, area):
        raise PipelineError("Rights evidence ngoài phiên đã giao")
    rights, rights_basis = source_rights(source, candidates, meta, credit, ROOT / rights_ref, config.holdout["purpose"], response_name=rights_response_name)
    snapshot = {"end_index": limit, "responses": review_pins, "runtime": inputs["runtime"]}
    binding = {"source_id": source, "project_ref": str(ROOT), "snapshot_sha256": digest(meta),
               "review_sha256": digest(snapshot),
               "rights_sha256": digest({"basis": rights_basis, "units": {i: digest(r) for i, r in rights.items()}})}
    old = local_base(config)
    references = list(old["records"])
    expected_references, reference_input_pins = reference_metadata(inputs, reference_input_refs)
    reference_bindings, reference_sources = {}, set()
    for ref in reference_clean_refs:
        rows, pins = public_reference(ref, source=source, expected_metadata=expected_references)
        if pins["source_id"] in reference_sources:
            raise PipelineError("Không đọc hai phiên của cùng nguồn tham chiếu")
        reference_sources.add(pins["source_id"])
        reference_bindings[ref] = pins
        references.extend(rows)
    projection, report = project_reviewed_public(candidates, batches, rights, binding,
        purpose=config.holdout["purpose"], references=references)
    additional_audit = {}
    if rights_response_name != "rights-final-response.json":
        response_path = rights_response_path(source, ROOT / rights_ref, rights_response_name)
        additional_audit = {"rights_response_ref": response_path.relative_to(ROOT).as_posix(),
                            "rights_response_bytes_sha256": hashlib.sha256(response_path.read_bytes()).hexdigest()}
        if "evidence_resolution" in rights_basis:
            additional_audit["rights_review_notes"] = rights_basis["evidence_resolution"]
    destination.mkdir(parents=True, exist_ok=True)
    with exclusive_writer(destination / ".writer"):
        atomic_document(destination / "clean.json", projection, immutable=True)
        atomic_document(destination / "audit.json", {"binding": binding, "purpose": config.holdout["purpose"],
            "review_scope": snapshot, "counts": report, "clean_sha256": digest(projection),
            "official_train_changed": False, "holdout_selected": False,
            **({"reference_bindings": reference_bindings} if reference_bindings else {}),
            **({"reference_input_bindings": reference_input_pins} if reference_input_pins else {}), **additional_audit}, immutable=True)
    return {"output": str(destination), "counts": report, "binding": binding}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--end-index", type=int)
    parser.add_argument("--reference-clean", action="append", default=[])
    parser.add_argument("--reference-inputs", action="append", default=[])
    parser.add_argument("--session", choices=SESSIONS, default=SESSIONS[0])
    parser.add_argument("--rights-response", choices=tuple(RIGHTS_RESPONSES), default="rights-final-response.json")
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    print(json.dumps(run(args.source, args.output, execute=args.execute, end_index=args.end_index,
                         reference_clean_refs=args.reference_clean, session=args.session,
                         rights_response_name=args.rights_response, reference_input_refs=args.reference_inputs), ensure_ascii=False))
