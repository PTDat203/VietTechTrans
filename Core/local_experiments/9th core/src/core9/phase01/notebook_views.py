"""Đối soát artifact cho notebook Phase 1; không gọi pipeline hoặc ghi dữ liệu."""

from collections import Counter, defaultdict
from dataclasses import asdict
import hashlib
import html
from pathlib import Path
from types import SimpleNamespace

from .audit import CLEANING_STEPS, audit_before
from .configuration import load_scaffold
from .contracts import GROUPS, GenerationRequest, HoldoutBinding
from .glossary_batches import GLOSSARY_SCHEMA_VERSION, load_batch_settings
from .glossary_files import read_finalized_train
from .glossary_package import _batch, term_key
from .glossary_reader import DEFAULT_BINDING, read_glossary
from .holdout import group_counts, validate_holdout
from .holdout_reader import _read_json, _safe_path
from .official_files import _load, _report, processing_summary, read_export_summary
from .processing import parse_response
from .raw_manifest import manifest_inputs
from .storage import PipelineError, checked_document, digest, exact_shape
from .text_checks import NORMALIZATION_VERSION, pair_key


RAW_MANIFEST = 'data/datasets/dataset_ver_1/manifest.json'
GLOSSARY_SESSION = 'data/glossary/dataset_ver_1'


def _need(condition, message):
    if not condition:
        raise PipelineError(message)


def _doc(path):
    return checked_document(_read_json(path))


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _detail(root, path, payload=None):
    return (path.relative_to(root).as_posix(), digest(payload) if payload is not None else '—', _sha(path))


def _held(root, config):
    active = config.active_holdout
    _need(active['status'] == 'ready', 'Chưa có active holdout ready')
    path = _safe_path(root, active['membership_ref'], prefix='data/holdout')
    binding = HoldoutBinding(path, active['membership_sha256'], NORMALIZATION_VERSION)
    held = validate_holdout(_doc(path), binding)
    return held, path


def _state(root):
    """Guard trước I/O checkpoint; tái dùng validator thuần, không _context/writer."""
    settings = _read_json(root / 'configs/phase01/processing-files.json')
    path = _safe_path(root, settings['run_ref'] + '/state.json', prefix='data/train/processed/official')
    if (path.parent / '.writer').exists():
        raise PipelineError('Writer đang chạy; chờ đóng writer trước khi đọc checkpoint/report')
    config = load_scaffold(root)
    if not path.is_file():
        raise FileNotFoundError(path)
    held, held_path = _held(root, config)
    ctx = SimpleNamespace(state_ref=path, settings=settings,
        finalized_ref=_safe_path(root, settings['finalized_ref'], prefix='data/train/finalized'),
        scope={'targets': group_counts(config.policy['targets']['train']), 'settings': settings,
               'holdout': {**config.active_holdout, 'normalization_version': NORMALIZATION_VERSION}},
        holdout_keys={pair_key(p) for s in ('validation', 'test') for p in held[s]})
    state = _load(ctx)
    if (path.parent / '.writer').exists():
        raise PipelineError('Writer đã xuất hiện; không dùng snapshot đang đọc')
    return state, path, config, held, held_path


def kiem_holdout(project_root):
    """Đọc lock/eligibility/evidence local; không chọn mẫu hoặc mở nguồn gốc."""
    root = Path(project_root).absolute()
    config = load_scaffold(root)
    held, path = _held(root, config)
    eligible_path = path.with_name('eligibility.json')
    eligible = _doc(eligible_path)
    _need(eligible['quotas'] == held['quotas'] and eligible['seed'] == held['seed'] and
          eligible['source_checkpoint_sha256'] == held['source_checkpoint_sha256'],
          'Eligibility không cùng quota/seed/source binding với lock')
    counts = {s: Counter(p['group'] for p in held[s]) for s in ('validation', 'test')}
    sources = defaultdict(lambda: Counter(validation=0, test=0))
    refs = defaultdict(set)
    for split in ('validation', 'test'):
        for p in held[split]:
            source = p['source']['source_ref']
            sources[source][split] += 1
            refs[source].update(r for r in (p['source']['rights_evidence_ref'], p['source']['attribution_ref']) if r)
    return {'groups': [(g, counts['validation'][g], counts['test'][g]) for g in GROUPS],
        'sources': [(s, c['validation'], c['test'], len(refs[s])) for s, c in sorted(sources.items())],
        'source_count': len(sources), 'evidence_count': len(held['evidence']),
        'checks': [('Active hash và contract lock', True, config.active_holdout['membership_ref']),
                   ('Quyền split/purpose, credit và disjoint', True, 'validate_holdout kiểm từng record và selected evidence'),
                   ('Test không development', all(not p['development_use'] for p in held['test']), 'Giữ membership hai hướng'),
                   ('Eligibility cùng binding', True, 'Đối chiếu seed, source checkpoint và số lượng')],
        'details': [_detail(root, path, held), _detail(root, eligible_path, eligible)]}


def kiem_raw(project_root, manifest_ref=RAW_MANIFEST):
    """Kiểm raw manifest/contract/hash và lấy vài mẫu nguyên văn theo group."""
    root = Path(project_root).absolute()
    load_scaffold(root)
    specs, pins, summary = manifest_inputs(root, manifest_ref)
    samples, groups_seen = [], set()
    for spec in specs:
        group = spec['target']['group']
        if group in groups_seen:
            continue
        path = _safe_path(root, spec['raw_ref'], prefix='data/train/raw/official')
        batch = parse_response(path.read_bytes(), GenerationRequest(**spec['target']))
        p = batch.pairs[0]
        samples.append((group, spec['raw_ref'], 0, p.en, p.vi))
        groups_seen.add(group)
    path = _safe_path(root, manifest_ref, prefix='data/datasets')
    return {'groups': [(g, summary['files_by_group'][g], summary['pairs_by_group'][g]) for g in GROUPS],
        'samples': samples, 'files': summary['file_count'], 'pairs': summary['pair_count'],
        'checks': [('Ref/target/schema/group/count', True, f"{len(specs)} file được kiểm bằng manifest_inputs"),
                   ('SHA256 từng raw', len(pins) == len(specs), 'Không quét hoặc đóng gói lại'),
                   ('Raw khác clean', True, 'Chưa áp cleaner trong notebook này')],
        'details': [_detail(root, path, _doc(path))] + [(g, 'Digest group', summary['group_byte_digests'][g]) for g in GROUPS]}


def kiem_audit(project_root, manifest_ref=RAW_MANIFEST):
    """Đối soát audit/checkpoint với raw; không gọi clean_pairs hoặc _ready."""
    root = Path(project_root).absolute()
    state, path, _, _, _ = _state(root)
    specs, pins, _ = manifest_inputs(root, manifest_ref)
    _need({s['target']['batch_id'] for s in specs} == set(state['batches']), 'Danh sách raw khác checkpoint')
    accepted = {(p['source']['source_ref'], p['source']['ordinal']): p for p in state['accepted']}
    signals = {g: Counter() for g in GROUPS}
    examples, seen, normalization_changes = [], {}, 0
    matched_accepted = set()
    for spec in specs:
        bid, group = spec['target']['batch_id'], spec['target']['group']
        job = state['batches'][bid]
        _need(job['status'] == 'committed' and all(job['input'][k] == v for k, v in spec.items()) and
              job['input']['raw_sha256'] == pins[spec['raw_ref']], 'Job/raw binding chưa committed hoặc khác manifest')
        raw_path = _safe_path(root, spec['raw_ref'], prefix='data/train/raw/official')
        batch = parse_response(raw_path.read_bytes(), GenerationRequest(**spec['target']))
        before = audit_before(batch)
        _need(before == job['audit']['before'], 'Audit trước không khớp raw thực nhận')
        signals[group].update(before['signals'])
        for ordinal, pair in enumerate(batch.pairs):
            raw_pair = asdict(pair)
            kept = accepted.get((bid, ordinal))
            if kept is not None:
                matched_accepted.add((bid, ordinal))
                key = (kept['en'], kept['vi'])
                if (pair.en, pair.vi) != key:
                    _need(pair_key(raw_pair) == key, 'Accepted không khớp normalization của raw ordinal')
                    normalization_changes += 1
                seen.setdefault(key, (spec['raw_ref'], ordinal))
            elif len(examples) < 3 and job['counts']['duplicate_train']:
                try:
                    key = pair_key(raw_pair)
                except PipelineError:
                    continue
                if key in seen:
                    first_ref, first_ordinal = seen[key]
                    examples.append((group, first_ref, first_ordinal, spec['raw_ref'], ordinal, pair.en, pair.vi))
    _need(matched_accepted == set(accepted), 'Có accepted không ghép được về raw ordinal')
    view = processing_summary(_report(state))
    rows = []
    for g in GROUPS:
        drop = view['removed_by_group'][g]
        rows.append((g, view['raw_by_group'][g], view['clean_by_group'][g], drop['mechanical'],
                     drop['holdout_overlap'], drop['duplicate_train'], drop['bare_url_email'],
                     view['contract_unprocessed_by_group'][g]))
    return {'steps': list(enumerate(CLEANING_STEPS, 1)), 'groups': rows,
        'signals': [(g, *[signals[g][s] for s in ('blank_pairs', 'unusual_character_pairs', 'unsafe_literal_pairs',
                                               'duplicate_raw_pairs', 'bare_url_email_pairs')]) for g in GROUPS],
        'duplicates': examples, 'normalization_changes': normalization_changes,
        'checks': [('Audit trước từ raw', True, 'Tính lại audit_before, không chạy cleaner'),
                   ('Counts/audit sau và clean lũy kế', True, '_load + validate_audit'),
                   ('Accepted đúng raw ordinal/text', True, 'Normalizer thuần khi raw và clean khác nhau'),
                   ('Pending/stop', view['pending_batches'] == 0 and view['stop_reason'] is None,
                    f"Pending={view['pending_batches']}; stop={view['stop_reason']}")],
        'details': [_detail(root, path, state)], 'clean_total': sum(view['clean_by_group'].values())}


def kiem_train_da_chot(project_root):
    """Đối soát train đã chốt với checkpoint và bằng chứng trước khi chốt."""
    root = Path(project_root).absolute()
    state, path, config, _, _ = _state(root)
    _need(state['finalized'] is not None, 'Chưa có finalized train; notebook không tự chốt')
    final_path = _safe_path(root, state['finalized']['train_ref'], prefix='data/train/finalized')
    final = _doc(final_path)
    reader = read_finalized_train(final_path, state['finalized']['train_sha256'], config.policy['targets']['train'])
    _need(reader['accepted'] == state['accepted'], 'Finalized accepted khác checkpoint')
    pre_path = path.with_name('export-preflight.json')
    pre = _doc(pre_path)
    before = dict(state)
    before['finalized'] = None
    _need(digest(before) == pre['state_payload_sha256'], 'State thay đổi ngoài trường finalized')
    for key in ('accepted', 'batches', 'order', 'scope'):
        _need(digest(state[key]) == pre[key + '_sha256'], 'Digest trước/sau khác: ' + key)
    return {'groups': [(g, final['counts'][g]) for g in GROUPS],
        'checks': [('Finalized schema/hash/counts', final['schema_version'] == 2, 'read_finalized_train; số thực tế'),
                   ('Accepted bằng checkpoint', True, f"{len(reader['accepted'])} cặp"),
                   ('Chỉ finalized metadata thay đổi', True, 'Đối chiếu prestate và bốn digest')],
        'details': [_detail(root, final_path, final), _detail(root, path, state), _detail(root, pre_path, pre)]}


def kiem_split(project_root):
    """Đối soát ba split, binding và evidence với train cùng holdout đã khóa."""
    root = Path(project_root).absolute()
    state, path, _, held, _ = _state(root)
    settings = state['scope']['settings']
    view = read_export_summary(root, settings['export_ref'] + '/manifest.json')
    _need(view['binding']['processing_state_sha256'] == digest(state) and
          view['binding']['finalized_train'] == state['finalized'] and
          view['binding']['holdout'] == state['scope']['holdout'], 'Export binding khác state/holdout')
    ids, keys, files = set(), set(), []
    for split in ('train', 'validation', 'test'):
        entry = view['artifacts'][split]
        value = _doc(_safe_path(root, entry['ref'], prefix='exports/phase01'))
        records = value['records']
        if split == 'train':
            _need(records == state['accepted'], 'Train export khác accepted')
            for bid, job in state['batches'].items():
                evidence = value['evidence'].get('manual:' + bid)
                _need(isinstance(evidence, dict) and all(evidence.get(k) == v for k, v in job['input'].items()) and
                      evidence.get('runtime_verified') is False, 'Mất binding/provenance train')
        else:
            _need(records == held[split] and value['evidence'] == held['evidence'], 'Holdout record/evidence bị đổi')
        for p in records:
            key = (p['en'], p['vi']) if split == 'train' else pair_key(p)
            _need(key not in keys and p['pair_id'] not in ids, 'Split trùng ID hoặc cặp chuẩn hóa')
            keys.add(key); ids.add(p['pair_id'])
        files.append((split, len(records), entry['ref']))
    audit = _doc(_safe_path(root, view['artifacts']['audit']['ref'], prefix='exports/phase01'))
    _need(audit['batches'] == state['batches'] and audit['scope'] == state['scope'], 'Audit xuất khác checkpoint')
    return {'groups': [(g, *[view['counts'][s][g] for s in ('train', 'validation', 'test')]) for g in GROUPS],
        'files': files, 'total': view['total_pairs'],
        'checks': [('Đủ file/hash/count/binding', view['complete'], 'read_export_summary'),
                   ('Train bằng accepted; V/T và evidence bằng lock', True, 'Không sampler hoặc split lại'),
                   ('Unique/disjoint hai hướng dùng chung', len(keys) == view['total_pairs'] == len(ids),
                    f"{len(ids)} ID và cặp chuẩn hóa duy nhất")],
        'details': [(view['manifest_ref'], view['manifest_sha256'], view['manifest_file_sha256'])] +
                   [(e['ref'], e['sha256'], e['file_sha256']) for e in view['artifacts'].values()]}


def kiem_batch_glossary(project_root, session_ref=GLOSSARY_SESSION):
    """Kiểm file prepared; inbox/package chỉ xem tồn tại, không đọc file đang ghi."""
    root = Path(project_root).absolute()
    config = load_scaffold(root)
    path = _safe_path(root, session_ref + '/manifest.json', prefix='data/glossary')
    session = path.parent
    manifest = _read_json(path)
    settings = load_batch_settings(root)
    exact_shape(manifest, ('schema_version', 'kind', 'status', 'train_ref', 'train_sha256', 'settings',
                          'settings_sha256', 'source_pairs', 'it_pairs', 'batch_count', 'batches',
                          'handoff', 'runtime_verified'), 'glossary manifest')
    _need(manifest['schema_version'] == GLOSSARY_SCHEMA_VERSION and manifest['kind'] == 'glossary-clean-batches' and
          manifest['status'] == 'prepared' and manifest['settings'] == settings and
          manifest['settings_sha256'] == digest(settings) and manifest['runtime_verified'] is False and
          manifest['handoff'] == 'manual_codex_file_unverified', 'Manifest/settings glossary không khớp')
    train_path = _safe_path(root, manifest['train_ref'], prefix='data/train/finalized')
    train = read_finalized_train(train_path, manifest['train_sha256'], config.policy['targets']['train'])
    rows = [p for p in train['accepted'] if p['group'] in settings['source_groups']]
    ctx = {'root': root, 'session': session_ref, 'manifest': manifest,
           'settings': settings, 'rows': {p['pair_id']: p for p in rows}}
    _need(len(manifest['batches']) == manifest['batch_count'], 'Thiếu batch trong manifest')
    flat, sizes, lengths = [], [], []
    for version in range(1, manifest['batch_count'] + 1):
        record, batch = _batch(ctx, version)
        flat.extend(batch['pairs']); lengths.append(len(batch['pairs']))
        ip = _safe_path(root, record['input_ref'], prefix=session_ref)
        tp = _safe_path(root, record['template_ref'], prefix=session_ref)
        _need(tp.stat().st_size <= settings['request_byte_limit'], 'Template vượt byte cap')
        sizes.append(ip.stat().st_size)
    _need(flat == [{k: p[k] for k in ('pair_id', 'en', 'vi', 'group')} for p in rows] and
          len({p['pair_id'] for p in flat}) == len(rows) == manifest['it_pairs'] and
          manifest['source_pairs'] == len(train['accepted']), 'Coverage/order glossary khác nguồn IT')
    groups = Counter(p['group'] for p in rows)
    package_exists = (session / 'package.json').exists()
    return {'groups': [(g, groups[g]) for g in settings['source_groups']],
        'batches': sorted(Counter(lengths).items()), 'batch_count': manifest['batch_count'],
        'bytes': [('Input nhỏ nhất', min(sizes)), ('Input lớn nhất', max(sizes)),
                  ('Giới hạn mỗi file', settings['request_byte_limit'])],
        'output_status': [('Batch/template', 'Đã chuẩn bị', manifest['batch_count']),
                          ('Inbox', 'Có thư mục; chưa kiểm/nhập' if (session / 'inbox').exists() else 'Chưa có', '—'),
                          ('Package', 'Có file; chờ kiểm nội dung' if package_exists else 'Chưa có', '—'),
                          ('Writer glossary', 'Đang hoạt động' if (session / '.writer').exists() else 'Không có', '—')],
        'checks': [('Schema/ref/STT/hash/caps', True, '_batch kiểm input và template'),
                   ('Đủ ID/text/group/thứ tự IT', True, f"{len(rows)} cặp; không General/nontrain"),
                   ('Gói glossary hoàn chỉnh', None, 'Không đọc inbox/package đang có thể được ghi; chưa xác nhận hoàn tất')],
        'details': [_detail(root, path, manifest), (manifest['train_ref'], manifest['train_sha256'], _sha(train_path))]}


def kiem_glossary_hien_hanh(project_root, session_ref=GLOSSARY_SESSION, binding_ref=DEFAULT_BINDING):
    """Tóm tắt reader đã kiểm: base/bản sửa, khóa chặn và định nghĩa đổi."""
    root = Path(project_root).absolute()
    current = read_glossary(root, session_ref=session_ref, binding_ref=binding_ref)
    selected = current['revision_binding']
    source_path = _safe_path(root, selected['package_ref'], prefix=session_ref)
    source = _doc(source_path)
    base_path = _safe_path(root, source['base_package']['ref'], prefix=session_ref)
    base = _doc(base_path)
    correction_path = _safe_path(root, source['correction_ref'], prefix=session_ref)
    correction = _doc(correction_path)
    manifest_path = _safe_path(root, session_ref+'/manifest.json', prefix=session_ref)
    manifest = _read_json(manifest_path)
    binding_path = _safe_path(root, binding_ref, prefix='configs/phase01')
    _need(digest(_read_json(binding_path)) == digest(selected), 'Binding đổi sau khi reader trả kết quả')
    before = {term_key(e['language'],e['term']):e for e in base['entries']}
    after = {term_key(e['language'],e['term']):e for e in current['entries']}
    blocked = set(tuple(k) for k in current['excluded_keys'])
    definitions, removed, preserved = [], [], True
    for decision in correction['decisions']:
        key = term_key(decision['language'],decision['term'])
        if decision['action'] == 'remove':removed.append((decision['language'],decision['term']))
        if decision['action'] == 'replace':
            preserved = preserved and after.get(key) == decision['entry']
            for field in ('definition_en','definition_vi'):
                if before[key][field] != decision['entry'][field]:
                    definitions.append((decision['language'],decision['term'],field,
                                        before[key][field],decision['entry'][field]))
    counts = Counter(e['language'] for e in current['entries'])
    return {'summary': [('Nguồn hiện hành',current['package_ref']),
                        ('Batch đã nhập / đã chuẩn bị',f"{current['version']}/{manifest['batch_count']}"),
                        ('Mục base trước sửa',len(base['entries'])),('Mục bản sửa nguồn',len(source['entries'])),
                        ('Mục hiện hành',len(current['entries'])),('Version',current['version']),
                        ('Revision nguồn',source['revision']),('Complete',current['complete']),
                        ('Đích cập nhật khi được giao batch mới',selected['update_ref'])],
        'languages': [('EN',counts['en']),('VI',counts['vi'])], 'removed':removed,'definitions':definitions,
        'version':current['version'],'batch_count':manifest['batch_count'],'entries':len(current['entries']),
        'checks': [('Ref/hash/base/correction/nguồn',True,'Reader tái dựng và đối soát artifact'),
                   ('Khóa đã loại không có trong gói',not bool(blocked & set(after)),f'{len(blocked)} khóa chặn'),
                   ('Nội dung sửa được giữ',preserved,'Không lấy mục trùng sau ghi đè'),
                   ('Hoàn tất toàn bộ glossary',True if current['complete'] else None,
                    f"{current['version']}/{manifest['batch_count']} batch; không là duyệt nghĩa toàn bộ")],
        'details': [(current['package_ref'],current['package_sha256'],current['package_file_sha256']),
                    _detail(root,base_path,base),_detail(root,correction_path,correction),
                    _detail(root,binding_path,selected)]}


def hien_bang(cot, dong):
    """Hiển thị bảng nhỏ; escape text dữ liệu, không thực thi HTML/Markdown trong câu."""
    from IPython.display import Markdown, display
    def cell(value):
        return html.escape('Chưa biết' if value is None else str(value)).replace('|', '&#124;').replace('\n', '<br>')
    lines = ['| ' + ' | '.join(cell(x) for x in cot) + ' |', '|' + '|'.join('---' for _ in cot) + '|']
    lines.extend('| ' + ' | '.join(cell(x) for x in row) + ' |' for row in dong)
    display(Markdown('\n'.join(lines)))


def hien_kiem_tra(checks):
    hien_bang(['Nội dung kiểm', 'Trạng thái', 'Căn cứ / giới hạn'],
              [(name, 'Chờ' if ok is None else 'Đạt' if ok else 'Lỗi', note) for name, ok, note in checks])


def hien_chi_tiet(rows):
    from IPython.display import HTML, display
    body = ''.join('<tr>' + ''.join('<td>' + html.escape(str(x)) + '</td>' for x in row) + '</tr>' for row in rows)
    display(HTML('<details><summary>Chi tiết ref/hash đầy đủ</summary><table><tr><th>Ref</th>'
                 '<th>Payload SHA256</th><th>Byte SHA256</th></tr>' + body + '</table></details>'))
