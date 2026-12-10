"""Nhận draft JSON UTF-8 từ stdin; chỉ tiền kiểm/lưu raw72k, không gọi model."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from core9.phase01.contracts import GenerationRequest
from core9.phase01.generated_raw import DraftError, MAX_BYTES, save_generated_raw, save_generated_pairs


def main(argv=None, *, stdin=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=ROOT)
    parser.add_argument("--batch-id", required=True)
    parser.add_argument("--group", required=True)
    parser.add_argument("--requested-pairs", type=int, required=True)
    parser.add_argument("--pack-pairs", action="store_true", help="Stdin là JSON array CHƯA thành batch; chia theo trần target")
    parser.add_argument("--remaining-pairs", type=int, help="Phần raw còn thiếu do caller giao; bắt buộc với --pack-pairs")
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    try:
        if not args.execute:
            raise DraftError("EXECUTE_REQUIRED", "Cần --execute; chưa đọc stdin hoặc ghi raw")
        if args.pack_pairs and args.remaining_pairs is None:
            raise DraftError("REMAINING_REQUIRED", "--pack-pairs cần --remaining-pairs caller giao")
        if not args.pack_pairs and args.remaining_pairs is not None:
            raise DraftError("MODE_ARGUMENTS", "--remaining-pairs chỉ dùng với --pack-pairs")
        source = sys.stdin.buffer if stdin is None else stdin
        raw = source.read(MAX_BYTES + 1)
        target = GenerationRequest(args.batch_id, args.group, args.requested_pairs)
        result = (save_generated_pairs(args.project_root, target, raw, remaining_pairs=args.remaining_pairs, execute=True)
                  if args.pack_pairs else save_generated_raw(args.project_root, target, raw, execute=True))
    except DraftError as error:
        print(json.dumps(error.report(), ensure_ascii=False))
        return 2
    except OSError as error:
        print(json.dumps({"status": "error", "error_code": "STDIN_IO_ERROR", "message": str(error)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
