"""Nhận glossary batch thủ công và nâng phiên bản gói, chỉ thêm thuật ngữ mới."""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from core9.phase01.glossary_package import update_glossary_package


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--session-ref", required=True)
    parser.add_argument("--version", type=int, required=True)
    parser.add_argument("--response-ref", required=True)
    parser.add_argument("--binding-ref", help="Ref/hash bản sửa; mặc định đọc active_glossary.json nếu có")
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = update_glossary_package(args.project_root, session_ref=args.session_ref,
            version=args.version, response_ref=args.response_ref, execute=args.execute, binding_ref=args.binding_ref)
    except (ValueError, OSError) as error:
        print(json.dumps({"error": str(error), "operation_complete": False}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
