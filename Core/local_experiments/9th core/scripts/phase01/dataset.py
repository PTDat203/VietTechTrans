"""Phase 1: làm sạch raw, xem tiến độ, chốt tập train và xuất ba split."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from core9.phase01.official_files import (export_official, finalize_official, input_spec,
                                         official_status, process_official, processing_summary, request_pause)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("process", "resume", "pause", "status", "finalize", "export"),
        help="process: làm sạch; pause: yêu cầu dừng sau batch; resume: tiếp tục cùng checkpoint; status: xem kết quả khi writer đã đóng; finalize/export: chốt/xuất")
    parser.add_argument("--project-root", type=Path, default=ROOT, help="Thư mục gốc 9th core")
    parser.add_argument("--execute", action="store_true", help="Yêu cầu thực thi; vẫn cần action tương ứng trong config")
    parser.add_argument('--progress', action='store_true', help='In tiến độ sau commit ra stderr, không đọc checkpoint live')
    selected = parser.add_mutually_exclusive_group()
    selected.add_argument("--file", action="append", help="Ref raw official; có thể chỉ định nhiều file, theo thứ tự")
    selected.add_argument("--manifest", help="Manifest raw cố định dưới data/datasets/<phiên>/manifest.json")
    parser.add_argument("--received-from", help="Nguồn tiếp nhận thực tế, khớp intake nếu file đã được lưu qua intake")
    parser.add_argument("--requested-pairs", type=int, default=50, help="Số tối đa target cho các file chỉ định, không phải số sinh thực nhận")
    args = parser.parse_args(argv)
    try:
        if args.command in ("process", "resume"):
            def progress(event):
                print(json.dumps(event, ensure_ascii=False), file=sys.stderr, flush=True)
            options = dict(execute=args.execute, resume=args.command == 'resume',
                           progress=progress if args.progress else None)
            if args.manifest:
                if args.received_from is not None or args.requested_pairs != 50:
                    raise ValueError("Nguồn tiếp nhận và target dùng từ manifest; không ghi đè bằng tham số")
                result = process_official(args.project_root, manifest_ref=args.manifest, **options)
            else:
                specs = [input_spec(p, received_from=args.received_from, requested_pairs=args.requested_pairs) for p in args.file or []]
                result = process_official(args.project_root, specs, **options)
        else:
            if args.manifest or args.file:
                raise ValueError("Chỉ process nhận --manifest/--file")
            operation = {"status": official_status, "finalize": finalize_official, "export": export_official, 'pause': request_pause}[args.command]
            result = operation(args.project_root, execute=args.execute)
    except (ValueError, OSError) as error:
        print(json.dumps({"error": str(error), "operation_complete": False}, ensure_ascii=False))
        return 2
    if args.command in ("process", "resume", "status"):
        result = processing_summary(result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
