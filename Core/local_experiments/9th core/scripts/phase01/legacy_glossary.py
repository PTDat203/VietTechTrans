"""Giao nhận glossary bằng file: không gọi Luna, UI hoặc tự sinh dữ liệu."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from core9.phase01.glossary_files import GlossaryFileWorkspace, file_command


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("init", "request", "receive", "process", "status", "export"))
    parser.add_argument("--project-root", type=Path, default=ROOT)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--train-ref", required=True, help="Ref JSON dưới data/train/finalized")
    parser.add_argument("--train-sha256", required=True, help="Payload SHA256 của finalized-train đã pin")
    parser.add_argument("--session-ref", required=True, help="data/glossary/<run_id>")
    parser.add_argument("--stage", choices=("identify", "define"))
    parser.add_argument("--batch-id")
    parser.add_argument("--response-ref", type=Path, help="Ref raw trong inbox của phiên")
    args = parser.parse_args(argv)
    try:
        ws = GlossaryFileWorkspace(args.project_root, session_ref=args.session_ref,
            train_ref=args.train_ref, train_sha256=args.train_sha256, execute=args.execute)
        result = file_command(args.command, ws, stage=args.stage, batch_id=args.batch_id,
                              response_ref=args.response_ref)
    except (ValueError, OSError) as error:
        print(json.dumps({"error": str(error), "operation_complete": False}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
