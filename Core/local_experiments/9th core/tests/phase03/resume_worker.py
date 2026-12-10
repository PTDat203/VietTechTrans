"""Subprocess fixture harness. Refuses any root outside tests/.synthetic_runs."""
import argparse
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests')]
os.environ.update(CUDA_VISIBLE_DEVICES='',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',USE_TF='0',USE_FLAX='0')
import torch
torch.set_num_threads(1)
from core9.phase03.runner import Phase3Runner
from core9.phase03.workspace import json_file
from core9.phase03.checkpoint import StagePaused,request_pause
from core9.phase03.model_io import load_local_cpu,load_candidate
from core9.phase03.evaluation import evaluate
from core9.phase03.resources import measure
from phase03.fixtures import scripted_generate


def main():
    parser=argparse.ArgumentParser();parser.add_argument('root');parser.add_argument('stage')
    parser.add_argument('--resume',action='store_true');parser.add_argument('--pause-after',type=int)
    parser.add_argument('--crash-on-call',type=int);parser.add_argument('--fail-head-on',type=int)
    args=parser.parse_args();root=Path(args.root).resolve()
    if not root.is_relative_to((ROOT/'tests/.synthetic_runs').resolve()):raise ValueError('Fixture root only')
    runner=Phase3Runner(root,json_file(root/'configs/phase03/candidate-a.json',checked=False))
    trace=runner.ws.path('trace-'+args.stage+'.jsonl');calls=0;ticks=iter(range(100000))
    def generate(*a,**kw):
        nonlocal calls
        calls+=1;trace.parent.mkdir(parents=True,exist_ok=True)
        with trace.open('a',encoding='utf-8') as handle:
            handle.write(json.dumps({'sample_id':a[3]['sample_id']})+'\n');handle.flush();os.fsync(handle.fileno())
        if calls == args.crash_on_call:os._exit(17)
        return scripted_generate(*a,**kw)
    def progress(stage):
        def update(done,total,key):
            print(json.dumps({'stage':stage,'committed':done,'total':total}),flush=True)
            if done == args.pause_after:request_pause(runner.ws,stage)
        return update
    def gpu(h,teacher=False):
        from transformers import AutoTokenizer
        folder=h['model_folder'] if teacher else runner.ws.path('candidate')
        model=load_local_cpu(folder) if teacher else load_candidate(runner.ws,h)
        return model,AutoTokenizer.from_pretrained(folder,local_files_only=True,trust_remote_code=False)
    from core9.phase03 import checkpoint as module
    atomic=module.atomic_document
    def atomic_fault(path,payload,**kw):
        if args.fail_head_on is not None and Path(path).name == 'head.json' and payload['cursor'] == args.fail_head_on:
            raise OSError('SYNTHETIC head write failure')
        return atomic(path,payload,**kw)
    try:
        with patch.object(runner,'load_gpu',side_effect=gpu),patch.object(runner,'progress',side_effect=progress), \
             patch('core9.phase03.runner.evaluate',side_effect=lambda *a,**kw:evaluate(*a,**kw,generate=generate)), \
             patch('core9.phase03.resources.measure',side_effect=lambda *a,**kw:measure(*a,**kw,generate=generate,clock=lambda:next(ticks))), \
             patch('core9.phase03.resources.device_info',return_value={'device':'SYNTHETIC','threads':1}), \
             patch('torch.cuda.synchronize'),patch('torch.cuda.reset_peak_memory_stats'), \
             patch('torch.cuda.max_memory_allocated',return_value=123),patch('torch.cuda.max_memory_reserved',return_value=456), \
             patch('torch.cuda.empty_cache'),patch.object(module,'atomic_document',side_effect=atomic_fault):
            result=runner.run(args.stage,execute=True,resume=args.resume)
        print(json.dumps(result),flush=True)
        assert not torch.cuda.is_initialized()
        return 0
    except StagePaused as error:
        print(json.dumps({'status':'paused','cursor':error.receipt['cursor']}),flush=True)
        assert not torch.cuda.is_initialized()
        return 3
    except Exception as error:
        print(type(error).__name__+': '+str(error),file=sys.stderr,flush=True)
        return 2


if __name__ == '__main__':raise SystemExit(main())
