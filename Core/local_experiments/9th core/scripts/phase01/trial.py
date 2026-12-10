"""Xử lý thử raw đã lưu, không gọi nguồn sinh hoặc thay counts chính thức."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from core9.phase01.raw_files import process_trial

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    result = process_trial(ROOT, args.input, args.output, execute=args.execute)
    print(json.dumps(result, ensure_ascii=False, indent=2))
