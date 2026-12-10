"""Read-only report views. No model imports, inference, corpus/prediction decoding."""
from core9.phase01.storage import digest
from .workspace import Phase3Workspace, json_file, need, safe_path


SECTIONS = {
    'overview':('status.json',),
    'source':(),
    'candidate':('candidate/manifest.json','verification/report.json'),
    'validation':('validation/report.json','validation/comparison.json'),
    'resources_lookup':('benchmark-teacher/report.json','benchmark-a/report.json','lookup/report.json'),
    'release':('release/freeze.json','test/report.json','test/comparison.json','handoff/phase04-handoff.json'),
}

KINDS = {'candidate/manifest.json':'phase03-candidate-snapshot',
         'verification/report.json':'phase03-official-copy-verification',
         'validation/report.json':'phase03-validation','test/report.json':'phase03-test',
         'validation/comparison.json':'phase03-metric-comparison','test/comparison.json':'phase03-metric-comparison',
         'benchmark-teacher/report.json':'phase03-resource-report','benchmark-a/report.json':'phase03-resource-report',
         'lookup/report.json':'phase03-lookup-report','release/freeze.json':'phase03-freeze',
         'handoff/phase04-handoff.json':'phase04-student-handoff'}


def checked_metadata(ws, config, ref):
    report = json_file(ws.path(ref))
    if ref == 'status.json':
        need(report.get('status') in ('running','completed','paused','failed','interrupted'), 'Status sai phạm vi')
        return report
    need(type(report.get('schema_version')) is int and report['schema_version'] == 1
         and report.get('kind') == KINDS[ref], 'Report sai schema/kind: '+ref)
    if ref == 'candidate/manifest.json':
        need(report['candidate'] == config['candidate'] and report['mapping'] == config['mapping']
             and report['source_handoff'] == config['teacher_handoff'] and report['synthetic'] is ws.synthetic,
             'Candidate khác config/nguồn/scope')
        return report
    binding = report.get('binding',{})
    expected = {'run_id':ws.run_id,'config_sha256':digest(config),'source_handoff':config['teacher_handoff'],
                'candidate':ws.pin('candidate/manifest.json'),'synthetic':ws.synthetic}
    need(set(binding) == set(expected)|{'code_sha256'} and all(binding[k] == v for k,v in expected.items())
         and binding['synthetic'] is ws.synthetic
         and isinstance(binding['code_sha256'],str) and len(binding['code_sha256']) == 64
         and all(c in '0123456789abcdef' for c in binding['code_sha256']),
         'Report khác run/config/source/candidate/scope: '+ref)
    if ref in ('validation/report.json','test/report.json'):
        need(report['split'] == ref.split('/')[0] and type(report['count']) is int and report['count'] > 0,
             'Report sai split/count')
    if ref == 'release/freeze.json':
        need(report['config'] == config and digest(report['code_files']) == binding['code_sha256'], 'Freeze khác source/config')
        for pin in report['evidence'].values():
            need(ws.pin(pin['ref']) == pin, 'Freeze evidence đổi pin')
    if ref == 'handoff/phase04-handoff.json':
        for key in ('freeze','test','test_comparison','decision','glossary'):
            need(ws.pin(report[key]['ref']) == report[key], 'Handoff evidence đổi pin: '+key)
    return report


def view(root,section,config_ref='configs/phase03/candidate-a.json'):
    need(section in SECTIONS,'View không được hỗ trợ')
    config = json_file(safe_path(root,config_ref),checked=False)
    from .runner import validate_config
    validate_config(config)
    ws = Phase3Workspace(root,config['run_id'])
    need(not ws.path('.writer').exists(),'Writer đang chạy; xem progress/console, chờ trước khi đọc report')
    result = {'run_id':ws.run_id,'section':section,'read_only':True,'reports':{},
              'verification_scope':'metadata-binding-only; no prediction/metric recomputation or current-code acceptance'}
    if section == 'source':
        from .handoff import verify_handoff
        h = verify_handoff(root,config['teacher_handoff'])
        result.update(source=config['teacher_handoff'],teacher_config=h['model_config'],history=h['history'],model_loaded=False)
    for ref in SECTIONS[section]:
        path = ws.path(ref)
        result['reports'][ref] = checked_metadata(ws,config,ref) if path.exists() else {'status':'NOT_RUN'}
    bindings = [r['binding'] for r in result['reports'].values() if 'binding' in r]
    need(not bindings or all(b == bindings[0] for b in bindings), 'Các report trong view khác binding/code')
    return result
