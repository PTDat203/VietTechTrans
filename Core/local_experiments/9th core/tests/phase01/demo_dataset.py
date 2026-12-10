"""Project fixture cho đường file/finalize/export; không dùng corpus hoặc model."""

from pathlib import Path
from types import SimpleNamespace
import json
import re
import tempfile

from core9.phase01.contracts import GROUPS, GenerationRequest
from core9.phase01.glossary_files import GlossaryFileWorkspace
from core9.phase01.holdout import lock_holdout, select_holdout
from core9.phase01.official_files import (export_official, finalize_official, input_spec,
                                         official_status, process_official)
from core9.phase01.raw_files import save_raw_response
from core9.phase01.storage import SyntheticWorkspace, atomic_document, canonical, checked_document, digest


def setup_project(workspace, project_root):
    """Quota/source/action nhỏ chỉ trong project giả, không ghi config project thật."""
    root = Path(project_root)
    project = workspace.root / 'official-file-project'
    cfg = project / 'configs/phase01'
    cfg.mkdir(parents=True)
    for name in ('project.toml', 'policy.json', 'generation.json', 'holdout.json', 'active_holdout.json', 'glossary.json', 'processing-files.json'):
        (cfg / name).write_bytes((root / 'configs/phase01' / name).read_bytes())
    def actions(processing=False, export=False, glossary=False):
        path = cfg / 'project.toml'
        value = path.read_text(encoding='utf-8')
        for key, flag in dict(processing=processing, export=export, glossary=glossary).items():
            value = re.sub(rf'(?m)^{key} = (true|false)$', f'{key} = {str(flag).lower()}', value)
        path.write_text(value, encoding='utf-8')
    actions(processing=True)
    policy = {'schema_version': 1, 'targets': {'train': {g: 2 for g in GROUPS},
        'validation': {g: 1 for g in GROUPS}, 'test': {g: 1 for g in GROUPS}}}
    (cfg / 'policy.json').write_bytes(canonical(policy))
    rows = []
    for group in GROUPS:
        for ordinal, split in enumerate(('validation', 'test')):
            rows.append({'status': 'accepted', 'pair': {'pair_id': f'fixture-{split}-{group}',
                'en': f'SYNTHETIC held EN {split} {group}', 'vi': f'GIẢ LẬP held VI {split} {group}',
                'group': group, 'data_type': 'real', 'development_use': split == 'validation',
                'permitted_uses': ['research', split], 'context': 'SYNTHETIC source context',
                'source': {'project_ref': 'synthetic-source', 'source_ref': 'fixture-source', 'ordinal': ordinal,
                           'rights_evidence_ref': 'rights', 'attribution_ref': 'credit'}}})
    source = workspace.path('official-fixture-source.json')
    source.write_bytes(canonical({'schema_version': 1, 'source_project': 'synthetic-source', 'records': rows,
        'evidence': {'rights': 'SYNTHETIC permitted research/splits',
                     'credit': canonical({'full_notice': 'SYNTHETIC FULL NOTICE', 'author': 'fixture'}).decode('utf-8')}}))
    selection = select_holdout(source, {s: policy['targets'][s] for s in ('validation', 'test')},
                               seed=17, purpose='research', workspace=workspace)
    lock = lock_holdout(selection, workspace.root / 'official-fixture-lock.json', workspace=workspace).membership_ref
    locked = workspace.read(lock, checked=True)
    lock_ref = 'data/holdout/fixture/lock.json'
    path = project / lock_ref
    path.parent.mkdir(parents=True)
    path.write_bytes(lock.read_bytes())
    atomic_document(cfg / 'active_holdout.json', {'schema_version': 1, 'status': 'ready',
                    'membership_ref': lock_ref, 'membership_sha256': digest(locked)})
    settings = json.loads((cfg / 'processing-files.json').read_text(encoding='utf-8'))
    return SimpleNamespace(project=project, cfg=cfg, actions=actions, membership=locked,
                           lock=path, settings=settings, policy=policy)


def run_official_demo(project_root):
    root = Path(project_root).resolve()
    if root != Path(__file__).resolve().parents[2]:
        raise ValueError('Chỉ minh họa đúng project')
    base = root / 'tests/.synthetic_runs'
    base.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='official-notebook-', dir=base) as temporary:
        ws = SyntheticWorkspace(Path(temporary))
        f = setup_project(ws, root)
        before = f.lock.read_bytes()
        def receive(bid, group, rows):
            raw = canonical({'batch_id': bid, 'pairs': [dict(en=en, vi=vi, group=group) for en, vi in rows]})
            path = save_raw_response(f.project, 'official', GenerationRequest(bid, group, 50), raw,
                                     received_from='SYNTHETIC manual fixture', execute=True)
            return input_spec(path.relative_to(f.project).as_posix(), received_from='SYNTHETIC manual fixture')
        hold = f.membership['validation'][0]
        one = receive('fixture-first', 'general', [('SYNTHETIC cache alpha', 'GIẢ LẬP bộ nhớ đệm alpha'),
            ('', 'GIẢ LẬP rỗng'), (hold['en'], hold['vi']), ('https://a.example', 'https://b.example')])
        first = process_official(f.project, [one], execute=True)
        next_files = [receive('fixture-next', 'general', [('SYNTHETIC cache alpha', 'GIẢ LẬP bộ nhớ đệm alpha'),
                        ('SYNTHETIC cache beta', 'GIẢ LẬP bộ nhớ đệm beta')])]
        for group in ('it_communication', 'it_technical'):
            next_files.append(receive('fixture-' + group, group,
                [(f'SYNTHETIC EN {group} {i}', f'GIẢ LẬP VI {group} {i}') for i in range(2)]))
        process_official(f.project, next_files, execute=True)
        replay = process_official(f.project, [one], execute=True)
        f.actions(processing=True, export=True)
        finalized = finalize_official(f.project, execute=True)
        exported = export_official(f.project, execute=True)
        manifest = checked_document(json.loads((f.project / exported['manifest_ref']).read_text(encoding='utf-8')))
        for split in ('validation', 'test'):
            payload = checked_document(json.loads((f.project / manifest['artifacts'][split]['ref']).read_text(encoding='utf-8')))
            assert payload['records'] == f.membership[split] and payload['evidence'] == f.membership['evidence']
        f.actions(glossary=True)
        reader = GlossaryFileWorkspace(f.project, session_ref='data/glossary/producer-fixture',
            train_ref=finalized['train_ref'], train_sha256=finalized['train_sha256'], execute=True)
        assert f.lock.read_bytes() == before
        f.actions()
        return {'synthetic': True, 'first_clean': first['clean_by_group'],
                'final_clean': replay['clean_by_group'],
                'export_counts': exported['counts'], 'glossary_reader_records': len(reader.train['accepted']),
                'holdout_membership_credit_unchanged': True, 'runtime_verified': False}
