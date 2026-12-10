"""Subprocess fixture: CPU only; intentional hard exit tests OS lock/checkpoint recovery."""

import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from core9.phase02.checkpoint import decode
from core9.phase02.synthetic import make_fixture_runner


def main():
    root, config_path, mode = sys.argv[1:]
    settings = decode(Path(config_path).read_bytes())
    def observer(runner, state):
        if mode == "pause" and state["micro_batches"] == 1:
            runner.pause()
        if mode == "crash" and state["micro_batches"] == 3:
            os._exit(17)
    runner = make_fixture_runner(Path(root), settings, observer=observer)
    print(json.dumps(runner.run(resume=mode == "resume")))


if __name__ == "__main__":
    main()
