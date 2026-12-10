"""Notebook dùng chung API glossary; response dưới đây là fixture viết tay."""

from pathlib import Path
import tempfile

from core9.phase01.contracts import GROUPS
from core9.phase01.generation import create_run, prepare_batch
from core9.phase01.glossary import (collect_candidates, export_glossary, glossary_report,
    load_settings, prepare_glossary_batch, process_glossary_response, receive_glossary_response)
from core9.phase01.holdout import lock_holdout, select_holdout
from core9.phase01.processing import finalize_train, process_batch
from core9.phase01.storage import SyntheticWorkspace, canonical


def run_glossary_demo(project_root):
    root = Path(project_root).resolve()
    if root != Path(__file__).resolve().parents[2]:
        raise ValueError('Chỉ minh họa tại đúng project')
    base = root / 'tests/.synthetic_runs'
    base.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='glossary-notebook-', dir=base) as temporary:
        ws = SyntheticWorkspace(Path(temporary))

        def write(name, value):
            path = ws.path(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(canonical(value))
            return path

        rows = [{'status': 'accepted', 'pair': {
            'pair_id': f'fixture-holdout-{split}', 'en': f'SYNTHETIC holdout EN {split}',
            'vi': f'GIẢ LẬP holdout VI {split}', 'group': 'general', 'data_type': 'real',
            'development_use': False, 'permitted_uses': ['research', split],
            'source': {'project_ref': 'synthetic-source', 'source_ref': 'fixture', 'ordinal': i,
                       'rights_evidence_ref': 'rights', 'attribution_ref': 'credit'}}}
            for i, split in enumerate(('validation', 'test'))]
        source = write('source.json', {'schema_version': 1, 'source_project': 'synthetic-source',
                       'records': rows, 'evidence': {'rights': 'SYNTHETIC permission', 'credit': 'SYNTHETIC credit'}})
        one = {g: int(g == 'general') for g in GROUPS}
        selection = select_holdout(source, {'validation': one, 'test': one}, seed=17, purpose='research', workspace=ws)
        holdout = lock_holdout(selection, ws.root / 'holdout.json', workspace=ws)
        targets = {g: 2 * int(g == 'it_technical') for g in GROUPS}
        train = create_run(holdout, targets, max_batches=1, batch_pair_limit=2, request_byte_limit=10000, workspace=ws)
        req = prepare_batch('fixture-train', 'it_technical', 2, holdout=holdout, runtime_ready=True, workspace=ws)
        raw = write('responses/fixture-train.json', {'batch_id': req.batch_id, 'pairs': [
            {'en': f'SYNTHETIC cache {s}', 'vi': f'GIẢ LẬP bộ nhớ đệm {s}', 'group': 'it_technical'} for s in ('alpha', 'beta')]})
        process_batch(req, raw, holdout=holdout, accepted_train_ref=train, workspace=ws)
        finalize_train(train, targets, workspace=ws)
        ref = collect_candidates(train, destination=Path('glossary'), settings=load_settings(root), workspace=ws)
        for stage in ('identify', 'define'):
            while (request := prepare_glossary_batch(ref, stage, workspace=ws)) is not None:
                if stage == 'identify':
                    values = []
                    for item in request['items']:
                        selected = item['term'] in ('cache', 'bộ nhớ đệm')
                        values.append({'candidate_id': item['candidate_id'], 'status': 'it' if selected else 'not_it',
                                       'reason': 'SYNTHETIC fixture, không là quyết định Luna'})
                    response = {'batch_id': request['batch_id'], 'decisions': values}
                else:
                    response = {'batch_id': request['batch_id'], 'definitions': [
                        {'entry_id': item['entry_id'], 'definition_en': 'SYNTHETIC authored definition.',
                         'definition_vi': 'GIẢ LẬP định nghĩa riêng.'} for item in request['items']]}
                inbox = write('inbox/' + request['batch_id'] + '.json', response)
                receive_glossary_response(ref, request['batch_id'], inbox, workspace=ws)
                process_glossary_response(ref, request['batch_id'], workspace=ws)
        output = export_glossary(ref, destination=Path('glossary/export.json'), workspace=ws)
        result = ws.read(output, checked=True)
        return {'synthetic': True, 'runtime_verified': False, 'complete': result['complete'],
                'entries_exported': len(result['entries']),
                'languages': sorted({e['language'] for e in result['entries']}),
                'report': glossary_report(ref, workspace=ws)}
