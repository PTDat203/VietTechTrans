"""Chỉ đọc status đã ghi; Ctrl+C dừng cửa sổ xem, không điều khiển train."""

import argparse
import json
from pathlib import Path
import re
import time


def format_status(state):
    progress = state.get('validation_progress')
    count = (f"{progress['completed']}/{progress['total']} "
             f"({100 * progress['completed'] / progress['total']:.1f}%)"
             if progress and progress.get('total', 0) > 0 else 'unavailable')
    return f"[{state['status']}/{state['stage']}] validation={count} (saved status)"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--once', action='store_true', help='Đọc một lần rồi thoát')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    profile = json.loads((root / 'configs/phase02/manual-run.json').read_text(encoding='utf-8'))
    run_id = profile['run_id']
    if not isinstance(run_id, str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,64}', run_id):
        raise ValueError('Invalid run_id')
    path = root / 'jobs/phase02' / run_id / 'status.json'
    print(f'Read-only: {path}', flush=True)
    previous = None
    while True:
        state = json.loads(path.read_text(encoding='utf-8'))
        line = format_status(state)
        if line != previous:
            print(line, flush=True)
            previous = line
        if args.once or state['status'] in ('paused', 'failed', 'training_completed'):
            return 0
        time.sleep(5)


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print('\nStopped viewer only; training was not signalled.', flush=True)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f'Viewer error: {error}; training was not signalled.', flush=True)
        raise SystemExit(2)
