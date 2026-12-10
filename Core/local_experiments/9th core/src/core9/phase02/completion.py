"""Các bước sau train; chỉ chạy khi người dùng gọi lệnh riêng với --execute.

Không tự chọn teacher theo điểm số hoặc dùng test để lựa chọn. Release theo quyết định
original và báo chênh lệch; file exact cũ giữ nguyên, không đổi accepted thành true.
"""

import csv
import gc
import io
import json
import os
from pathlib import Path
import uuid

from core9.phase01.storage import PipelineError, canonical, checked_document, digest, immutable_bytes
from .checkpoint import byte_hash, decode, writer_lock
from .configuration import DIRECTIONS, COMPLETION_COMMANDS as COMMANDS
from .local_model import file_sha256
from .validation import corpus_metrics, read_validation_artifact


def need(condition, message):
    if not condition:
        raise PipelineError(message)


def publish(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    document = {**payload, 'content_sha256': digest(payload)}
    immutable_bytes(path, canonical(document))
    return document


def document(path):
    return checked_document(decode(path.read_bytes()))


def pin(ws, ref):
    return {'ref': ref, 'sha256': file_sha256(ws.path(ref))}


def pinned_document(ws, record):
    path = ws.path(record['ref'])
    need(file_sha256(path) == record['sha256'], 'Bằng chứng khác hash: ' + record['ref'])
    return document(path)


def checked_rows(ws, ref, config, examples, checkpoint, *, split='validation', test_input_policy=None):
    """Kiểm membership/thứ tự, reference và tính lại metric, không chỉ tin report."""
    from .backend import _validation_binding
    identity = {'binding': {**_validation_binding(config, checkpoint), 'split': split},
                'examples_sha256': digest(examples), 'decoding': config['evaluation']['decoding'],
                'metric_config': config['evaluation'],
                'prefix_policy': 'remove-leading-language-colon-one-space-only'}
    if test_input_policy is not None:
        need(split == 'test', 'Test input policy không dùng cho validation/train')
        identity['binding']['test_input_policy'] = test_input_policy
    folder = ws.path(ref).parent
    report, report_hash = read_validation_artifact(folder, expected_identity=identity,
                                                  expected_kind='phase02-' + split)
    rows = [decode(line) for line in (folder / 'predictions.jsonl').read_bytes().splitlines()]
    from .validation import remove_prefix
    need(len(rows) == len(examples), 'Report không phủ đủ split')
    for row, sample in zip(rows, examples):
        language = 'vi' if sample['direction'] == 'en_to_vi' else 'en'
        need(all(row.get(k) == sample[k] for k in ('sample_id', 'pair_id', 'group', 'direction'))
             and row.get('reference') == remove_prefix(sample['target'], language)
             and row.get('prediction') == remove_prefix(row['raw_prediction'], language),
             'Predictions khác membership/thứ tự/reference hoặc policy prefix')
    need(report['metrics'] == corpus_metrics(rows, config['evaluation']), 'Metric tính lại không khớp')
    return report, rows, report_hash


def checked_checkpoint(ws, config, pointer):
    """Xác minh toàn bộ resume checkpoint nhưng chỉ nạp adapter khi merge."""
    from .contracts import validate_resume_manifest
    run = decode(ws.path('run.json').read_bytes())
    need(run.get('kind') == 'teacher_lora_run'
         and digest(run['recipe']) == run['binding']['run_config_sha256'], 'Run/recipe binding sai')
    need(run.get('recipe', {}).get('engine', {}).get('pins', {}).get('teacher_config_sha256') == digest(config),
         'Run khác cấu hình teacher đã pin')
    folder = ws.path(pointer['ref'])
    need(folder.parent == ws.path('checkpoints') and not folder.name.startswith('.'), 'Không phải checkpoint đã công bố')
    manifest_path = ws.path(folder / 'manifest.json')
    need(file_sha256(manifest_path) == pointer['sha256'], 'Manifest checkpoint khác hash')
    manifest = decode(manifest_path.read_bytes())
    validate_resume_manifest(manifest, run['binding'])
    need(run['binding']['run_id'] == ws.run_id
         and run['binding']['base_revision'] == config['model']['revision']
         and run['binding']['tokenizer_revision'] == config['model']['tokenizer_revision']
         and run['binding']['dataset_manifest_sha256'] == config['dataset']['manifest_sha256'], 'Checkpoint sai run/model/dataset')
    for role, record in manifest['files'].items():
        path = ws.path(folder / record['ref'])
        need(path.parent == folder and path.stat().st_size <= ws.checkpoint_file_limit
             and file_sha256(path) == record['sha256'], 'Checkpoint sai file/hash: ' + role)
    need(decode((folder / manifest['files']['run_config']['ref']).read_bytes()) == run['recipe'], 'Checkpoint sai recipe')
    need(decode((folder / manifest['files']['adapter_config']['ref']).read_bytes()) == run['recipe']['engine'],
         'Checkpoint sai identity adapter')
    cursor = manifest['cursor']
    planned = run['recipe']['engine']['pins']['planned_updates']
    need(cursor == {'epoch_index': config['training']['max_epochs'], 'optimizer_step': planned,
                    'next_sample_index': 0, 'accumulation_step': 0}, 'Chưa hoàn thành đủ train/epoch')
    from .dataset import read_handoff_metadata
    metadata, _ = read_handoff_metadata(ws.project_root, config)
    samples = sum(metadata['counts']['train'].values()) * 2
    need(planned == ((samples + 7) // 8) * config['training']['max_epochs'], 'Số update không khớp train đã pin')
    progress_state = decode((folder / manifest['files']['progress']['ref']).read_bytes())
    sampler = decode((folder / manifest['files']['sampler']['ref']).read_bytes())
    need(progress_state['micro_batches'] == samples * config['training']['max_epochs']
         and progress_state['optimizer_step'] == planned and sampler['cursor'] == 0 and sampler['order'] == [],
         'Checkpoint thiếu coverage/cursor train cuối epoch')
    return manifest, folder


def candidate(ws, root, config):
    from .backend import require_review_ids
    from .dataset import load_split
    from .tokenization import translation_examples
    examples = translation_examples(load_split(root, config, split='validation', usage='selection')['records'])
    review_ids = require_review_ids(root, config, examples)['sample_ids']
    status = decode(ws.path('status.json').read_bytes())
    need(status.get('status') == 'training_completed' and status.get('teacher_trained') is True
         and status.get('purpose') == 'train', 'Chưa có train chính hoàn tất; không chọn từ preflight')
    record = status['validation_reports'][str(config['training']['max_epochs'])]
    report = document(ws.path(record['ref']))
    checkpoint = report['identity']['binding']['checkpoint']
    manifest, _ = checked_checkpoint(ws, config, checkpoint)
    adapted, rows, report_hash = checked_rows(ws, record['ref'], config, examples, checkpoint)
    need(report_hash == record['report_sha256'], 'Validation khác report trong trạng thái train')
    baseline_ref = 'evaluation/validation/baseline/report.json'
    baseline, base_rows, base_hash = checked_rows(ws, baseline_ref, config, examples, 'pretrained')
    evidence = {'config_sha256': digest(config), 'checkpoint': checkpoint,
                'adapter_sha256': manifest['files']['adapter_weights']['sha256'],
                'baseline': {'ref': baseline_ref, 'sha256': base_hash},
                'validation': {'ref': record['ref'], 'sha256': report_hash},
                'review_ids_sha256': config['evaluation']['review_ids_sha256']}
    return evidence, examples, review_ids, baseline, adapted, base_rows, rows


def review_prepare(ws, root, config):
    evidence, examples, ids, baseline, adapted, base_rows, rows = candidate(ws, root, config)
    folder = ws.path('review')
    need(not folder.exists(), 'Đã có folder review; giữ draft và bằng chứng hiện có')
    folder.mkdir()
    b = {p['sample_id']: p for p in base_rows}; a = {p['sample_id']: p for p in rows}
    source = {p['sample_id']: p for p in examples}
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=['sample_id', 'group', 'direction', 'source',
                                              'reference', 'baseline', 'candidate', 'cap_hit'])
    writer.writeheader()
    for key in ids:
        writer.writerow({'sample_id': key, 'group': a[key]['group'], 'direction': a[key]['direction'],
                         'source': source[key]['source'], 'reference': a[key]['reference'],
                         'baseline': b[key]['prediction'], 'candidate': a[key]['prediction'], 'cap_hit': a[key]['cap_hit']})
    immutable_bytes(folder / 'comparison.csv', ('\ufeff' + stream.getvalue()).encode('utf-8'))
    immutable_bytes(folder / 'draft.json', (json.dumps({'schema_version': 1, 'evidence': evidence,
        'decision': 'pending', 'reviewer': '', 'reason': '',
        'items': [{'sample_id': key, 'verdict': 'pending', 'note': ''} for key in ids]}, ensure_ascii=False, indent=2)+'\n').encode('utf-8'))
    publish(folder / 'metrics.json', {'baseline': baseline['metrics'], 'candidate': adapted['metrics'],
        'generation_statistics': {'baseline': baseline['generation_statistics'], 'candidate': adapted['generation_statistics']}})
    return {'review_draft': 'review/draft.json', 'comparison': 'review/comparison.csv', 'selected': False}


def select(ws, root, config):
    evidence, _, ids, *_ = candidate(ws, root, config)
    review = decode(ws.path('review/draft.json').read_bytes())
    need(set(review) == {'schema_version', 'evidence', 'decision', 'reviewer', 'reason', 'items'}
         and type(review['schema_version']) is int and review['schema_version'] == 1
         and review['evidence'] == evidence, 'Review sai schema hoặc không bind đúng candidate')
    need(review['decision'] in ('accept', 'reject') and isinstance(review['reviewer'], str)
         and review['reviewer'].strip() and isinstance(review['reason'], str) and review['reason'].strip(),
         'Cần quyết định, tên người review và lý do sau khi đọc metric theo hướng/group')
    need(isinstance(review['items'], list) and len(review['items']) == len(ids), 'Review chưa đủ mẫu đã pin')
    for item, key in zip(review['items'], ids):
        need(set(item) == {'sample_id', 'verdict', 'note'} and item['sample_id'] == key
             and item['verdict'] in ('acceptable', 'problem') and isinstance(item['note'], str) and item['note'].strip(),
             'Cần nhận xét từng mẫu review; không tự điền PASS')
    need(review['decision'] == 'accept', 'Người review từ chối candidate; dừng trước merge')
    return publish(ws.path('release/selection.json'), {'kind': 'phase02-selection', 'schema_version': 1,
        'run_id': ws.run_id, 'evidence': evidence, 'review': review})


def selection(ws, root, config):
    selected = document(ws.path('release/selection.json'))
    current = candidate(ws, root, config)[0]
    need(selected.get('kind') == 'phase02-selection' and selected['run_id'] == ws.run_id
         and selected['evidence'] == current and selected['review']['evidence'] == current
         and selected['review']['decision'] == 'accept', 'Selection không khớp bằng chứng hiện tại')
    return selected


def snapshot_files(folder):
    """Manifest không bao gồm chính nó; cấm symlink và file ngoài folder."""
    need(folder.is_dir() and not folder.is_symlink(), 'Snapshot không phải thư mục thật')
    result = {}
    from core9.phase01.holdout_reader import _no_reparse
    _no_reparse(folder)
    for path in sorted(folder.rglob('*')):
        _no_reparse(path)
        need(not path.is_symlink() and path.resolve().is_relative_to(folder.resolve()), 'Snapshot chứa liên kết ngoài')
        if path.is_file() and path != folder / 'artifact.json':
            result[path.relative_to(folder).as_posix()] = {'bytes': path.stat().st_size, 'sha256': file_sha256(path)}
    need('config.json' in result and ('model.safetensors' in result or 'model.safetensors.index.json' in result)
         and 'tokenizer_config.json' in result, 'Thiếu model/tokenizer độc lập')
    need(not any('adapter' in name.lower() for name in result), 'Snapshot merged còn adapter')
    return result


def verify_snapshot(ws, config):
    folder = ws.path(ws.release_ref('teacher-merged'))
    value = document(folder / 'artifact.json')
    need(value.get('kind') == 'phase02-merged-model' and value['config_sha256'] == digest(config)
         and value['files'] == snapshot_files(folder), 'Merged snapshot sai hash hoặc có file thừa')
    need(value['selection'] == pin(ws, 'release/selection.json'), 'Merged snapshot sai selection')
    if ws.release_variant == 'merge-a':
        from .merge_export import MERGE_A_POLICY
        need(value.get('release_variant') == 'merge-a' and value.get('merge_policy') == MERGE_A_POLICY,
             'Snapshot không thuộc policy merge A')
    else:
        need(value.get('release_variant', 'original') == 'original' and 'merge_policy' not in value,
             'Snapshot khác nhánh release original')
    model_config = decode((folder / 'config.json').read_bytes())
    need(model_config.get('model_type') == 't5', 'Merged snapshot không phải T5')
    # Không cho loader đọc đường dẫn shard hoặc tokenizer bên ngoài snapshot.
    for name in ('model.safetensors.index.json',):
        if (folder / name).exists():
            for shard in decode((folder / name).read_bytes())['weight_map'].values():
                need(shard in value['files'] and Path(shard).name == shard, 'Shard ngoài snapshot')
    tokenizer_config = decode((folder / 'tokenizer_config.json').read_bytes())
    for key in ('tokenizer_file', 'vocab_file', 'special_tokens_map_file', 'added_tokens_file'):
        ref = tokenizer_config.get(key)
        need(ref is None or (ref in value['files'] and Path(ref).name == ref), 'Tokenizer trỏ ngoài snapshot')
    need(not model_config.get('auto_map') and not tokenizer_config.get('auto_map'), 'Không dùng remote code')
    return value, folder


def merge(ws, root, config):
    selected = selection(ws, root, config)
    manifest, checkpoint_folder = checked_checkpoint(ws, config, selected['evidence']['checkpoint'])
    target = ws.path(ws.release_ref('teacher-merged'))
    need(not target.exists(), 'Merged snapshot đã có; không ghi đè')
    from .local_model import load_teacher
    from .torch_engine import load_tensors, require_finite
    import torch
    from peft import get_peft_model_state_dict, set_peft_model_state_dict
    model, tokenizer, _ = load_teacher(root, config, adapted=True)
    try:
        weights = load_tensors((checkpoint_folder / manifest['files']['adapter_weights']['ref']).read_bytes())
        expected = get_peft_model_state_dict(model)
        need(set(weights) == set(expected) and all(weights[k].shape == expected[k].shape
             and weights[k].dtype == expected[k].dtype for k in expected), 'Adapter sai key/shape/dtype')
        require_finite(weights, 'selected adapter')
        result = set_peft_model_state_dict(model, weights)
        restored = get_peft_model_state_dict(model)
        need(not result.unexpected_keys and all(torch.equal(restored[k].cpu(), v)
             for k, v in weights.items()), 'Adapter nạp lại không khớp')
        model.eval()
        if ws.release_variant == 'merge-a':
            from .merge_export import merge_fp32_add_once
            merged = merge_fp32_add_once(model)
        else:
            merged = model.merge_and_unload(safe_merge=True)
        need(not any('lora_' in key for key in merged.state_dict()), 'Merged còn trọng số LoRA')
        for parameter in merged.parameters():
            require_finite(parameter, 'merged weights')
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name('.pending-merge-' + uuid.uuid4().hex)
        temporary.mkdir()
        merged.save_pretrained(temporary, safe_serialization=True)
        tokenizer.save_pretrained(temporary)
        # HF có thể ghi đường dẫn gốc vào tokenizer_file; lưu đường dẫn nội bộ tương ứng.
        tokenizer_path = temporary / 'tokenizer_config.json'
        token_config = decode(tokenizer_path.read_bytes())
        for key in ('tokenizer_file', 'vocab_file', 'special_tokens_map_file', 'added_tokens_file'):
            value = token_config.get(key)
            if value:
                name = Path(value).name
                need((temporary / name).is_file(), 'Tokenizer export chưa độc lập: ' + key)
                token_config[key] = name
        tokenizer_path.write_bytes(canonical(token_config))
        metadata = {}
        if ws.release_variant == 'merge-a':
            from .merge_export import MERGE_A_POLICY
            metadata = {'release_variant': 'merge-a', 'merge_policy': MERGE_A_POLICY}
        publish(temporary / 'artifact.json', {'schema_version': 1, 'kind': 'phase02-merged-model',
            'config_sha256': digest(config), 'selection': pin(ws, 'release/selection.json'),
            'files': snapshot_files(temporary), **metadata})
        os.rename(temporary, target)
        verify_snapshot(ws, config)
        return pin(ws, ws.release_ref('teacher-merged/artifact.json'))
    finally:
        del model
        gc.collect()
        import torch
        torch.cuda.empty_cache()


def load_merged(ws, config):
    _, folder = verify_snapshot(ws, config)
    import torch
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
    need(torch.cuda.is_available() and torch.version.cuda is not None, 'Recipe cần CUDA; không fallback')
    device = torch.device(config['runtime']['device']); torch.cuda.set_device(device)
    torch.random.default_generator.manual_seed(config['training']['seed'])
    torch.cuda.manual_seed(config['training']['seed'])
    model = AutoModelForSeq2SeqLM.from_pretrained(folder, local_files_only=True,
        trust_remote_code=False, torch_dtype=torch.float16).to(device)
    tokenizer = AutoTokenizer.from_pretrained(folder, local_files_only=True, trust_remote_code=False)
    need(model.config.model_type == 't5' and model.config.pad_token_id == tokenizer.pad_token_id
         and model.config.eos_token_id == tokenizer.eos_token_id and len(tokenizer) <= model.config.vocab_size,
         'Merged model/tokenizer không tương thích')
    model.requires_grad_(False); model.config.use_cache = False
    from .torch_engine import require_finite
    for parameter in model.parameters():
        require_finite(parameter, 'reloaded merged weights')
    return model, tokenizer


def compare_exact(reference, actual, reference_rows, actual_rows):
    need(reference['identity']['decoding'] == actual['identity']['decoding']
         and reference['identity']['metric_config'] == actual['identity']['metric_config']
         and reference['identity']['examples_sha256'] == actual['identity']['examples_sha256'],
         'Không thể so merge với cấu hình hoặc membership khác')
    differences = [a.get('sample_id') for a, b in zip(reference_rows, actual_rows) if a != b]
    if len(reference_rows) != len(actual_rows):
        differences.append('COUNT_MISMATCH')
    metric_equal = reference['metrics'] == actual['metrics']
    statistics_equal = reference['generation_statistics'] == actual['generation_statistics']
    return {'policy': 'exact-predictions-and-metrics', 'accepted': not differences and metric_equal and statistics_equal,
            'different_sample_ids': differences, 'metrics_equal': metric_equal, 'generation_statistics_equal': statistics_equal}


def verify_merged_validation(ws, root, config):
    selected = selection(ws, root, config)
    verify_snapshot(ws, config)
    from .backend import _validation_binding, _collator
    from .dataset import load_split
    from .tokenization import translation_examples
    from .validation import evaluate_validation
    examples = translation_examples(load_split(root, config, split='validation', usage='validation')['records'])
    model, tokenizer = load_merged(ws, config)
    try:
        evaluate_validation(model, tokenizer, _collator(tokenizer, config), examples,
            output_dir=ws.path(ws.merged_validation_ref),
            binding=_validation_binding(config, pin(ws, ws.release_ref('teacher-merged/artifact.json'))),
            decoding=config['evaluation']['decoding'], metric_config=config['evaluation'],
            on_progress=lambda done, total: progress('merged-validation-a' if ws.release_variant == 'merge-a'
                                                   else 'merged-validation', done, total, config))
    finally:
        del model; gc.collect()
        import torch
        torch.cuda.empty_cache()
    legacy, reference, actual, before, after = comparison_details(ws, root, config, selected, examples)
    # Giữ format legacy để đọc lại evidence cũ. Flag exact không còn là gate release.
    publish(ws.path(ws.release_ref('merge-verification.json')), legacy)
    from .release_policy import difference_summary
    return {'artifact': legacy['artifact'], 'validation': legacy['validation'],
            'summary': difference_summary(reference, actual, before, after)}


def comparison(ws, root, config, selected=None, examples=None):
    """Đối chiếu legacy để xác minh bytes/evidence cũ; không dùng accepted làm gate."""
    return comparison_details(ws, root, config, selected, examples)[0]


def comparison_details(ws, root, config, selected=None, examples=None):
    from .dataset import load_split
    from .tokenization import translation_examples
    selected = selected or selection(ws, root, config)
    examples = examples or translation_examples(load_split(root, config, split='validation', usage='validation')['records'])
    adapted_ref = selected['evidence']['validation']['ref']
    adapted, rows, _ = checked_rows(ws, adapted_ref, config, examples, selected['evidence']['checkpoint'])
    merged_ref = ws.merged_validation_ref + '/report.json'
    merged, merged_rows, merged_hash = checked_rows(ws, merged_ref, config, examples, pin(ws, ws.release_ref('teacher-merged/artifact.json')))
    legacy = {'schema_version': 1, 'kind': 'phase02-merge-verification', 'run_id': ws.run_id,
        'config_sha256': digest(config), 'selection': pin(ws, 'release/selection.json'),
        'artifact': pin(ws, ws.release_ref('teacher-merged/artifact.json')),
        'validation': {'ref': merged_ref, 'sha256': merged_hash},
        'comparison': compare_exact(adapted, merged, rows, merged_rows)}
    return legacy, adapted, merged, rows, merged_rows


def release_comparison(ws, root, config):
    """Tính lại bằng evidence thật, ràng buộc đúng quyết định original của chủ dự án."""
    from .release_policy import checked_decision, difference_summary
    need(ws.release_variant == 'original', 'Release chỉ chọn original; A là phương án phụ')
    selected = selection(ws, root, config)
    verify_snapshot(ws, config)
    legacy, reference, actual, before, after = comparison_details(ws, root, config, selected)
    legacy_ref = 'release/merge-verification.json'
    need(document(ws.path(legacy_ref)) == legacy, 'Bằng chứng đối chiếu legacy bị sửa hoặc sai report')
    expected = {'run_id': ws.run_id, 'release_variant': 'original', 'config_sha256': digest(config),
                'selection': pin(ws, 'release/selection.json'), 'artifact': legacy['artifact'],
                'reference_validation': selected['evidence']['validation'],
                'merged_validation': legacy['validation'], 'legacy_verification': pin(ws, legacy_ref)}
    _, decision_pin = checked_decision(ws, expected)
    return {'schema_version': 1, 'kind': 'phase02-merge-comparison', **expected,
            'release_decision': decision_pin,
            'summary': difference_summary(reference, actual, before, after)}


def prepare_release(ws, root, config):
    """Chỉ CPU/file validation đã có; không generate hoặc mở corpus test."""
    value = release_comparison(ws, root, config)
    publish(ws.path('release/merge-comparison.json'), value)
    return {'merge_comparison': pin(ws, 'release/merge-comparison.json'),
            'selected_variant': 'original', **{key: value['summary']['outputs'][key]
                for key in ('count', 'different_text_count', 'different_text_percent')},
            'model_loaded': False, 'test_opened': False,
            'next_action': 'freeze', 'automatic_next_action': False}


def freeze_payload(ws, root, config):
    need(ws.release_variant == 'original', 'Freeze chỉ chọn original; A là phương án phụ')
    selected = selection(ws, root, config)
    artifact, _ = verify_snapshot(ws, config)
    proof = document(ws.path('release/merge-comparison.json'))
    need(proof == release_comparison(ws, root, config), 'Báo cáo chênh lệch/quyết định khác bằng chứng thật')
    identities = {'selected_adapter_sha256': selected['evidence']['adapter_sha256'],
        'merged_artifact_sha256': file_sha256(ws.path(ws.release_ref('teacher-merged/artifact.json'))),
        'tokenizer_artifact_sha256': digest({k: v for k, v in artifact['files'].items()
            if k.startswith(('tokenizer', 'special_tokens', 'added_tokens', 'spiece'))}),
        'inference_config_sha256': digest(config['evaluation']['decoding']),
        'metric_config_sha256': digest(config['evaluation'])}
    from .contracts import COMPARISON_POLICY
    value = {'schema_version': 2, 'kind': 'teacher_merged_freeze', 'run_id': ws.run_id,
        'base_revision': config['model']['revision'], 'directions': list(DIRECTIONS), **identities,
        'release_variant': 'original', 'policy': COMPARISON_POLICY,
        'release_decision': proof['release_decision'], 'merge_comparison': pin(ws, 'release/merge-comparison.json'),
        'validation_verification': {'split': 'validation', 'status': 'compared', 'run_id': ws.run_id,
            'base_revision': config['model']['revision'], 'report_sha256': proof['merged_validation']['sha256'], **identities}}
    from .contracts import validate_test_gate
    validate_test_gate(value)
    return value


def freeze(ws, root, config):
    return publish(ws.path(ws.release_ref('freeze.json')), freeze_payload(ws, root, config))


def verify_freeze(ws, root, config):
    frozen = document(ws.path(ws.release_ref('freeze.json')))
    need(frozen == freeze_payload(ws, root, config), 'Freeze không khớp artifact/config/bằng chứng thực')
    return frozen


def progress(stage, done, total, config):
    if done % config['operations']['logging_updates'] == 0 or done == total:
        print(f'[{stage}] {done}/{total}', flush=True)


def test(ws, root, config, *, test_protocol=None):
    from .dataset import load_frozen_test
    from .tokenization import translation_examples
    from .backend import _collator, _validation_binding
    from .validation import evaluate_test
    from .local_model import load_teacher
    from . import test_policy as policy
    policy.require_protocol(ws, test_protocol)
    # Reader tự xác minh freeze và file thật trước khi mở test; metadata giả không đủ.
    loaded = load_frozen_test(root, config, run_id=ws.run_id, release_variant=ws.release_variant,
                              test_protocol=test_protocol)
    examples = translation_examples(loaded['records'])
    input_policy = loaded.get('test_input_policy')
    frozen_pin = pin(ws, policy.FREEZE_REF if test_protocol else ws.release_ref('freeze.json'))
    reports = {}
    for name in ('baseline', 'merged'):
        verify_freeze(ws, root, config)
        if test_protocol: policy.verify_test_freeze(ws, config)
        model, tokenizer = (load_merged(ws, config) if name == 'merged' else load_teacher(root, config, adapted=False)[:2])
        checkpoint = frozen_pin if name == 'merged' else 'pretrained'
        try:
            if input_policy:
                from .tokenization import Seq2SeqCollator
                collator = Seq2SeqCollator(tokenizer, source_limit=input_policy['source_max_tokens'])
            else:
                collator = _collator(tokenizer, config)
            binding = {**_validation_binding(config, checkpoint), 'split':'test'}
            if input_policy: binding['test_input_policy'] = input_policy
            evaluate_test(model, tokenizer, collator, examples,
                output_dir=ws.path(policy.output_ref(name) if test_protocol else ws.test_ref(name)),
                binding=binding,
                decoding=config['evaluation']['decoding'], metric_config=config['evaluation'],
                on_progress=lambda done, total: progress('test-' + name, done, total, config))
        finally:
            del model; gc.collect()
            import torch
            torch.cuda.empty_cache()
        ref = (policy.output_ref(name) if test_protocol else ws.test_ref(name)) + '/report.json'
        checked_rows(ws, ref, config, examples, checkpoint, split='test', test_input_policy=input_policy)
        reports[name] = pin(ws, ref)
    verify_freeze(ws, root, config)
    if test_protocol: policy.verify_test_freeze(ws, config)
    extra = {'test_protocol':test_protocol} if test_protocol else {}
    return publish(ws.path(policy.SUMMARY_REF if test_protocol else ws.release_ref('test-summary.json')),
        {'schema_version': 2 if test_protocol else 1, 'kind': 'phase02-final-test', **extra,
        'run_id': ws.run_id, 'freeze': frozen_pin, 'reports': reports, 'count_per_model': len(examples),
        'selection_after_test': False})


def handoff(ws, root, config, *, test_protocol=None):
    from . import test_policy as policy
    policy.require_protocol(ws, test_protocol)
    verify_freeze(ws, root, config)
    if test_protocol: policy.verify_test_freeze(ws, config)
    summary = document(ws.path(policy.SUMMARY_REF if test_protocol else ws.release_ref('test-summary.json')))
    need(summary.get('kind') == 'phase02-final-test' and summary['run_id'] == ws.run_id
         and summary['freeze'] == pin(ws, policy.FREEZE_REF if test_protocol else ws.release_ref('freeze.json'))
         and summary.get('test_protocol') == test_protocol and summary['selection_after_test'] is False,
         'Test summary không bind freeze')
    from .dataset import load_frozen_test
    from .tokenization import translation_examples
    loaded = load_frozen_test(root, config, run_id=ws.run_id, release_variant=ws.release_variant,
                              test_protocol=test_protocol)
    examples = translation_examples(loaded['records'])
    need(summary['count_per_model'] == len(examples) and set(summary['reports']) == {'baseline', 'merged'}, 'Test chưa đầy đủ')
    for name, record in summary['reports'].items():
        need(record == pin(ws, (policy.output_ref(name) if test_protocol else ws.test_ref(name)) + '/report.json'), 'Sai test report pin')
        checked_rows(ws, record['ref'], config, examples,
                     summary['freeze'] if name == 'merged' else 'pretrained', split='test',
                     test_input_policy=loaded.get('test_input_policy'))
    frozen = verify_freeze(ws, root, config)
    extra = {}
    if test_protocol:
        test_freeze = policy.verify_test_freeze(ws, config)
        extra = {'test_protocol':test_protocol, 'test_freeze':pin(ws,policy.FREEZE_REF),
                 'test_input_policy':test_freeze['source_policy'], 'test_source_audit':test_freeze['source_audit']}
    return publish(ws.path(policy.HANDOFF_REF if test_protocol else ws.release_ref('phase03-handoff.json')),
        {'schema_version': 3 if test_protocol else 2, 'kind': 'phase03-teacher-handoff', **extra,
        'run_id': ws.run_id, 'model_ref': ws.release_ref('teacher-merged'),
        'model_manifest': pin(ws, ws.release_ref('teacher-merged/artifact.json')), 'freeze': pin(ws, ws.release_ref('freeze.json')),
        'selection': pin(ws, 'release/selection.json'), 'merge_verification': pin(ws, ws.release_ref('merge-verification.json')),
        'release_variant': 'original', 'policy': frozen['policy'],
        'release_decision': frozen['release_decision'], 'merge_comparison': frozen['merge_comparison'],
        'test_summary': pin(ws, policy.SUMMARY_REF if test_protocol else ws.release_ref('test-summary.json')), 'teacher_config': config,
        'phase03_method': 'shrink-t5-and-copy-compatible-weights', 'teacher_generated_training_labels': False,
        'glossary_role': 'independent-lookup-on-output-B', 'student_quality_verified': False})


def execute(command, root, config, *, run_id, execute=False, release_variant='original'):
    from .backend import execution_guard, _ready, _workspace
    execution_guard(config, execute)  # Trước I/O workspace/model/dataset.
    need(command in COMMANDS, 'Lệnh completion không hợp lệ')
    from .workspace import RELEASE_VARIANTS
    need(release_variant in RELEASE_VARIANTS, 'Nhánh release không hợp lệ')
    need(release_variant == 'original' or command not in ('review-prepare', 'select'),
         'Review/selection dùng chung; không tạo selection A')
    need(release_variant == 'original' or command not in ('prepare-release', 'freeze', 'test', 'handoff',
                                                        'prepare-test-v2', 'test-v2', 'handoff-v2'),
         'Quyết định hiện hành chỉ release original; A là phương án phụ')
    if command in ('merge', 'verify-merged-validation', 'test', 'test-v2'):
        _ready(config, execute, train=command == 'merge')
    ws = _workspace(root, config, run_id, release_variant=release_variant)
    operations = {'review-prepare': review_prepare, 'select': select, 'merge': merge, 'prepare-release': prepare_release,
        'verify-merged-validation': verify_merged_validation, 'freeze': freeze, 'test': test, 'handoff': handoff}
    from .test_policy import prepare_test_v2, TEST_SOURCE_PROTOCOL
    operations.update({'prepare-test-v2':prepare_test_v2,
                       'test-v2':lambda w,r,c: test(w,r,c,test_protocol=TEST_SOURCE_PROTOCOL),
                       'handoff-v2':lambda w,r,c: handoff(w,r,c,test_protocol=TEST_SOURCE_PROTOCOL)})
    with writer_lock(ws):
        try:
            return operations[command](ws, root, config)
        except Exception as error:
            try:
                publish(ws.path(ws.release_ref('failures/' + uuid.uuid4().hex + '.json')),
                    {'kind': 'phase02-release-failure', 'stage': command, 'run_id': run_id,
                     'config_sha256': digest(config), 'error_type': type(error).__name__, 'message': str(error)})
            except OSError:
                pass  # Nếu đĩa lỗi, CLI vẫn trả lỗi gốc và không chuyển bước.
            raise
