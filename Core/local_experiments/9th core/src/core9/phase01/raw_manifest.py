"""Danh sách raw cố định; chỉ kiểm contract/bytes, không chạy cleaner."""

from collections import Counter
import hashlib
from pathlib import Path
import re

from .configuration import load_scaffold, local_ref
from .contracts import GROUPS, GenerationRequest
from .holdout_reader import _read_json, _safe_path
from .processing import parse_response
from .raw_files import _target
from .storage import (PipelineError, canonical, checked_document, digest, exact_shape,
                      exclusive_writer, immutable_bytes, integer, text)

MAX_FILES = 4000
RAW_BYTES = 262144
MANIFEST_BYTES = 2097152
AREA = "data/train/raw/official"


def _manifest_path(root, ref):
    canonical_ref = local_ref(ref, "raw manifest", prefix="data/datasets")
    if not re.fullmatch(r"data/datasets/[A-Za-z0-9_-]+/manifest\.json", canonical_ref):
        raise PipelineError("Manifest phải là data/datasets/<phiên>/manifest.json")
    return _safe_path(root, canonical_ref, prefix="data/datasets")


def _entry(root, ref, *, raw_byte_limit):
    ref = local_ref(ref, "raw manifest entry", prefix=AREA)
    path = _safe_path(root, ref, prefix=AREA)
    target = GenerationRequest(path.stem, path.parent.name, 50)
    _target(target)
    if ref != f"{AREA}/{target.group}/{target.batch_id}.json":
        raise PipelineError("Raw ref không khớp group/batch target")
    with path.open("rb") as handle:
        raw = handle.read(raw_byte_limit + 1)
    if len(raw) > raw_byte_limit:
        raise PipelineError("Raw vượt byte limit")
    batch = parse_response(raw, target)
    if not 1 <= len(batch.pairs) <= 50:
        raise PipelineError("Manifest chỉ nhận batch raw từ1 đến50 cặp")
    return {"raw_ref": ref, "batch_id": target.batch_id, "group": target.group,
            "received_pairs": len(batch.pairs), "raw_sha256": hashlib.sha256(raw).hexdigest()}


def _summary(entries):
    files = Counter(e["group"] for e in entries)
    pairs = Counter()
    hashes = {g: hashlib.sha256() for g in GROUPS}
    for e in entries:
        pairs[e["group"]] += e["received_pairs"]
        hashes[e["group"]].update((e["batch_id"] + ".json").encode("utf-8") + b"\0" + bytes.fromhex(e["raw_sha256"]))
    return {"file_count": len(entries), "pair_count": sum(pairs.values()),
            "files_by_group": {g: files[g] for g in GROUPS},
            "pairs_by_group": {g: pairs[g] for g in GROUPS},
            "group_byte_digests": {g: hashes[g].hexdigest() for g in GROUPS}}


def manifest_inputs(project_root, manifest_ref, *, max_files=MAX_FILES, raw_byte_limit=RAW_BYTES):
    """Chỉ đọc đúng danh sách manifest, kiểm tất cả trước khi trả input specs.

    Không I/O ghi, không quét folder, không đọc holdout hoặc gọi cleaner.
    Caller xử lý dữ liệu phải kiểm execute/action trước khi gọi hàm này.
    """
    root = Path(project_root).absolute()
    path = _manifest_path(root, manifest_ref)
    if path.stat().st_size > MANIFEST_BYTES:
        raise PipelineError("Manifest vượt2MiB")
    document = checked_document(_read_json(path))
    exact_shape(document, ("schema_version", "project", "kind", "name", "stage", "received_from",
                          "runtime_verified", "generation_job_ref", "entries", "summary"), "raw dataset manifest")
    if (type(document["schema_version"]) is not int or document["schema_version"] != 1 or
            document["project"] != "core9-phase01" or document["kind"] != "raw-dataset" or
            document["stage"] != "raw_unprocessed" or document["runtime_verified"] is not False or
            document["generation_job_ref"] is not None):
        raise PipelineError("Manifest schema/project/stage/nguồn tiếp nhận không hợp lệ")
    text(document["name"], "dataset name")
    text(document["received_from"], "received_from")
    entries = document["entries"]
    if not isinstance(entries, list) or not 1 <= len(entries) <= min(max_files, MAX_FILES):
        raise PipelineError("Manifest cần danh sách hữu hạn, tối đa4000file")
    refs, ids, order = set(), set(), []
    # Kiểm metadata toàn danh sách trước khi mở bất kỳ raw nào.
    for e in entries:
        exact_shape(e, ("raw_ref", "batch_id", "group", "received_pairs", "raw_sha256"), "raw manifest entry")
        target = GenerationRequest(e["batch_id"], e["group"], 50)
        _target(target)
        if e["raw_ref"] != f"{AREA}/{target.group}/{target.batch_id}.json":
            raise PipelineError("Manifest ref/group/batch target không khớp hoặc không canonical")
        _safe_path(root, e["raw_ref"], prefix=AREA)
        if e["raw_ref"] in refs or e["batch_id"] in ids:
            raise PipelineError("Manifest có ref/batch_id trùng")
        refs.add(e["raw_ref"])
        ids.add(e["batch_id"])
        integer(e["received_pairs"], "received_pairs", 1)
        if e["received_pairs"] > 50 or not isinstance(e["raw_sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", e["raw_sha256"]):
            raise PipelineError("Manifest count/hash không hợp lệ")
        order.append((GROUPS.index(e["group"]), e["batch_id"] + ".json"))
    if order != sorted(order) or canonical(document["summary"]) != canonical(_summary(entries)):
        raise PipelineError("Manifest thứ tự/tổng kiểm không khớp")
    specs, pins = [], {}
    for e in entries:
        if _entry(root, e["raw_ref"], raw_byte_limit=raw_byte_limit) != e:
            raise PipelineError("Raw khác hash/count/target đã pin trong manifest: " + e["raw_ref"])
        specs.append({"raw_ref": e["raw_ref"], "target": {"batch_id": e["batch_id"], "group": e["group"], "requested_pairs": 50},
                      "received_from": document["received_from"]})
        pins[e["raw_ref"]] = e["raw_sha256"]
    return specs, pins, {"manifest_ref": path.relative_to(root).as_posix(), "manifest_sha256": digest(document),
                         **document["summary"]}


def package_raw(project_root, refs, manifest_ref, *, name, received_from, execute=False):
    """Đóng gói một danh sách caller đã chọn; không copy/sửa raw hoặc tạo intake."""
    if execute is not True:
        raise PipelineError("Cần execute để đóng gói; chưa I/O raw")
    root = Path(project_root).absolute()
    config = load_scaffold(root)
    if any(config.project["actions"].values()) or config.generation["dispatch_enabled"]:
        raise PipelineError("Đóng gói raw cần actions/dispatch đóng")
    text(name, "dataset name")
    text(received_from, "received_from")
    path = _manifest_path(root, manifest_ref)
    if not isinstance(refs, list) or not 1 <= len(refs) <= MAX_FILES:
        raise PipelineError("Cần danh sách raw rõ ràng, hữu hạn")
    lock = _safe_path(root, AREA + "/.writer", prefix=AREA)
    # Dùng cùng writer với bộ ghi raw; không đổi nội dung hoặc folder nguồn.
    with exclusive_writer(lock):
        entries = [_entry(root, ref, raw_byte_limit=RAW_BYTES) for ref in refs]
        entries.sort(key=lambda e: (GROUPS.index(e["group"]), e["batch_id"] + ".json"))
        if len({e["batch_id"] for e in entries}) != len(entries):
            raise PipelineError("Danh sách đóng gói có batch_id trùng")
        document = {"schema_version": 1, "project": "core9-phase01", "kind": "raw-dataset", "name": name,
                    "stage": "raw_unprocessed", "received_from": received_from, "runtime_verified": False,
                    "generation_job_ref": None, "entries": entries, "summary": _summary(entries)}
        raw = canonical({**document, "content_sha256": digest(document)})
        if len(raw) > MANIFEST_BYTES:
            raise PipelineError("Manifest vượt2MiB")
        immutable_bytes(path, raw)
        _, _, report = manifest_inputs(root, manifest_ref)
        readme = (f"# {name}\n\nGói raw chưa làm sạch, không phải dataset clean hoàn tất.\n\n"
                  f"Danh sách cố định trong [manifest.json](manifest.json): {len(entries)} file, "
                  f"{document['summary']['pair_count']} cặp raw. Không chứa holdout.\n\n"
                  "Raw thủ công giữ nguyên tại data/train/raw/official; manifest chỉ dẫn ref, target, số cặp và SHA256 bytes. "
                  "Không copy, normalize hoặc lọc trùng. Không giả generation job hoặc runtime đã xác minh.\n\n"
                  "Chọn manifest rõ ràng bằng process_official.py process --manifest; cần execute/action processing riêng. "
                  "Không tự chạy cleaner, finalize hoặc export. Dữ liệu bù chọn thủ công ngoài danh sách này.\n").encode("utf-8")
        readme_path = path.with_name("README.md")
        current_readme = readme.replace(b"process_official.py", b"scripts/phase01/dataset.py")
        # README đã pin trước đổi thư mục giữ nguyên; lệnh cũ tra STRUCTURE.
        if not readme_path.exists() or readme_path.read_bytes() != readme:
            readme = current_readme
        immutable_bytes(readme_path, readme)
        if path.read_bytes() != raw:
            raise PipelineError("Manifest readback khác bytes")
    return {**report, "file_sha256": hashlib.sha256(raw).hexdigest(), "stage": "raw_unprocessed"}
