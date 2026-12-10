"""Kiểm GPU trước train: tiến trình riêng và câu validation dài; không train chính/test."""

import argparse
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))

from core9.phase01.holdout_reader import _safe_path
from core9.phase01.storage import PipelineError, canonical, digest, immutable_bytes
from core9.phase02.backend import _ready, _workspace, prepare_runner, require_review_ids
from core9.phase02.checkpoint import CheckpointStore, byte_hash, decode, writer_lock
from core9.phase02.configuration import load_config
from core9.phase02.preflight import _equal_state, require_gpu_preflight


def checkpoint(workspace):
    run = decode(workspace.path('run.json').read_bytes())
    if run.get('kind') != 'teacher_preflight_run':
        raise PipelineError('Chỉ đọc run kiểm khả thi, không nhận train chính')
    return CheckpointStore(workspace, run['binding']).load_latest()


def sample_trace(workspace):
    rows = [decode(line) for path in workspace.path('events').glob('*.jsonl')
            for line in path.read_bytes().splitlines()]
    micro = sorted((row for row in rows if row['event'] == 'micro_batch'),
                   key=lambda row: row['state']['micro_batches'])
    if [row['state']['micro_batches'] for row in micro] != list(range(1, 17)):
        raise PipelineError('Trace lặp hoặc thiếu micro-batch của probe16mẫu')
    return [row['sample_id'] for row in micro]


def check_resume(args, root, config, proof, output):
    from core9.phase02.torch_engine import load_tensors
    workspace = _workspace(root, config, args.run_id)
    with writer_lock(workspace):
        if args.stage == 'compare':
            if not args.reference_run_id:
                raise PipelineError('Cần reference-run-id của run liên tục')
            reference = _workspace(root, config, args.reference_run_id)
            with writer_lock(reference):
                _, first_manifest, first = checkpoint(reference)
                pointer, second_manifest, second = checkpoint(workspace)
                checks = {role: _equal_state(load_tensors(first[role]), load_tensors(second[role]))
                          for role in ('adapter_weights', 'optimizer', 'scheduler', 'scaler', 'rng')}
                checks['sampler'] = decode(first['sampler']) == decode(second['sampler'])
                checks['cursor'] = first_manifest['cursor'] == second_manifest['cursor']
                checks['engine_identity'] = first['adapter_config'] == second['adapter_config']
                checks['recipe'] = first['run_config'] == second['run_config']
                trace = sample_trace(workspace)
                checks['sample_order'] = trace == sample_trace(reference)
                checks['coverage'] = len(set(trace)) == 16 and set(trace) == set(proof['selected_train_ids'])
                paused = decode((output / 'pause.json').read_bytes())
                resumed = decode((output / 'resume.json').read_bytes())
                checks['separate_processes'] = paused['pid'] != resumed['pid']
                checks['resume_restored_all_roles'] = all(resumed['reload_roles_equal'].values())
                result = {'kind': 'phase02-cross-process-resume', 'status': 'passed' if all(checks.values()) else 'failed',
                          'checks': checks, 'checkpoint': pointer, 'cursor': second_manifest['cursor'],
                          'sample_ids': trace, 'pause_pid': paused['pid'], 'resume_pid': resumed['pid'],
                          'teacher_trained': False, 'main_training_run': False}
                immutable_bytes(output / 'compare.json', canonical(result))
                if not all(checks.values()):
                    raise PipelineError('Đối chiếu run liên tục/resume không khớp: ' +
                                        ', '.join(key for key, value in checks.items() if not value))
                return result

        if args.stage != 'resume' and workspace.path('run.json').exists():
            raise PipelineError('Run đã có, không ghi đè/reset')
        runner = prepare_runner(root, config, run_id=args.run_id, audit_ref=proof['audit_ref'],
                                audit_sha256=proof['audit_sha256'], execute=True, workspace=workspace,
                                purpose='gpu_preflight', probe_ids=proof['selected_train_ids'])
        reload_equal = {}
        restored_cursor = None
        if args.stage == 'pause':
            runner.observer = lambda current, state: current.pause() if state['optimizer_step'] == 1 else None
        if args.stage == 'resume':
            runner._restore()
            _, manifest, files = checkpoint(workspace)
            restored_cursor = manifest['cursor']
            if restored_cursor['optimizer_step'] != 1 or restored_cursor['next_sample_index'] != 8:
                raise PipelineError('Resume cần checkpoint pause đúng update1/micro8')
            captured = runner.engine.capture()
            reload_equal = {role: _equal_state(load_tensors(files[role]), load_tensors(captured[role]))
                            for role in ('adapter_weights', 'optimizer', 'scheduler', 'scaler', 'rng')}
            if not all(reload_equal.values()):
                raise PipelineError('State vừa nạp ở process mới khác checkpoint')
        state = runner.run(resume=args.stage == 'resume')
        expected = ('paused', 1, 8) if args.stage == 'pause' else ('training_completed', 2, 16)
        if (state['status'], state['optimizer_step'], state['micro_batches']) != expected or state['teacher_trained']:
            raise PipelineError('Probe sai trạng thái/counters/purpose')
        pointer, manifest, _ = checkpoint(workspace)
        result = {'kind': 'phase02-resume-worker', 'stage': args.stage, 'pid': os.getpid(),
                  'status': state['status'], 'cursor': manifest['cursor'], 'micro_batches': state['micro_batches'],
                  'checkpoint': pointer, 'reload_roles_equal': reload_equal, 'restored_cursor': restored_cursor,
                  'config_sha256': digest(config), 'teacher_trained': False, 'main_training_run': False}
        immutable_bytes(output / (args.stage + '.json'), canonical(result))
        return result


def check_long_validation(root, config, output):
    import torch
    from core9.phase02.dataset import load_split
    from core9.phase02.local_model import load_teacher
    from core9.phase02.tokenization import Seq2SeqCollator, translation_examples
    from core9.phase02.validation import generate_sample

    # Validation được đọc riêng, không gộp vào data/sampler của kiểm resume train.
    examples = translation_examples(load_split(root, config, split='validation', usage='baseline_validation')['records'])
    require_review_ids(root, config, examples)
    model, tokenizer, _ = load_teacher(root, config, adapted=False)
    collator = Seq2SeqCollator(tokenizer, source_limit=config['training']['source_max_tokens'],
                             target_limit=config['training']['target_max_tokens'])
    longest = {}
    for sample in examples:
        length = len(tokenizer(sample['source'], truncation=False)['input_ids'])
        key = (sample['group'], sample['direction'])
        if key not in longest or length > longest[key][0]:
            longest[key] = (length, sample['pair_id'])
    pairs = {pair_id for _, pair_id in longest.values()}
    selected = [sample for sample in examples if sample['pair_id'] in pairs]
    model.eval()
    torch.cuda.reset_peak_memory_stats(config['runtime']['device'])
    predictions = []
    started = time.monotonic()
    for sample in selected:
        length = len(tokenizer(sample['source'], truncation=False)['input_ids'])
        prediction = generate_sample(model, tokenizer, collator, sample, config['evaluation']['decoding'])
        predictions.append({key: sample[key] for key in ('sample_id', 'pair_id', 'group', 'direction')})
        predictions[-1].update(source_tokens=length, raw_prediction=prediction, split='validation')
        print(f'[long-validation] {len(predictions)}/{len(selected)} source_tokens={length}', flush=True)
    raw = b''.join(canonical(row) + b'\n' for row in predictions)
    immutable_bytes(output / 'long-validation-predictions.jsonl', raw)
    result = {'kind': 'phase02-long-validation-feasibility', 'status': 'passed', 'count': len(predictions),
              'max_source_tokens': max(row['source_tokens'] for row in predictions),
              'selected_longest_per_stratum': [{'group': key[0], 'direction': key[1], 'source_tokens': value[0],
                                               'pair_id': value[1]} for key, value in sorted(longest.items())],
              'config_sha256': digest(config), 'predictions_sha256': byte_hash(raw),
              'peak_allocated_bytes': torch.cuda.max_memory_allocated(config['runtime']['device']),
              'peak_reserved_bytes': torch.cuda.max_memory_reserved(config['runtime']['device']),
              'wall_seconds': time.monotonic() - started, 'model_adapted': False, 'test_read': False,
              'purpose': 'validation_resource_probe_not_quality_selection'}
    immutable_bytes(output / 'long-validation.json', canonical(result))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage', required=True, choices=('continuous', 'pause', 'resume', 'compare', 'long-validation'))
    parser.add_argument('--project-root', type=Path, required=True)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--evidence-ref', required=True)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--reference-run-id')
    parser.add_argument('--preflight-ref', required=True)
    parser.add_argument('--preflight-sha256', required=True)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args()
    try:
        if not args.execute:
            raise PipelineError('EXECUTION_DISABLED: cần --execute trước đọc config/model/dataset')
        root = args.project_root.resolve()
        config = load_config(args.config)
        _ready(config, True, train=True)
        output = _safe_path(root, args.evidence_ref, prefix='artifacts/phase02')
        output.mkdir(parents=True, exist_ok=True)
        report_name = 'long-validation.json' if args.stage == 'long-validation' else args.stage + '.json'
        if (output / report_name).exists():
            raise PipelineError('Report đã có, không ghi đè hoặc giả chạy lại')
        proof = require_gpu_preflight(root, config, args.preflight_ref, args.preflight_sha256)
        if args.stage == 'long-validation':
            from core9.phase02.backend import _workspace
            workspace = _workspace(root, config, args.run_id)
            with writer_lock(workspace):
                result = check_long_validation(root, config, output)
        else:
            result = check_resume(args, root, config, proof, output)
        print(canonical(result).decode('utf-8'), flush=True)
        return 0
    except (ValueError, OSError, RuntimeError, ImportError) as error:
        print(canonical({'status': 'failed', 'error': str(error), 'operation_complete': False}).decode('utf-8'), flush=True)
        return 2


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    raise SystemExit(main())
