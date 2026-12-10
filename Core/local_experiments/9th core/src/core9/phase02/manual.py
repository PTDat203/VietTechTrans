"""Lệnh CMD đã pin; ready chỉ đọc CPU, các bước khác cần người dùng gọi riêng."""

from pathlib import Path
import shutil

from core9.phase01.storage import digest, checked_document
from .checkpoint import decode
from .configuration import load_config, COMPLETION_COMMANDS
from .local_model import file_sha256, verify_local_snapshot
from .completion import need
from .workspace import TeacherWorkspace

PROFILE = 'configs/phase02/manual-run.json'
A_RELEASE_ACTIONS = ('merge', 'verify-merged-validation', 'freeze', 'test', 'handoff')
ACTIONS = ('ready', 'train', 'pause', 'resume', 'checkpoint-validation', *COMPLETION_COMMANDS,
           *(action + '-a' for action in A_RELEASE_ACTIONS))


def profile(root):
    root = Path(root)
    value = checked_document(decode((root / PROFILE).read_bytes()))
    need(value['kind'] == 'phase02-manual-run', 'Sai manual profile')
    ws = TeacherWorkspace(root, value['run_id'], execution_enabled=True)
    # Ref profile là cấu hình local đáng tin; chỉ nhận đường dẫn bên trong project.
    from core9.phase01.holdout_reader import _safe_path
    for key in ('config', 'audit', 'preflight'):
        record = value[key]
        path = _safe_path(root, record['ref'], prefix='artifacts/phase02')
        need(file_sha256(path) == record['sha256'], 'Manual profile khác pin: ' + key)
    config = load_config(root / value['config']['ref'])
    need(config['execution_enabled'] is True, 'Manual execution profile chưa mở; default config vẫn đóng')
    return value, config, ws


def command(root, action):
    need(action in ACTIONS and action != 'ready', 'Sai thao tác CMD')
    value, _, _ = profile(root)
    is_a = action.endswith('-a') and action[:-2] in A_RELEASE_ACTIONS
    command_name = action[:-2] if is_a else action
    args = [command_name, '--project-root', str(root), '--config', str(Path(root) / value['config']['ref']),
            '--run-id', value['run_id'], '--execute']
    if is_a:
        args += ['--release-variant', 'merge-a']
    if action in ('train', 'resume', 'checkpoint-validation'):
        args += ['--audit-ref', value['audit']['ref'], '--audit-sha256', value['audit']['sha256'],
                 '--preflight-ref', value['preflight']['ref'], '--preflight-sha256', value['preflight']['sha256']]
    return args


def readiness(root):
    """Không hỏi CUDA, nạp model/tokenizer, mở test hoặc thay đổi file."""
    value, config, ws = profile(root)
    from .backend import require_baseline
    from .dataset import load_split, read_handoff_metadata
    from .tokenization import translation_examples
    verify_local_snapshot(root, config['model'])
    validation = translation_examples(load_split(root, config, split='validation', usage='baseline_validation')['records'])
    require_baseline(ws, config, validation)
    baseline = checked_document(decode(ws.path('evaluation/validation/baseline/report.json').read_bytes()))
    manifest, _ = read_handoff_metadata(root, config)
    planned = ((sum(manifest['counts']['train'].values()) * 2 + 7) // 8) * config['training']['max_epochs']
    free = shutil.disk_usage(root).free
    need(free >= config['runtime']['disk_budget_bytes'], 'Đĩa dưới mức trống tối thiểu đã pin')
    existing_run = ws.path('run.json').exists()
    state = decode(ws.path('status.json').read_bytes()) if existing_run and ws.path('status.json').exists() else None
    need(state is None or isinstance(state, dict), 'Status train không phải object')
    training_status = state.get('status') if state is not None else None
    training_completed = training_status == 'training_completed'
    if state is not None:
        need(state.get('mode') == 'teacher_lora' and state.get('purpose') == 'train'
             and state.get('binding', {}).get('run_id') == ws.run_id, 'Status không thuộc run train này')
    if training_completed:
        need(state.get('teacher_trained') is True and state.get('optimizer_step') == planned
             and state.get('planned_updates') == planned
             and state.get('epoch_index') == config['training']['max_epochs']
             and state.get('micro_batches') == sum(manifest['counts']['train'].values()) * 2 * config['training']['max_epochs'],
             'Status hoàn tất nhưng counters train chưa đủ')
    return {'run_id': value['run_id'], 'baseline_outputs': baseline['count'],
            'baseline_cap_hits': baseline['generation_statistics']['cap_hits'], 'planned_updates': planned,
            'free_disk_bytes': free, 'minimum_free_bytes': config['runtime']['disk_budget_bytes'],
            'retention': config['runtime']['checkpoint_retention'], 'full_disk_requirement_measured': False,
            'existing_training_run': existing_run, 'training_status': training_status,
            'training_completed': training_completed,
            'model_loaded': False, 'gpu_queried': False, 'test_opened': False,
            'next_action': None if training_completed else ('resume' if existing_run else 'train'),
            'automatic_next_action': False}
