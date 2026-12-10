"""CMD entrypoint; explicit stage, explicit execute for all model/write operations."""
import argparse
import json
from pathlib import Path
import sys

from .runner import COMMANDS, Phase3Runner
from .checkpoint import LONG_STAGES,StagePaused
from .workspace import json_file, safe_path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=COMMANDS)
    parser.add_argument('--project-root',default=str(Path(__file__).resolve().parents[3]))
    parser.add_argument('--config',default='configs/phase03/candidate-a.json')
    parser.add_argument('--execute',action='store_true')
    parser.add_argument('--review-ref',help='Relative to this Phase3 run, not Phase2')
    parser.add_argument('--decision-ref',help='Relative to this Phase3 run')
    parser.add_argument('--stage',dest='target_stage',choices=LONG_STAGES,help='Target of pause/resume')
    parser.add_argument('--code-transition-ref',help='Project-relative pinned loader repair audit')
    parser.add_argument('--code-transition-sha256',help='Byte SHA256 of loader repair audit')
    args = parser.parse_args(argv)
    try:
        root = Path(args.project_root).absolute()
        config = json_file(safe_path(root,args.config),checked=False)
        if (args.code_transition_ref is None)!=(args.code_transition_sha256 is None):
            raise ValueError('Cần đủ ref/SHA256 của chuyển code')
        transition=None if args.code_transition_ref is None else {'ref':args.code_transition_ref,'sha256':args.code_transition_sha256}
        result = Phase3Runner(root,config).run(args.stage,execute=args.execute,
                 review_ref=args.review_ref,decision_ref=args.decision_ref,target_stage=args.target_stage,code_transition=transition)
        print(json.dumps(result,ensure_ascii=False,sort_keys=True),flush=True)
        return 0
    except StagePaused as paused:
        print(json.dumps({'status':'paused','checkpoint':paused.receipt},ensure_ascii=False),flush=True)
        return 3
    except KeyboardInterrupt:
        print('INTERRUPTED trước khi có checkpoint/receipt pause hợp lệ; chưa báo paused.',file=sys.stderr,flush=True)
        return 130
    except Exception as error:
        print(f'{type(error).__name__}: {error}',file=sys.stderr,flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
