"""Quyết định original và số liệu chênh lệch; không model, GPU hoặc corpus test."""

from core9.phase01.storage import PipelineError, checked_document
from .checkpoint import decode, byte_hash
from .contracts import COMPARISON_POLICY, RELEASE_DECISION_REF, validate_release_decision


def checked_decision(ws, expected):
    """Đọc đúng config chủ dự án, kiểm toàn bộ pin với evidence đã xác minh."""
    if ws.release_variant != 'original':
        raise PipelineError('Quyết định hiện hành chỉ chọn original; A là phương án phụ')
    from core9.phase01.holdout_reader import _safe_path
    path = _safe_path(ws.project_root, RELEASE_DECISION_REF, prefix='configs/phase02')
    raw = path.read_bytes()
    value = checked_document(decode(raw))
    validate_release_decision(value)
    if any(value[key] != wanted for key, wanted in expected.items()):
        raise PipelineError('Quyết định release sai run/config/selection/artifact/report/hash')
    return value, {'ref': RELEASE_DECISION_REF, 'sha256': byte_hash(raw)}


def difference_summary(reference, actual, before, after):
    """Chỉ mô tả; không accepted, tolerance hoặc kết luận chất lượng đúng/sai."""
    if len(before) != len(after) or not before:
        raise PipelineError('Đối chiếu thiếu output hoặc rỗng')
    if any(a['sample_id'] != b['sample_id'] for a, b in zip(before, after)):
        raise PipelineError('Đối chiếu sai membership/thứ tự')
    fields = ('prediction', 'raw_prediction', 'generated_tokens', 'cap_hit', 'eos_found')

    def counts(pairs):
        different = [a['sample_id'] for a, b in pairs if a != b]
        text_ids = [a['sample_id'] for a, b in pairs if a['prediction'] != b['prediction']]
        return {'count': len(pairs), 'different_row_count': len(different),
                'different_row_percent': 100 * len(different) / len(pairs) if pairs else 0.0,
                'different_sample_ids': different, 'different_text_count': len(text_ids),
                'same_text_count': len(pairs) - len(text_ids),
                'different_text_percent': 100 * len(text_ids) / len(pairs) if pairs else 0.0,
                'fields': {key: [a['sample_id'] for a, b in pairs if a.get(key) != b.get(key)]
                           for key in fields}}

    pairs = list(zip(before, after))
    grouped = {direction: {group: counts([(a, b) for a, b in pairs
                   if a['direction'] == direction and (group == 'all' or a['group'] == group)])
                   for group in groups} for direction, groups in reference['metrics'].items()}
    deltas = {direction: {group: {metric: values[metric] - reference['metrics'][direction][group][metric]
                  for metric in ('chrf++', 'bleu')} for group, values in groups.items()}
                  for direction, groups in actual['metrics'].items()}
    return {'policy': COMPARISON_POLICY, 'outputs': counts(pairs), 'by_direction_group': grouped,
            'metrics': {'before': reference['metrics'], 'after': actual['metrics'],
                        'delta_after_minus_before': deltas},
            'generation_statistics': {'before': reference['generation_statistics'],
                                      'after': actual['generation_statistics']}}
