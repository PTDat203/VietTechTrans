"""Bảng trình bày chỉ đọc; không gọi backend, CUDA, generator hay reader test."""

from pathlib import Path

from core9.phase01.notebook_views import hien_bang, hien_kiem_tra, hien_chi_tiet
from core9.phase01.storage import checked_document, digest
from .checkpoint import byte_hash, decode
from .completion import document, need, pin
from .local_model import file_sha256
from .manual import profile
from .validation import corpus_metrics, read_validation_artifact, remove_prefix


STAGES = {
    'baseline': ('Baseline trước train', 'evaluation/validation/baseline/report.json'),
    'train': ('Train và pause/resume', 'status.json'),
    'selection': ('Chọn teacher sau validation', 'release/selection.json'),
    'merge': ('Merge và mức khác nhau trên validation', 'release/merge-verification.json'),
    'test': ('Khóa teacher và test cuối', 'release/test-summary.json'),
    'handoff': ('Bàn giao phase 3', 'release/phase03-handoff.json'),
}


def _checked_test_tables(root, ws, config, item, *, source_v2, expected_freeze, source_freeze):
    """Kiểm summary và report con bằng file đã lưu; không mở corpus hoặc model."""
    from . import test_policy
    tables = []
    from .dataset import read_handoff_metadata
    from .backend import _validation_binding
    manifest, _ = read_handoff_metadata(root, config)
    expected_count = sum(manifest['counts']['test'].values()) * 2
    need(item.get('kind') == 'phase02-final-test'
         and type(item.get('schema_version')) is int
         and item['schema_version'] == (2 if source_v2 else 1)
         and item.get('run_id') == ws.run_id and item.get('selection_after_test') is False,
         'Test summary sai schema/run hoặc dùng test chọn teacher')
    need(isinstance(item.get('reports'), dict) and set(item['reports']) == {'baseline', 'merged'}
         and type(item.get('count_per_model')) is int and item['count_per_model'] == expected_count,
         'Test chưa đầy đủ hai model hoặc không phủ đủ split')
    need(item.get('freeze') == expected_freeze and item.get('test_protocol') == ('source-v2' if source_v2 else None),
         'Test summary khác freeze/protocol')
    identity_fields = ('sample_id', 'pair_id', 'group', 'direction')
    expected_membership = None
    if source_v2:
        from core9.phase01.holdout_reader import _safe_path
        audit_pin = source_freeze['source_audit']
        audit_raw = _safe_path(root, audit_pin['ref'], prefix='artifacts/phase02').read_bytes()
        need(byte_hash(audit_raw) == audit_pin['sha256'], 'Test source audit đổi sau kiểm freeze')
        audit = checked_document(decode(audit_raw))
        expected_membership = [{key:sample[key] for key in identity_fields} for sample in audit['samples']]
    for name, record in item['reports'].items():
        expected_ref = (test_policy.output_ref(name) if source_v2 else ws.test_ref(name)) + '/report.json'
        need(record == pin(ws, expected_ref), 'Test report sai model/ref/hash')
        report, report_hash = read_validation_artifact(ws.path(record['ref']).parent, expected_kind='phase02-test')
        need(report_hash == record['sha256'] and report['count'] == item['count_per_model'], 'Test report sai hash/count')
        binding = {**_validation_binding(config, expected_freeze if name == 'merged' else 'pretrained'),
                   'split': 'test'}
        if source_v2:
            binding['test_input_policy'] = test_policy.input_binding(ws, source_freeze)
            need(report['identity']['examples_sha256'] == source_freeze['examples_sha256'],
                 'Test report sai membership source-v2')
        need(report['identity']['binding'] == binding
             and report['identity']['decoding'] == config['evaluation']['decoding']
             and report['identity']['metric_config'] == config['evaluation'],
             'Test report sai model/config/source policy')
        predictions_raw = ws.path(record['ref']).with_name('predictions.jsonl').read_bytes()
        need(byte_hash(predictions_raw) == report['prediction_sha256'], 'Test predictions đổi sau kiểm report')
        predictions = [decode(line) for line in predictions_raw.splitlines()]
        need(len(predictions) == report['count']
             and all(isinstance(row, dict)
                     and all(isinstance(row.get(key), str) for key in
                             (*identity_fields, 'raw_prediction', 'prediction', 'reference'))
                     and row['sample_id'] and row['pair_id']
                     and row['direction'] in config['evaluation']['directions'] for row in predictions),
             'Test predictions sai count/schema nhận dạng hoặc văn bản')
        need(len({row['sample_id'] for row in predictions}) == report['count'], 'Test predictions trùng sample ID')
        if expected_membership is not None:
            need([{key:row[key] for key in identity_fields} for row in predictions] == expected_membership,
                 'Test predictions khác ID/thứ tự/group/hướng của source audit')
        need(all(row['prediction'] == remove_prefix(row['raw_prediction'],
                 'vi' if row['direction'] == 'en_to_vi' else 'en') for row in predictions),
             'Test prediction khác raw output/policy prefix')
        need(report['metrics'] == corpus_metrics(predictions, config['evaluation']),
             'Metric test khác predictions/reference đã lưu')
        tables.append(('Metric test ' + name, ['Hướng', 'Group', 'Số mẫu', 'chrF++', 'BLEU'],
            [(d, g, m['count'], m['chrf++'], m['bleu']) for d, groups in report['metrics'].items() for g, m in groups.items()]))
    return tables


def load_view(root, stage, *, release_variant='original'):
    """Không có artifact thì báo chờ; có file sai/hash sai thì báo lỗi, không bỏ qua."""
    root = Path(root)
    value, config, ws = profile(root)
    from .workspace import TeacherWorkspace
    ws = TeacherWorkspace(root, ws.run_id, execution_enabled=True, release_variant=release_variant)
    title, ref = STAGES[stage]
    if stage in ('merge', 'test', 'handoff'):
        ref = ws.release_ref({'merge': 'merge-verification.json', 'test': 'test-summary.json',
                              'handoff': 'phase03-handoff.json'}[stage])
        if release_variant == 'merge-a':
            title += ' — A'
    if stage == 'merge' and release_variant == 'original' and ws.path('release/merge-comparison.json').exists():
        ref = 'release/merge-comparison.json'
    from .contracts import TEST_SOURCE_POLICY_REF
    from . import test_policy
    source_v2 = (release_variant == 'original' and stage in ('test','handoff')
                 and (root / TEST_SOURCE_POLICY_REF).exists())
    if source_v2:
        ref = test_policy.SUMMARY_REF if stage == 'test' else test_policy.HANDOFF_REF
        title += ' — source-v2'
    path = ws.path(ref)
    details = [(value['config']['ref'], digest(config), value['config']['sha256'])]
    rows = [('Run', ws.run_id), ('Đầu ra cần đọc', ws.ref + '/' + ref)]
    checks = [('Profile/config/audit/proof đúng hash', True, 'Chỉ xác minh file; không chạy lại GPU preflight')]
    tables = []
    verification_scope = None
    if stage == 'baseline':
        from .dataset import read_handoff_metadata
        from .configuration import training_arithmetic
        manifest, _ = read_handoff_metadata(root, config)
        arithmetic = training_arithmetic(config, manifest['counts'])
        tables.append(('Dữ liệu đã pin', ['Split', 'Số cặp', 'Số mẫu hai hướng'],
            [(split, sum(counts.values()), sum(counts.values())*2) for split, counts in manifest['counts'].items()]))
        tables.append(('Thông số teacher', ['Thành phần', 'Giá trị'], [
            ('Base pretrained', config['model']['id']), ('LoRA dùng chung', 'r4 / alpha8 / q,v / hai hướng'),
            ('Epoch / batch / accumulation', ' / '.join(str(config['training'][k]) for k in
                ('max_epochs', 'micro_batch_size', 'gradient_accumulation_steps'))),
            ('Update mỗi epoch', arithmetic['conditional_updates_per_epoch']),
            ('LR / precision', '2e-4 / FP16 / gradient checkpointing'),
            ('Sinh validation/test', config['evaluation']['decoding']),
            ('Cap-hit', config['evaluation'].get('cap_hit_policy', 'stop'))]))
    if not path.exists():
        rows.append(('Kết quả', 'Chưa thực hiện / chưa có artifact hoàn tất'))
        checks.append((title, None, 'Không suy hoàn tất từ code hoặc kế hoạch'))
        intermediate = {'selection': 'review/draft.json', 'merge': ws.release_ref('teacher-merged/artifact.json'),
                        'test': test_policy.FREEZE_REF if source_v2 else ws.release_ref('freeze.json')}.get(stage)
        if intermediate and ws.path(intermediate).exists():
            if stage == 'merge':
                from .completion import verify_snapshot
                verify_snapshot(ws, config)
            elif stage == 'test':
                from .completion import verify_freeze
                if source_v2: test_policy.verify_test_freeze(ws, config)
                else: verify_freeze(ws, root, config)
            rows.append(('Đầu ra trung gian đã có; bước chính còn chờ', intermediate))
        elif source_v2 and ws.path('release/freeze.json').exists():
            from .completion import verify_freeze
            verify_freeze(ws, root, config)
            rows.append(('Teacher freeze2 đã có; chưa có test freeze3', 'Người dùng gọi prepare-test-v2, không tự chạy'))
    elif stage == 'train':
        state = decode(path.read_bytes())
        need(state.get('mode') == 'teacher_lora' and state.get('purpose') == 'train', 'Status không thuộc train chính')
        rows += [(key, state.get(key)) for key in ('status', 'stage', 'epoch_index', 'micro_batches',
                    'optimizer_step', 'planned_updates', 'loss', 'lr', 'teacher_trained', 'last_checkpoint')]
        checks.append(('Trạng thái đã lưu', None, 'Ảnh chụp lần ghi cuối; không chứng minh tiến trình hiện đang chạy'))
    else:
        if stage == 'baseline':
            from .backend import _validation_binding
            report, _ = read_validation_artifact(path.parent)
            need(report['identity']['binding'] == _validation_binding(config, 'pretrained')
                 and report['identity']['decoding'] == config['evaluation']['decoding']
                 and report['identity']['metric_config'] == config['evaluation'], 'Baseline khác cấu hình')
            item = report
            rows += [('Kết quả', 'Đã có report/predictions đúng hash'), ('Số output', report['count']),
                     ('Cap-hit (vẫn tính metric)', report['generation_statistics']['cap_hits'])]
            tables.append(('Metric baseline', ['Hướng', 'Group', 'Số mẫu', 'chrF++', 'BLEU'],
                [(d, g, m['count'], m['chrf++'], m['bleu']) for d, groups in report['metrics'].items() for g, m in groups.items()]))
        elif stage == 'selection':
            from .completion import selection
            item = selection(ws, root, config)
            rows += [('Quyết định', item['review']['decision']), ('Người review', item['review']['reviewer']),
                     ('Lý do', item['review']['reason']), ('Checkpoint', item['evidence']['checkpoint']['ref'])]
        elif stage == 'merge':
            from .completion import comparison_details, verify_snapshot, release_comparison
            from .release_policy import difference_summary
            verify_snapshot(ws, config)
            item = document(path)
            if ref == 'release/merge-comparison.json':
                need(item == release_comparison(ws, root, config), 'Báo cáo chênh lệch khác bằng chứng thật')
                summary = item['summary']
                rows += [('Nguồn teacher đã chọn', item['artifact']['ref']),
                         ('Quyết định release', item['release_decision'])]
            else:
                legacy, reference, actual, before, after = comparison_details(ws, root, config)
                need(item == legacy, 'Merge proof lịch sử khác so sánh thực')
                summary = difference_summary(reference, actual, before, after)
                rows += [('Đang đọc format exact lịch sử; không là gate chất lượng', ref),
                         ('accepted cũ (giữ nguyên lịch sử)', item['comparison']['accepted'])]
            rows += [(key, summary['outputs'][key]) for key in
                     ('count', 'different_text_count', 'different_text_percent', 'different_row_count')]
            tables.append(('Metric sau − trước merge', ['Hướng', 'Group', 'Δ chrF++', 'Δ BLEU'],
                [(d, g, m['chrf++'], m['bleu']) for d, groups in
                 summary['metrics']['delta_after_minus_before'].items() for g, m in groups.items()]))
            checks.append(('Đối chiếu artifact/report/binding', True,
                           'Báo chênh lệch, không gán đạt/trượt do khác output hoặc metric'))
        else:
            from .completion import verify_freeze
            verify_freeze(ws, root, config)
            source_freeze = test_policy.verify_test_freeze(ws, config) if source_v2 else None
            expected_freeze = pin(ws, test_policy.FREEZE_REF if source_v2 else ws.release_ref('freeze.json'))
            item = document(path)
            if stage == 'test':
                tables.extend(_checked_test_tables(root, ws, config, item, source_v2=source_v2,
                    expected_freeze=expected_freeze, source_freeze=source_freeze))
                rows += [('Số output mỗi model', item['count_per_model']), ('Dùng test chọn teacher', item['selection_after_test'])]
            else:
                from .contracts import COMPARISON_POLICY
                need(release_variant == 'original' and type(item.get('schema_version')) is int
                     and item['schema_version'] == (3 if source_v2 else 2)
                     and item.get('test_protocol') == ('source-v2' if source_v2 else None)
                     and item.get('kind') == 'phase03-teacher-handoff' and item.get('run_id') == ws.run_id
                     and item.get('model_ref') == 'release/teacher-merged'
                     and item.get('release_variant') == 'original' and item.get('policy') == COMPARISON_POLICY
                     and item.get('teacher_config') == config
                     and item.get('phase03_method') == 'shrink-t5-and-copy-compatible-weights'
                     and item.get('teacher_generated_training_labels') is False
                     and item.get('student_quality_verified') is False
                     and item.get('glossary_role') == 'independent-lookup-on-output-B',
                     'Handoff sai schema/run/model/method/policy hoặc phạm vi')
                refs = {'model_manifest':'release/teacher-merged/artifact.json','freeze':'release/freeze.json',
                        'selection':'release/selection.json','merge_verification':'release/merge-verification.json',
                        'merge_comparison':'release/merge-comparison.json',
                        'test_summary':test_policy.SUMMARY_REF if source_v2 else 'release/test-summary.json'}
                for key, expected_ref in refs.items():
                    need(item[key] == pin(ws, expected_ref), 'Handoff sai ref/hash: ' + key)
                need(item['release_decision'] == verify_freeze(ws, root, config)['release_decision'],
                     'Handoff sai quyết định release')
                if source_v2:
                    need(item.get('test_protocol') == 'source-v2' and item.get('schema_version') == 3
                         and item['test_freeze'] == expected_freeze
                         and item['test_input_policy'] == source_freeze['source_policy']
                         and item['test_source_audit'] == source_freeze['source_audit'], 'Handoff sai test source-v2')
                summary = document(ws.path(refs['test_summary']))
                _checked_test_tables(root, ws, config, summary, source_v2=source_v2,
                    expected_freeze=expected_freeze, source_freeze=source_freeze)
                rows += [(k, item[k]) for k in ('model_ref', 'phase03_method', 'teacher_generated_training_labels', 'student_quality_verified')]
            verification_scope = {'artifact_integrity_verified': True,
                'prediction_ids_checked_against_source_audit': source_v2,
                'saved_prediction_metrics_recomputed': True,
                'reference_checked_against_locked_corpus': False, 'test_corpus_opened': False}
            checks += [('ID/thứ tự test theo audit nguồn', True if source_v2 else None,
                        'Đối chiếu từng ID/pair/group/hướng' if source_v2 else
                        'Legacy không có audit nguồn; chỉ kiểm ID duy nhất, chưa đối chiếu membership'),
                       ('Metric test từ predictions/reference đã lưu', True,
                        'Tính lại metric; kiểm hash, flags và policy prefix, không sinh bản dịch'),
                       ('Reference test so với corpus đã khóa', None,
                        'Chưa đối chiếu trong view; không mở corpus test và không thay gate của producer handoff')]
            rows.append(('Phạm vi kiểm reference', 'Chỉ reference đã lưu trong predictions; chưa đối chiếu corpus gốc'))
        details.append((ws.ref + '/' + ref, digest(item), file_sha256(path)))
        checks.append(('Đọc artifact và kiểm liên kết của bước', True, 'Không chạy model hoặc ghi lại artifact'))
    rows += [('Train tự động từ notebook', False), ('Mở corpus test từ notebook', False)]
    return {'title': title, 'rows': rows, 'checks': checks, 'details': details, 'tables': tables,
            'verification_scope': verification_scope}


def present(view):
    hien_bang(['Nội dung', 'Giá trị / trạng thái'], view['rows'])
    for title, columns, rows in view['tables']:
        from IPython.display import display, Markdown
        display(Markdown('**' + title + '**'))
        hien_bang(columns, rows)
    hien_kiem_tra(view['checks'])
    hien_chi_tiet(view['details'])
