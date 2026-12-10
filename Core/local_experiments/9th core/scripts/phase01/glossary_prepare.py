"""Chuẩn bị clean IT batch để người dùng giao file thủ công lên Codex."""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from core9.phase01.glossary_batches import prepare_clean_batches


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", required=True, type=Path)
    parser.add_argument("--train-ref", required=True)
    parser.add_argument("--train-sha256", required=True)
    parser.add_argument("--session-ref", required=True)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = prepare_clean_batches(args.project_root, train_ref=args.train_ref,
            train_sha256=args.train_sha256, session_ref=args.session_ref, execute=args.execute)
    except (ValueError, OSError) as error:
        print(json.dumps({"error": str(error), "operation_complete": False}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
