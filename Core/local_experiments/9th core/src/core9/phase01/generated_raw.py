"""Tiền kiểm draft raw72k chưa công bố; không chạy cleaner hoặc gọi model."""

import json
from pathlib import Path
import re

from .configuration import load_scaffold
from .contracts import GROUPS, GenerationRequest
from .processing import parse_response
from .raw_files import _target
from .holdout_reader import _safe_path
from .storage import PipelineError, canonical, exclusive_writer, immutable_bytes, unique_object

MAX_BYTES = 262144
MAX_FILES = 4000
PREFIXES = {"general": "raw72k-general-", "it_communication": "raw72k-it-communication-",
            "it_technical": "raw72k-it-technical-"}
AREA = "data/train/raw/official"


class DraftError(PipelineError):
    def __init__(self, code, message, **details):
        super().__init__(message)
        self.code, self.details = code, details

    def report(self):
        return {"status": "error", "error_code": self.code, "message": str(self), **self.details}


def _check_target(target):
    try:
        _target(target)
    except (ValueError, TypeError) as error:
        raise DraftError("TARGET_INVALID", str(error)) from error
    if not re.fullmatch(re.escape(PREFIXES[target.group]) + r"[0-9]{4}", target.batch_id) or target.batch_id.endswith("0000"):
        raise DraftError("TARGET_BATCH_ID", "batch_id phải là prefix raw72k đúng group và 4 chữ số từ0001")


def _invalid_constant(value):
    raise ValueError("Non-finite JSON constant: " + value)


def _json(raw):
    if not isinstance(raw, bytes):
        raise DraftError("INPUT_TYPE", "Draft phải là bytes UTF-8")
    if len(raw) > MAX_BYTES:
        raise DraftError("BYTE_LIMIT", "Draft vượt256KiB", byte_limit=MAX_BYTES)
    try:
        value = raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise DraftError("UTF8_INVALID", "Draft không phải UTF-8 hợp lệ") from error
    try:
        return json.loads(value, object_pairs_hook=unique_object, parse_constant=_invalid_constant)
    except (ValueError, RecursionError) as error:
        raise DraftError("JSON_INVALID", str(error)) from error


def _decode(raw, target):
    value = _json(raw)
    if not isinstance(value, dict) or set(value) != {"batch_id", "pairs"}:
        raise DraftError("SCHEMA_OUTER", "Ngoài cùng chỉ batch_id và pairs")
    if not isinstance(value["batch_id"], str) or value["batch_id"] != target.batch_id:
        raise DraftError("BATCH_ID_MISMATCH", "batch_id phản hồi không khớp target caller")
    if not isinstance(value["pairs"], list):
        raise DraftError("PAIRS_TYPE", "pairs phải là list")
    count = len(value["pairs"])
    if not 1 <= count <= target.requested_pairs:
        raise DraftError("COUNT_OUT_OF_RANGE", "Số thực nhận phải từ1 đến requested_pairs, không ép đúng50",
                         received_pairs=count, requested_pairs=target.requested_pairs)
    for index, pair in enumerate(value["pairs"]):
        if not isinstance(pair, dict) or set(pair) != {"en", "vi", "group"}:
            raise DraftError("SCHEMA_PAIR", "Mỗi pair chỉ en, vi, group; bỏ toàn draft", index=index)
        if any(not isinstance(pair[k], str) for k in ("en", "vi", "group")):
            raise DraftError("PAIR_TYPE", "en/vi/group phải là string; bỏ toàn draft", index=index)
        if pair["group"] != target.group:
            raise DraftError("GROUP_MISMATCH", "Pair sai group target; bỏ toàn draft", index=index)
    # Tái dùng contract parser chuẩn; không gọi clean_pairs/NFC/literal/A/semantic.
    parse_response(raw, target)
    try:
        canonical(value)
    except UnicodeEncodeError as error:
        raise DraftError("UTF8_INVALID", "String trong JSON không biểu diễn được bằng UTF-8") from error
    return value


def _paths(root):
    paths = []
    for group in GROUPS:
        folder = _safe_path(root, f"{AREA}/{group}/placeholder.json", prefix=AREA).parent
        if not folder.exists():
            continue
        for entry in sorted(folder.iterdir(), key=lambda p: p.name):
            if not re.fullmatch(re.escape(PREFIXES[group]) + r"[0-9]{4}\.json", entry.name):
                continue
            path = _safe_path(root, f"{AREA}/{group}/{entry.name}", prefix=AREA)
            if not path.is_file():
                raise DraftError("STORED_PATH_INVALID", "Raw task phải là file thường", source_ref=str(entry))
            paths.append((group, path))
            if len(paths) > MAX_FILES:
                raise DraftError("FILE_LIMIT", "Số file raw72k đã vượt cap4000", file_limit=MAX_FILES)
    return paths


def _stored(path, target):
    try:
        with path.open("rb") as handle:
            return _decode(handle.read(MAX_BYTES + 1), GenerationRequest(target.batch_id, target.group, 50))
    except DraftError as error:
        raise DraftError("STORED_RAW_INVALID", "File đã lưu không đúng contract; không sửa/bỏ qua",
                         source_ref=str(path), cause=error.code) from error


def _save_batches(project_root, batches):
    """Một writer, kiểm mọi đích/cap trước ghi; batches đã qua contract check."""
    root = Path(project_root).absolute()
    try:
        config = load_scaffold(root)
        if any(config.project["actions"].values()) or config.generation["dispatch_enabled"]:
            raise DraftError("ACTIONS_NOT_CLOSED", "Helper raw không mở pipeline; actions/dispatch phải đóng")
        base = _safe_path(root, AREA + "/.writer", prefix=AREA).parent
        base.mkdir(parents=True, exist_ok=True)
        with exclusive_writer(base / ".writer"):
            paths = _paths(root)
            plans = []
            for target, raw, payload in batches:
                destination = _safe_path(root, f"{AREA}/{target.group}/{target.batch_id}.json", prefix=AREA)
                existing = _stored(destination, target) if destination.exists() else None
                if existing is not None and canonical(existing) != canonical(payload):
                    raise DraftError("TARGET_EXISTS_DIFFERENT", "Batch ID/file đã có payload khác; không ghi đè",
                                     raw_ref=destination.relative_to(root).as_posix(), files=[])
                plans.append((target, raw, payload, destination, existing is not None))
            if len(paths) + sum(not p[4] for p in plans) > MAX_FILES:
                raise DraftError("FILE_LIMIT", "Đã hết cap4000file; chưa ghi file mới", file_limit=MAX_FILES, files=[])
            results = []
            task_files = len(paths)
            for index, (target, raw, payload, destination, existed) in enumerate(plans):
                ref = destination.relative_to(root).as_posix()
                try:
                    if not existed:
                        immutable_bytes(destination, raw)
                    readback = _decode(destination.read_bytes(), target)
                    if canonical(readback) != canonical(payload) or len(readback["pairs"]) != len(payload["pairs"]):
                        raise DraftError("READBACK_MISMATCH", "Raw readback/count không khớp")
                except (OSError, ValueError) as error:
                    code = error.code if isinstance(error, DraftError) else "IO_ERROR" if isinstance(error, OSError) else "LOCAL_GUARD"
                    unfinished = [{"status": "io_unconfirmed", "raw_ref": ref, "saved_pairs": None}]
                    unfinished += [{"status": "not_attempted", "raw_ref": p[3].relative_to(root).as_posix(), "saved_pairs": 0}
                                   for p in plans[index + 1:]]
                    raise DraftError(code, str(error), files=[*results, *unfinished],
                                     confirmed_new_pairs=sum(r["new_pairs"] for r in results),
                                     retry="Giữ file đã công bố; gọi lại cùng draft/IDs/remaining ban đầu để xác nhận/reuse") from error
                task_files += int(not existed)
                count = len(readback["pairs"])
                results.append({"status": "reused" if existed else "saved", "raw_ref": ref,
                                "received_pairs": len(payload["pairs"]), "saved_pairs": count,
                                "new_pairs": 0 if existed else count, "task_files": task_files})
            return results
    except DraftError:
        raise
    except OSError as error:
        raise DraftError("IO_ERROR", str(error)) from error
    except ValueError as error:
        raise DraftError("LOCAL_GUARD", str(error)) from error


def save_generated_raw(project_root, target, raw, *, execute=False):
    """Chế độ một batch nghiêm ngặt, giữ nguyên bytes/duplicates; không cleaner."""
    if execute is not True:
        raise DraftError("EXECUTE_REQUIRED", "Cần --execute; chưa I/O")
    _check_target(target)
    payload = _decode(raw, target)
    return _save_batches(project_root, [(target, raw, payload)])[0]


def save_generated_pairs(project_root, first_target, raw, *, remaining_pairs, execute=False):
    """Đóng gói list CHƯA thành batch, không cứu response/job đã bị từ chối."""
    if execute is not True:
        raise DraftError("EXECUTE_REQUIRED", "Cần --execute; chưa I/O")
    _check_target(first_target)
    if type(remaining_pairs) is not int or remaining_pairs < 0:
        raise DraftError("REMAINING_INVALID", "remaining_pairs phải là số nguyên không âm caller giao")
    pairs = _json(raw)
    if not isinstance(pairs, list):
        raise DraftError("SCHEMA_ARRAY", "Chế độ pack-pairs chỉ nhận JSON array chưa thành batch")
    if not pairs:
        raise DraftError("COUNT_OUT_OF_RANGE", "Danh sách chưa thành batch phải có ít nhất1pair")
    if len(pairs) > remaining_pairs:
        raise DraftError("REMAINING_LIMIT", "List vượt remaining caller giao; không cắt/bỏ pair", received_pairs=len(pairs), remaining_pairs=remaining_pairs)
    size = first_target.requested_pairs
    count = (len(pairs) + size - 1) // size
    first_number = int(first_target.batch_id[-4:])
    if first_number + count - 1 > 9999:
        raise DraftError("BATCH_ID_OVERFLOW", "Chuỗi ID vượt9999; chưa ghi file")
    if count > MAX_FILES:
        raise DraftError("FILE_LIMIT", "Số chunk vượt cap4000file; chưa ghi file")
    batches = []
    for chunk, offset in enumerate(range(0, len(pairs), size)):
        target = GenerationRequest(PREFIXES[first_target.group] + f"{first_number + chunk:04d}", first_target.group, size)
        _check_target(target)
        payload = {"batch_id": target.batch_id, "pairs": pairs[offset:offset + size]}
        try:
            encoded = canonical(payload)
            _decode(encoded, target)
        except UnicodeEncodeError as error:
            raise DraftError("UTF8_INVALID", "String trong JSON không biểu diễn được bằng UTF-8") from error
        except DraftError as error:
            error.details.update(chunk_index=chunk)
            if "index" in error.details:
                error.details["input_index"] = offset + error.details["index"]
            raise
        except ValueError as error:
            raise DraftError("JSON_INVALID", "Draft không encode được thành JSON hợp lệ", chunk_index=chunk) from error
        batches.append((target, encoded, payload))
    files = _save_batches(project_root, batches)
    new_pairs = sum(f["new_pairs"] for f in files)
    return {"status": "saved" if new_pairs else "reused", "mode": "unbatched_pairs",
            "received_pairs": len(pairs), "saved_pairs": sum(f["saved_pairs"] for f in files),
            "new_pairs": new_pairs, "remaining_pairs_at_start": remaining_pairs, "files": files}
