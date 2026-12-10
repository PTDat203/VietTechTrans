"""CMD entry: chạy đúng một bước do người dùng chọn; không tự nối bước sau."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))


def main():
    from core9.phase02.manual import ACTIONS, command, readiness
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=ACTIONS)
    args = parser.parse_args()
    if args.action == 'ready':
        print(json.dumps(readiness(ROOT), ensure_ascii=False, indent=2))
        return 0
    from core9.phase02.cli import main as cli_main
    return cli_main(command(ROOT, args.action))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    try:
        raise SystemExit(main())
    except (ValueError, OSError, RuntimeError, ImportError) as error:
        print(json.dumps({'error': str(error), 'operation_complete': False}, ensure_ascii=False))
        raise SystemExit(2)
