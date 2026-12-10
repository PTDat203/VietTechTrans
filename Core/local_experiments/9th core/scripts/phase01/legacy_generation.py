"""Chạy scope train đã được giao; sau 3 pilot phải có kiểm độc lập trước batch 4."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from core9.phase01.train_runtime import (accept_chat_response, mark_chat_sent, pause_chat,
                                       prepare_chat_batch, process_received_response, train_report)

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "sent", "receive", "process", "pause", "status"))
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--session")
    parser.add_argument("--model-label")
    parser.add_argument("--target")
    parser.add_argument("--response-sha256")
    parser.add_argument("--review-note", help="Chỉ sau phản hồi đạt của side chat hiện có; không tự cấp")
    args = parser.parse_args()
    observation = {"model": "gpt-6-luna", "effort": "low", "route": "codex_native", "source": "codex_app_ui",
                   "session": args.session, "model_label": args.model_label, "effort_position": 1}
    if args.command == "prepare":
        result = prepare_chat_batch(ROOT, observation, execute=args.execute, review_note=args.review_note)
    elif args.command == "sent":
        result = mark_chat_sent(ROOT, args.target, observation, execute=args.execute)
    elif args.command == "receive":
        result = accept_chat_response(ROOT, args.target, observation, response_sha256=args.response_sha256, execute=args.execute)
    elif args.command == "pause":
        if not args.execute:
            raise ValueError("Pause thay checkpoint/config: cần --execute")
        result = pause_chat(ROOT)
    elif args.command == "process":
        result = process_received_response(ROOT, args.target, observation, execute=args.execute)
    else:
        result = train_report(ROOT)
    print(json.dumps(result, ensure_ascii=False, indent=2))
