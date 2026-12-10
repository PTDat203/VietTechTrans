"""Consumer schema3: metadata/file integrity only, no model/corpus loader."""
from pathlib import Path
import re

from core9.phase01.storage import digest
from core9.phase02.tokenization import ENCODING_POLICY
from .workspace import file_hash, json_file, need, safe_path


POLICY = 'report-differences-no-exact-gate-v1'


def verify_handoff(root, record):
    root = Path(root).absolute()
    need(isinstance(record, dict) and set(record) == {'ref', 'sha256'}, 'Cần ref/byte hash handoff')
    need(re.fullmatch(r'[0-9a-f]{64}', record['sha256']) is not None, 'Sai SHA256 handoff')
    path = safe_path(root, record['ref'])
    need(file_hash(path) == record['sha256'], 'Handoff byte SHA256 khác pin ngoài')
    h = json_file(path)
    fixed = {'kind': 'phase03-teacher-handoff', 'release_variant': 'original', 'test_protocol': 'source-v2',
             'policy': POLICY, 'phase03_method': 'shrink-t5-and-copy-compatible-weights',
             'glossary_role': 'independent-lookup-on-output-B'}
    need(type(h.get('schema_version')) is int and h['schema_version'] == 3, 'Chỉ nhận handoff schema3')
    need(all(h.get(k) == v for k, v in fixed.items()), 'Handoff sai nguồn/method/protocol')
    need(h.get('teacher_generated_training_labels') is False and h.get('student_quality_verified') is False,
         'Sai phạm vi nhãn/chất lượng student')
    run_id = h['run_id']
    need(isinstance(run_id, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', run_id), 'Sai run teacher')
    run_ref = 'jobs/phase02/' + run_id
    need(record['ref'] == run_ref + '/release/test-source-v2/phase03-handoff.json', 'Sai vị trí handoff source-v2')
    need(h.get('model_ref') == 'release/teacher-merged', 'Chỉ nhận teacher ORIGINAL')
    expected_refs = {'model_manifest':'release/teacher-merged/artifact.json','freeze':'release/freeze.json',
                     'test_freeze':'release/test-source-v2/freeze.json','selection':'release/selection.json',
                     'release_decision':'configs/phase02/merged-release.json','merge_comparison':'release/merge-comparison.json',
                     'merge_verification':'release/merge-verification.json','test_input_policy':'configs/phase02/test-source-v2.json',
                     'test_summary':'release/test-source-v2/test-summary.json'}
    need(all(h[k]['ref'] == ref for k,ref in expected_refs.items()), 'Ref không thuộc chuỗi ORIGINAL chính thức')
    audited = {record['ref']: record['sha256']}

    def pin_value(pin, *, raw=False, checkpoint=False):
        need(isinstance(pin, dict) and set(pin) == {'ref', 'sha256'}, 'Sai pin trong handoff')
        ref = pin['ref']
        need(isinstance(ref, str) and ref.startswith(('release/', 'evaluation/', 'checkpoints/', 'configs/', 'artifacts/')),
             'Prefix ref không hợp lệ')
        full = ref if ref.startswith(('configs/', 'artifacts/')) else run_ref + '/' + ref
        if checkpoint:
            need(ref.startswith('checkpoints/'), 'Sai ref checkpoint')
            full += '/manifest.json'
        p = safe_path(root, full)
        need(file_hash(p) == pin['sha256'], 'Hash bằng chứng khác pin: ' + ref)
        audited[full] = pin['sha256']
        return json_file(p, checked=not raw)

    docs = {name: pin_value(h[name]) for name in ('model_manifest', 'freeze', 'test_freeze', 'selection',
            'release_decision', 'merge_comparison', 'merge_verification', 'test_input_policy', 'test_source_audit', 'test_summary')}
    cfg = h['teacher_config']; cfg_hash = digest(cfg)
    from core9.phase02.dataset import read_handoff_metadata
    read_handoff_metadata(root,cfg)  # Metadata only; never opens split payloads.
    artifact, frozen, tf = docs['model_manifest'], docs['freeze'], docs['test_freeze']
    selected, decision, comparison = docs['selection'], docs['release_decision'], docs['merge_comparison']
    policy, audit, summary = docs['test_input_policy'], docs['test_source_audit'], docs['test_summary']
    need(artifact['kind'] == 'phase02-merged-model' and artifact['selection'] == h['selection']
         and artifact['config_sha256'] == cfg_hash and artifact.get('release_variant', 'original') == 'original'
         and 'merge_policy' not in artifact, 'Manifest teacher sai binding/source')
    need(selected['kind'] == 'phase02-selection' and selected['run_id'] == run_id
         and selected['review']['decision'] == 'accept' and selected['review']['evidence'] == selected['evidence']
         and selected['evidence']['config_sha256'] == cfg_hash, 'Selection sai binding')
    checkpoint = pin_value(selected['evidence']['checkpoint'], raw=True, checkpoint=True)
    need(checkpoint.get('completed') is True and checkpoint['binding']['run_id'] == run_id
         and checkpoint['binding']['base_revision'] == cfg['model']['revision']
         and checkpoint['binding']['dataset_manifest_sha256'] == cfg['dataset']['manifest_sha256'], 'Checkpoint metadata sai binding')
    adapter = checkpoint['files']['adapter_weights']
    need(adapter['sha256'] == selected['evidence']['adapter_sha256'], 'Adapter selection khác checkpoint')
    for key in ('adapter_weights','adapter_config'):
        entry = checkpoint['files'][key]
        need('/' not in entry['ref'], 'Checkpoint component ngoài folder')
        full = run_ref+'/'+selected['evidence']['checkpoint']['ref']+'/'+entry['ref']
        need(file_hash(safe_path(root,full)) == entry['sha256'], 'Checkpoint adapter đổi bytes')
        audited[full] = entry['sha256']
    need(decision.get('decision') == 'use-selected-merged' and decision['policy'] == POLICY
         and decision['release_variant'] == 'original' and decision['run_id'] == run_id
         and decision['artifact'] == h['model_manifest'] and decision['selection'] == h['selection']
         and decision['config_sha256'] == cfg_hash, 'Quyết định teacher không đúng original')
    need(type(comparison.get('schema_version')) is int and comparison['schema_version'] == 1
         and comparison['kind'] == 'phase02-merge-comparison' and comparison['run_id'] == run_id
         and comparison['release_variant'] == 'original'
         and comparison['release_decision'] == h['release_decision'] and comparison['artifact'] == h['model_manifest']
         and comparison['selection'] == h['selection'] and comparison['legacy_verification'] == h['merge_verification']
         and comparison['config_sha256'] == cfg_hash, 'Báo merge comparison sai binding')
    need(type(frozen['schema_version']) is int and frozen['schema_version'] == 2
         and frozen['kind'] == 'teacher_merged_freeze' and frozen['policy'] == POLICY
         and frozen['run_id'] == run_id and frozen['release_variant'] == 'original'
         and frozen['base_revision'] == cfg['model']['revision'] and frozen['directions'] == cfg['evaluation']['directions']
         and frozen['merged_artifact_sha256'] == h['model_manifest']['sha256']
         and frozen['release_decision'] == h['release_decision'] and frozen['merge_comparison'] == h['merge_comparison']
         and frozen['selected_adapter_sha256'] == selected['evidence']['adapter_sha256']
         and frozen['inference_config_sha256'] == digest(cfg['evaluation']['decoding'])
         and frozen['metric_config_sha256'] == digest(cfg['evaluation']), 'Teacher freeze2 sai binding')
    need(type(tf['schema_version']) is int and tf['schema_version'] == 3
         and tf['kind'] == 'teacher_test_freeze' and tf['protocol'] == 'source-v2'
         and tf['run_id'] == run_id and tf['release_variant'] == 'original'
         and tf['teacher_freeze'] == h['freeze'] and tf['source_policy'] == h['test_input_policy']
         and tf['source_audit'] == h['test_source_audit']
         and tf['decoding_sha256'] == digest(cfg['evaluation']['decoding'])
         and tf['metric_config_sha256'] == digest(cfg['evaluation']), 'Test freeze3 sai binding')
    need(type(tf['source_max_tokens']) is int and tf['source_max_tokens'] > 0
         and type(tf['directed_examples']) is int and tf['directed_examples'] > 0, 'Sai số lượng/giới hạn test')
    binding = policy['binding']
    need(policy['kind'] == 'phase02-test-source-policy' and policy['protocol'] == 'source-v2'
         and policy['truncation'] is False and policy['add_special_tokens'] is True
         and policy['models'] == ['baseline', 'merged'] and policy['audit'] == h['test_source_audit']
         and policy['source_max_tokens'] == tf['source_max_tokens']
         and binding['run_id'] == run_id and binding['artifact'] == h['model_manifest']
         and binding['teacher_freeze'] == h['freeze'] and binding['teacher_config_sha256'] == cfg_hash
         and binding['manifest_sha256'] == cfg['dataset']['manifest_sha256']
         and binding['release_variant'] == 'original' and binding['encoding_policy'] == ENCODING_POLICY
         and binding['verification_sha256'] == cfg['dataset']['verification_sha256']
         and binding['tokenizer_revision'] == cfg['model']['tokenizer_revision']
         and binding['model_manifest_sha256'] == cfg['model']['artifact_manifest_sha256']
         and binding['decoding_sha256'] == tf['decoding_sha256']
         and binding['metric_config_sha256'] == tf['metric_config_sha256'], 'Policy nguồn test sai binding')
    need(audit['kind'] == 'phase02-test-source-audit' and audit['binding'] == binding
         and audit['count'] == tf['directed_examples'] and audit['examples_sha256'] == tf['examples_sha256']
         and audit['source_max_tokens'] == tf['source_max_tokens'] and audit['truncated_examples'] == 0
         and len(audit['samples']) == audit['count'], 'Audit nguồn test sai coverage/binding')
    need(type(audit['count']) is int and len({s['sample_id'] for s in audit['samples']}) == audit['count']
         and all(type(s['source_tokens']) is int and 0 < s['source_tokens'] <= tf['source_max_tokens']
                 and s['eos_last'] is True for s in audit['samples']), 'Audit có ID trùng/nguồn quá trần/thiếu EOS')
    need(summary['kind'] == 'phase02-final-test' and summary['schema_version'] == 2
         and summary['run_id'] == run_id and summary['freeze'] == h['test_freeze']
         and summary['selection_after_test'] is False and summary['test_protocol'] == 'source-v2'
         and summary['count_per_model'] == tf['directed_examples']
         and set(summary['reports']) == {'baseline', 'merged'}, 'Test summary chưa đầy đủ')

    def report(pin, split, checkpoint_pin, test=False):
        r = pin_value(pin)
        need(r['kind'] == 'phase02-' + split and type(r['count']) is int and r['count'] > 0, 'Sai evaluation report')
        identity = r['identity']; b = identity['binding']
        need(b['split'] == split and b['checkpoint'] == checkpoint_pin and b['teacher_config_sha256'] == cfg_hash
             and b['manifest_sha256'] == cfg['dataset']['manifest_sha256']
             and b['verification_sha256'] == cfg['dataset']['verification_sha256']
             and b['model_manifest_sha256'] == cfg['model']['artifact_manifest_sha256']
             and b['encoding_policy'] == ENCODING_POLICY
             and identity['decoding'] == cfg['evaluation']['decoding']
             and identity['metric_config'] == cfg['evaluation'], 'Report evaluation sai binding/protocol')
        if test:
            need(identity['examples_sha256'] == tf['examples_sha256'] and r['count'] == tf['directed_examples']
                 and b['test_input_policy']['freeze'] == h['test_freeze']
                 and b['test_input_policy']['source_policy'] == h['test_input_policy']
                 and b['test_input_policy']['source_audit'] == h['test_source_audit']
                 and b['test_input_policy']['protocol'] == 'source-v2'
                 and b['test_input_policy']['source_max_tokens'] == tf['source_max_tokens'], 'Test report không theo source-v2')
        # Chỉ hash bytes predictions; không giải mã câu/reference trong ready.
        ref = str(Path(pin['ref']).parent / 'predictions.jsonl').replace('\\', '/')
        p = safe_path(root, run_ref + '/' + ref)
        need(file_hash(p) == r['prediction_sha256'], 'Predictions đổi hash')
        audited[run_ref + '/' + ref] = r['prediction_sha256']
        return r

    val = report(comparison['merged_validation'], 'validation', h['model_manifest'])
    v = frozen['validation_verification']
    need(v['status'] == 'compared' and v['split'] == 'validation' and v['run_id'] == run_id
         and v['report_sha256'] == comparison['merged_validation']['sha256']
         and v['merged_artifact_sha256'] == h['model_manifest']['sha256']
         and v['selected_adapter_sha256'] == selected['evidence']['adapter_sha256']
         and v['tokenizer_artifact_sha256'] == frozen['tokenizer_artifact_sha256']
         and v['inference_config_sha256'] == frozen['inference_config_sha256']
         and v['metric_config_sha256'] == frozen['metric_config_sha256'], 'Freeze validation chưa bind report')
    report(comparison['reference_validation'], 'validation', selected['evidence']['checkpoint'])
    test_reports = {name: report(pin, 'test', h['test_freeze'] if name == 'merged' else 'pretrained', True)
                    for name, pin in summary['reports'].items()}
    folder = safe_path(root, run_ref + '/' + h['model_ref'])
    names = set(artifact['files'])
    actual = {p.relative_to(folder).as_posix() for p in folder.rglob('*') if p.is_file()} - {'artifact.json'}
    need(names == actual and {'config.json', 'model.safetensors', 'tokenizer_config.json'} <= names
         and not any('/' in n or 'adapter' in n.lower() for n in names), 'Teacher snapshot thiếu/thừa/shard/adapter')
    for name, entry in artifact['files'].items():
        p = safe_path(root, run_ref + '/' + h['model_ref'] + '/' + name)
        need(p.stat().st_size == entry['bytes'] and file_hash(p) == entry['sha256'], 'Teacher file đổi: ' + name)
        audited[p.relative_to(root).as_posix()] = entry['sha256']
    model_config = json_file(folder / 'config.json', checked=False)
    tokenizer_config = json_file(folder / 'tokenizer_config.json', checked=False)
    need(model_config.get('model_type') == 't5' and model_config.get('num_layers') == 12
         and model_config.get('num_decoder_layers') == 12 and model_config.get('tie_word_embeddings') is False
         and not model_config.get('auto_map') and not tokenizer_config.get('auto_map'), 'Teacher không phải T5 nguồn đã chốt')
    for key in ('tokenizer_file', 'vocab_file', 'special_tokens_map_file', 'added_tokens_file'):
        ref = tokenizer_config.get(key)
        need(ref is None or ref in names, 'Tokenizer trỏ ra ngoài snapshot')
    tokenizer_pin = digest({k: v for k, v in artifact['files'].items()
                            if k.startswith(('tokenizer', 'special_tokens', 'added_tokens', 'spiece'))})
    need(tokenizer_pin == frozen['tokenizer_artifact_sha256'], 'Tokenizer khác freeze')
    review_ref = cfg['evaluation']['review_ids_ref']
    need(file_hash(safe_path(root,review_ref)) == cfg['evaluation']['review_ids_sha256'], 'Review IDs đổi pin')
    audited[review_ref] = cfg['evaluation']['review_ids_sha256']
    return {'handoff': h, 'handoff_pin': record, 'run_ref': run_ref, 'model_folder': folder,
            'artifact': artifact, 'model_config': model_config, 'validation_report': val,
            'test_reports': test_reports, 'test_freeze': tf, 'audited_files': audited,
            'history': {'phase02_test_already_open': True, 'test_protocol': 'source-v2',
                        'test_used_for_phase03_selection': False}}
