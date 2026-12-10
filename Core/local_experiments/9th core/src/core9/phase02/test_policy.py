"""Phiên test source-v2: audit tokenizer CPU, freeze riêng; không sửa teacher/train."""
from collections import Counter
import hashlib

from core9.phase01.storage import PipelineError, canonical, digest, checked_document, exact_shape, integer, text
from core9.phase01.holdout_reader import _safe_path
from .checkpoint import byte_hash, decode
from .configuration import GROUPS, DIRECTIONS
from .contracts import (TEST_SOURCE_PROTOCOL, TEST_SOURCE_POLICY_REF,
                        validate_test_source_policy, validate_test_source_freeze)
from .tokenization import ENCODING_POLICY, Seq2SeqCollator, translation_examples

FREEZE_REF = 'release/test-source-v2/freeze.json'
SUMMARY_REF = 'release/test-source-v2/test-summary.json'
HANDOFF_REF = 'release/test-source-v2/phase03-handoff.json'


def output_ref(name):
    if name not in ('baseline', 'merged'): raise PipelineError('Sai model test')
    return 'evaluation/test/source-v2/' + name


def require_protocol(ws, protocol):
    if protocol not in (None, TEST_SOURCE_PROTOCOL): raise PipelineError('Test protocol không hợp lệ')
    if protocol is not None and ws.release_variant != 'original':
        raise PipelineError('Test source-v2 chỉ dùng original')
    if protocol is None and (ws.project_root / TEST_SOURCE_POLICY_REF).exists():
        raise PipelineError('Đã chuẩn bị source-v2; dùng prepare-test-v2 rồi test-v2/handoff-v2, không tự fallback policy cũ')


def policy_binding(ws, config):
    from .completion import verify_freeze, pin
    if ws.release_variant != 'original': raise PipelineError('Test source-v2 chỉ dùng original')
    verify_freeze(ws, ws.project_root, config)
    return {'run_id': ws.run_id, 'release_variant': 'original',
            'teacher_freeze': pin(ws, 'release/freeze.json'),
            'artifact': pin(ws, 'release/teacher-merged/artifact.json'),
            'teacher_config_sha256': digest(config), 'tokenizer_revision': config['model']['tokenizer_revision'],
            'model_manifest_sha256': config['model']['artifact_manifest_sha256'],
            'manifest_sha256': config['dataset']['manifest_sha256'],
            'verification_sha256': config['dataset']['verification_sha256'],
            'encoding_policy': ENCODING_POLICY, 'decoding_sha256': digest(config['evaluation']['decoding']),
            'metric_config_sha256': digest(config['evaluation'])}


def audit_test_sources(examples, tokenizer, *, binding):
    """Toàn bộ test đã được reader cấp; chỉ token/IDs/hash, không metric hoặc generate."""
    if not examples or len({x['sample_id'] for x in examples}) != len(examples):
        raise PipelineError('Audit nguồn test rỗng/trùng sample ID')
    collator = Seq2SeqCollator(tokenizer)
    samples = []; tokens = hashlib.sha256()
    for sample in examples:
        encoded = collator._source(sample)
        ids = encoded['input_ids']
        tokens.update(canonical({'sample_id':sample['sample_id'], 'input_ids':ids,
                                 'attention_mask':encoded['attention_mask']}) + b'\n')
        samples.append({key:sample[key] for key in ('sample_id','pair_id','direction','group')})
        samples[-1].update(source_tokens=len(ids), eos_last=ids[-1] == tokenizer.eos_token_id)
    return {'schema_version':1, 'kind':'phase02-test-source-audit', 'binding':binding,
            'count':len(samples), 'examples_sha256':digest(examples), 'token_ids_sha256':tokens.hexdigest(),
            'source_max_tokens':max(x['source_tokens'] for x in samples),
            'source_min_tokens':min(x['source_tokens'] for x in samples),
            'coverage':dict(Counter(x['direction']+'/'+x['group'] for x in samples)),
            'samples':samples, 'truncated_examples':0}


def read_policy(ws, config):
    """Kiểm policy/audit metadata và parent freeze2; chưa mở corpus test."""
    expected = policy_binding(ws, config)
    path = _safe_path(ws.project_root, TEST_SOURCE_POLICY_REF, prefix='configs/phase02')
    raw = path.read_bytes(); policy = checked_document(decode(raw)); validate_test_source_policy(policy)
    if policy['binding'] != expected: raise PipelineError('Test source policy sai teacher/config/dataset/decoding binding')
    audit_path = _safe_path(ws.project_root, policy['audit']['ref'], prefix='artifacts/phase02')
    audit_raw = audit_path.read_bytes()
    if byte_hash(audit_raw) != policy['audit']['sha256']: raise PipelineError('Test source audit sai hash')
    audit = checked_document(decode(audit_raw))
    exact_shape(audit, ('schema_version','kind','binding','count','examples_sha256','token_ids_sha256',
                        'source_max_tokens','source_min_tokens','coverage','samples','truncated_examples'),
                'test source audit')
    if (audit.get('kind') != 'phase02-test-source-audit' or type(audit['schema_version']) is not int or audit['schema_version'] != 1
            or audit.get('binding') != expected or type(audit['truncated_examples']) is not int
            or audit['truncated_examples'] != 0):
        raise PipelineError('Test source audit sai binding/format')
    from .dataset import read_handoff_metadata
    manifest, _ = read_handoff_metadata(ws.project_root, config)
    samples = audit.get('samples', [])
    if not isinstance(samples, list): raise PipelineError('Test source audit samples phải là list')
    for s in samples:
        exact_shape(s, ('sample_id','pair_id','direction','group','source_tokens','eos_last'), 'test audit sample')
        for key in ('sample_id','pair_id','direction','group'): text(s[key], 'audit.' + key)
    for key in ('source_max_tokens','source_min_tokens'): integer(audit[key], key, 1)
    if (len(samples) != sum(manifest['counts']['test'].values()) * 2 or type(audit['count']) is not int or audit['count'] != len(samples)
            or len({s['sample_id'] for s in samples}) != len(samples) or not samples):
        raise PipelineError('Test source audit không phủ đủ mẫu')
    for s in samples:
        if (s['direction'] not in DIRECTIONS or s['group'] not in GROUPS
                or type(s['source_tokens']) is not int or s['source_tokens'] < 1 or s['eos_last'] is not True):
            raise PipelineError('Test source audit có token/group/hướng/EOS sai')
    coverage = {d+'/'+g:manifest['counts']['test'][g] for d in DIRECTIONS for g in GROUPS}
    if (dict(Counter(s['direction']+'/'+s['group'] for s in samples)) != coverage
            or audit.get('coverage') != coverage
            or audit['source_max_tokens'] != max(s['source_tokens'] for s in samples)
            or audit['source_min_tokens'] != min(s['source_tokens'] for s in samples)
            or policy['source_max_tokens'] != audit['source_max_tokens']):
        raise PipelineError('Test source policy/coverage/limit không khớp audit toàn tập')
    from .configuration import sha256
    for key in ('examples_sha256', 'token_ids_sha256'): sha256(audit.get(key), key)
    return policy, audit, {'ref':TEST_SOURCE_POLICY_REF, 'sha256':byte_hash(raw)}


def freeze_payload(ws, config):
    policy, audit, policy_pin = read_policy(ws, config)
    value = {'schema_version':3, 'kind':'teacher_test_freeze', 'protocol':TEST_SOURCE_PROTOCOL,
             'run_id':ws.run_id, 'release_variant':'original',
             'teacher_freeze':policy['binding']['teacher_freeze'], 'source_policy':policy_pin,
             'source_audit':policy['audit'], 'source_max_tokens':policy['source_max_tokens'],
             'examples_sha256':audit['examples_sha256'], 'directed_examples':audit['count'],
             'decoding_sha256':policy['binding']['decoding_sha256'],
             'metric_config_sha256':policy['binding']['metric_config_sha256']}
    validate_test_source_freeze(value)
    return value


def verify_test_freeze(ws, config):
    from .completion import document
    frozen = document(ws.path(FREEZE_REF))
    if frozen != freeze_payload(ws, config): raise PipelineError('Test freeze3 khác policy/audit/teacher freeze2 thật')
    return frozen


def input_binding(ws, frozen):
    from .completion import pin
    return {'protocol':TEST_SOURCE_PROTOCOL, 'freeze':pin(ws, FREEZE_REF),
            'source_policy':frozen['source_policy'], 'source_audit':frozen['source_audit'],
            'source_max_tokens':frozen['source_max_tokens']}


def prepare_test_v2(ws, root, config):
    """Người dùng gọi CPU: audit lại tokenizer, công bố freeze3 riêng, không model/GPU."""
    from .dataset import load_frozen_test
    from .local_model import load_tokenizer, require_environment
    from .completion import publish, pin
    policy, audit, _ = read_policy(ws, config)
    examples = translation_examples(load_frozen_test(root, config, run_id=ws.run_id)['records'])
    require_environment(config['runtime']['versions'], required=('transformers','tokenizers','sentencepiece'))
    tokenizer, _ = load_tokenizer(root, config)
    actual = audit_test_sources(examples, tokenizer, binding=policy['binding'])
    if actual != audit: raise PipelineError('Audit tokenizer CPU tính lại khác evidence; không mở test/GPU')
    publish(ws.path(FREEZE_REF), freeze_payload(ws, config))
    return {'test_freeze':pin(ws, FREEZE_REF), 'protocol':TEST_SOURCE_PROTOCOL,
            'directed_examples':audit['count'], 'source_max_tokens':policy['source_max_tokens'],
            'model_loaded':False, 'gpu_queried':False, 'inference_run':False,
            'next_action':'test-v2', 'automatic_next_action':False}
