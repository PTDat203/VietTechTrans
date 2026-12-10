"""Xuất bản sửa có phạm vi rõ, không ghi lại gói và phản hồi gốc."""

from copy import deepcopy
import re

from .glossary_package import (_batch, _context, _entry, _json, _limited_bytes,
                               _load_package, _path, _sha, term_key)
from .holdout_reader import _safe_path
from .storage import (PipelineError, atomic_document, checked_document, digest,
                      exact_shape, exclusive_writer, integer, text)
from .text_checks import validate_text


def _require(value, message):
    if not value:
        raise PipelineError(message)


def validate_format_fix(original, fixed, *, request_id, allowed_terms):
    """Ngoại lệ một lần: chỉ đổi definition_vi đã giao và request_id mới."""
    exact_shape(original, ('request_id','decisions'), 'original correction response')
    exact_shape(fixed, ('request_id','decisions'), 'fixed correction response')
    _require(fixed['request_id'] == request_id and isinstance(fixed['decisions'], list), 'Sai target sửa định dạng')
    before = {(d['language'],d['term']):d for d in original['decisions']}
    restored = deepcopy(fixed);seen = set()
    for decision in restored['decisions']:
        key = (decision.get('language'),decision.get('term'))
        if key in allowed_terms:
            _require(key in before and key not in seen and isinstance(decision.get('entry'),dict),
                     'Sai mục hoặc trùng quyết định sửa định dạng')
            _require(decision['entry'].get('definition_vi') != before[key]['entry']['definition_vi'],
                     'Định nghĩa được giao chưa đổi')
            decision['entry']['definition_vi'] = before[key]['entry']['definition_vi']
            seen.add(key)
    restored['request_id'] = original['request_id']
    _require(seen == set(allowed_terms) and restored == original,
             'Ngoại lệ chỉ cho đổi đúng definition_vi được giao; mọi trường khác giữ nguyên')


def _scoped_result(ctx, base, request, response):
    """Chỉ áp quyết định cho các mục đã giao; giữ thứ tự và mọi mục còn lại."""
    exact_shape(request, ('request_id','rules','items','findings','response_template'), 'revision request')
    text(request['request_id'], 'request_id')
    _require(isinstance(request['items'], list) and request['items'], 'Thiếu phạm vi sửa')
    before = {term_key(e['language'], e['term']): e for e in base['entries']}
    scoped = {}
    for item in request['items']:
        exact_shape(item, ('entry','source_version','source_entry_index_1based','contexts'), 'revision item')
        entry = item['entry']
        exact_shape(entry, ('language','term','translation','groups','definition_en','definition_vi'), 'entry')
        key = term_key(entry['language'], entry['term'])
        _require(key in before and before[key] == entry and key not in scoped, 'Phạm vi khác mục đang giữ hoặc lặp')
        integer(item['source_version'], 'source_version', 1)
        integer(item['source_entry_index_1based'], 'source entry index', 1)
        _require(item['source_version'] <= base['version'], 'Không sửa từ batch chưa nhập')
        _, batch = _batch(ctx, item['source_version'])
        source = _json(_limited_bytes(_path(ctx, f"responses/glossary-v{item['source_version']:06d}.json")))
        index = item['source_entry_index_1based'] - 1
        _require(index < len(source['entries']) and source['entries'][index] == entry, 'Mất locator mục nguồn')
        _require(isinstance(item['contexts'], list) and item['contexts'] and
                 all(p in batch['pairs'] for p in item['contexts']), 'Ngữ cảnh không thuộc clean batch nguồn')
        _entry(entry, batch, ctx['settings'])
        scoped[key] = (entry, batch)
    exact_shape(response, ('request_id','decisions'), 'revision response')
    _require(response['request_id'] == request['request_id'] and isinstance(response['decisions'], list),
             'Response không đúng request')
    decisions = {}
    counts = dict(keep=0, remove=0, replace=0)
    for decision in response['decisions']:
        exact_shape(decision, ('language','term','action','entry','reason'), 'revision decision')
        _require(decision['language'] in ('en','vi'), 'Ngôn ngữ quyết định không hợp lệ')
        text(decision['term'], 'term')
        key = term_key(decision['language'], decision['term'])
        _require(key in scoped and key not in decisions, 'Quyết định ngoài phạm vi hoặc trùng')
        original, batch = scoped[key]
        _require((decision['language'], decision['term']) == (original['language'], original['term']),
                 'Không đổi cách viết hoặc ngôn ngữ mục nguồn')
        text(decision['reason'], 'reason');validate_text(decision['reason'])
        action = decision['action'];after = decision['entry']
        _require(isinstance(action, str) and action in counts, 'Action phải keep/remove/replace')
        if action == 'keep':
            _require(after == original, 'Keep phải giữ nguyên toàn bộ entry')
        elif action == 'remove':
            _require(after is None, 'Remove phải có entry=null')
        else:
            _entry(after, batch, ctx['settings'])
            _require(all(after[k] == original[k] for k in ('language','term','groups')),
                     'Chỉ sửa translation/definition, không đổi term/group')
            _require(after != original, 'Replace không có thay đổi')
        counts[action] += 1;decisions[key] = decision
    _require(set(decisions) == set(scoped), 'Thiếu quyết định cho mục đã giao')
    result = []
    for entry in base['entries']:
        key = term_key(entry['language'], entry['term'])
        decision = decisions.get(key)
        if decision is None or decision['action'] == 'keep':result.append(deepcopy(entry))
        elif decision['action'] == 'replace':result.append(deepcopy(decision['entry']))
    _require(len({term_key(e['language'],e['term']) for e in result}) == len(result), 'Bản sửa có khóa trùng')
    _require(len(result) == len(base['entries']) - counts['remove'], 'Counts sửa không cân bằng')
    return result, counts


def _revision_data(ctx, revision_ref):
    """Tái dựng bản sửa từ nguồn đã pin; không ghi file."""
    session_ref = ctx['session']
    prefix = f'{session_ref}/corrections/'
    _require(isinstance(revision_ref, str) and revision_ref.startswith(prefix) and
             re.fullmatch(r'r[0-9]{2,6}', revision_ref[len(prefix):]), 'Cần corrections/rNN trong cùng phiên')
    folder = _safe_path(ctx['root'], revision_ref, prefix=prefix.rstrip('/'))
    def file(name):
        return _safe_path(ctx['root'], revision_ref+'/'+name, prefix=revision_ref)
    entries, history, seen_pairs = _load_package(ctx)
    base_path = _path(ctx, 'package.json');base_raw = base_path.read_bytes()
    base = checked_document(_json(base_raw))
    _require(base['entries'] == entries and base['version'] == len(history), 'Base chưa đối soát')
    binding = checked_document(_json(file('binding.json').read_bytes()))
    exact_shape(binding, ('schema_version','request_id','request_sha256','base_package_ref',
        'base_package_sha256','base_package_file_sha256','base_version','revision','manifest_sha256',
        'expected_response_ref','expected_model','expected_effort','runtime_verified'), 'revision binding')
    _require(type(binding['schema_version']) is int and binding['schema_version'] == 1 and
             type(binding['base_version']) is int and binding['base_version'] == base['version'] and
             binding['revision'] == folder.name and binding['base_package_ref'] == f'{session_ref}/package.json' and
             binding['base_package_sha256'] == digest(base) and binding['base_package_file_sha256'] == _sha(base_raw) and
             binding['manifest_sha256'] == ctx['manifest_sha256'] and
             binding['expected_response_ref'] == revision_ref+'/response.json', 'Binding base/phiên sửa thay đổi')
    _require(binding['expected_model'] == 'gpt-6-luna' and binding['expected_effort'] == 'low' and
             binding['runtime_verified'] is False, 'Không giả xác minh runtime sửa dữ liệu')
    request_raw = file('request.json').read_bytes()
    response_raw = _limited_bytes(file('response.json'))
    _require(_sha(request_raw) == binding['request_sha256'], 'Request sửa khác pin')
    request = _json(request_raw);response = _json(response_raw)
    _require(request['request_id'] == binding['request_id'], 'Request ID khác binding')
    corrected, counts = _scoped_result(ctx, base, request, response)
    correction = {'schema_version':1, 'kind':'glossary-correction', 'binding':binding,
        'request_ref':revision_ref+'/request.json', 'response_ref':revision_ref+'/response.json',
        'response_file_sha256':_sha(response_raw), 'decisions':response['decisions'], 'counts':counts}
    payload = {'schema_version':2, 'kind':'glossary-corrected-package', 'version':base['version'],
        'revision':folder.name, 'manifest_sha256':ctx['manifest_sha256'],
        'base_package':{'ref':binding['base_package_ref'],'sha256':digest(base),'file_sha256':_sha(base_raw)},
        'correction_ref':revision_ref+'/correction.json','correction_sha256':digest(correction),
        'entries':corrected,'complete':base['complete'],'runtime_verified':False}
    return payload, correction, history, seen_pairs


def read_revision(ctx, *, package_ref, package_sha256, package_file_sha256):
    """Kiểm ref/hash và tái dựng base/correction/nguồn, không tin counts tự khai."""
    path = _safe_path(ctx['root'], package_ref, prefix=ctx['session']+'/corrections')
    _require(path.name == 'package.json', 'Cần package.json của bản sửa')
    raw = path.read_bytes()
    _require(_sha(raw) == package_file_sha256, 'Revision byte hash khác pin')
    actual = checked_document(_json(raw))
    _require(digest(actual) == package_sha256, 'Revision payload hash khác pin')
    revision_ref = path.parent.relative_to(ctx['root']).as_posix()
    payload, correction, history, seen_pairs = _revision_data(ctx, revision_ref)
    correction_path = _safe_path(ctx['root'], payload['correction_ref'], prefix=revision_ref)
    stored_correction = checked_document(_json(correction_path.read_bytes()))
    _require(digest(actual) == digest(payload) and digest(stored_correction) == digest(correction),
             'Revision không khớp base/correction/nguồn đã pin')
    return payload, correction, history, seen_pairs


def publish_revision(project_root, *, session_ref, revision_ref, execute=False):
    """Request/binding/response có sẵn; một writer, công bố bất biến, replay cùng bytes."""
    ctx = _context(project_root, session_ref, execute)
    with exclusive_writer(_path(ctx, '.writer')):
        payload, correction, _, _ = _revision_data(ctx, revision_ref)
        def file(name):
            return _safe_path(ctx['root'], revision_ref+'/'+name, prefix=revision_ref)
        replayed = file('package.json').exists()
        atomic_document(file('correction.json'), correction, immutable=True)
        atomic_document(file('package.json'), payload, immutable=True)
        _require(digest(checked_document(_json(file('correction.json').read_bytes()))) == digest(correction) and
                 digest(checked_document(_json(file('package.json').read_bytes()))) == digest(payload),
                 'Readback bản sửa không khớp')
        base_path = _path(ctx, 'package.json')
        _require(_sha(base_path.read_bytes()) == payload['base_package']['file_sha256'] and
                 _sha(file('request.json').read_bytes()) == correction['binding']['request_sha256'] and
                 _sha(file('response.json').read_bytes()) == correction['response_file_sha256'],
                 'Nguồn sửa bị thay trong khi công bố')
    counts = correction['counts'];before = len(payload['entries'])+counts['remove']
    return {'version':payload['version'],'revision':payload['revision'],'before':before,'after':len(payload['entries']),
            **counts,'unrelated_unchanged':before-sum(counts.values()), 'replayed':replayed,
            'package_ref':revision_ref+'/package.json','package_sha256':digest(payload),
            'correction_sha256':digest(correction),'complete':payload['complete'],'runtime_verified':False}
