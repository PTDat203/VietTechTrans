"""Run synthetic phase tests offline; fail on CUDA initialization attempts or skips."""
import argparse
from contextlib import nullcontext
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--phase',choices=('all','01','02','03'),default='all')
    parser.add_argument('--log',help='New project-relative log file; never overwrite an existing log')
    args=parser.parse_args(argv)
    os.environ.update(CUDA_VISIBLE_DEVICES='',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',
                      PYTHONDONTWRITEBYTECODE='1',USE_TF='0',USE_FLAX='0')
    sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests')]
    import torch
    if torch.cuda.is_initialized():
        raise RuntimeError('CUDA was already initialized; start a fresh CPU test process')
    context=nullcontext(sys.stderr)
    if args.log:
        path=(ROOT/args.log).resolve()
        if not path.is_relative_to(ROOT):raise ValueError('Log must stay inside project')
        path.parent.mkdir(parents=True,exist_ok=True)
        context=path.open('x',encoding='utf8')
    from contextlib import redirect_stdout,redirect_stderr
    with context as log,redirect_stdout(log),redirect_stderr(log), \
         patch('torch.cuda._lazy_init',side_effect=AssertionError('CPU suite attempted CUDA initialization')) as cuda_init:
        folder=ROOT/'tests' if args.phase=='all' else ROOT/'tests'/('phase'+args.phase)
        suite=unittest.defaultTestLoader.discover(str(folder),top_level_dir=str(ROOT/'tests'))
        result=unittest.TextTestRunner(stream=log,verbosity=2).run(suite)
        initialized=torch.cuda.is_initialized();attempts=cuda_init.call_count
        summary={'tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),
                 'skipped':len(result.skipped),'cuda_init_attempts':attempts,'cuda_initialized':initialized}
        print(json.dumps(summary),file=log,flush=True)
    print(json.dumps(summary),flush=True)
    return 0 if result.wasSuccessful() and result.testsRun>0 and not result.skipped and not attempts and not initialized else 1


if __name__=='__main__':
    raise SystemExit(main())
