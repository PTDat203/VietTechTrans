"""Explicit, pinned transition for the generation-config loader repair, before output0."""
from pathlib import Path
from core9.phase01.storage import digest
from .workspace import file_hash,json_file,need,publish,safe_path

REGISTRATION='compatibility/generation-config-loader-v1.json'
ALLOWED_CHANGES={'src/core9/phase03/'+name for name in (
    'model_io.py','runner.py','checkpoint.py','cli.py','code_transition.py')}


def code_files():
    source=Path(__file__).resolve().parents[1]
    return {'src/core9/'+p.relative_to(source).as_posix():file_hash(p) for p in sorted(source.rglob('*.py'))}


def read_audit(ws,pin,expected,*,source_files=None):
    need(isinstance(pin,dict) and set(pin)=={'ref','sha256'} and pin['ref'].startswith('artifacts/phase03/'),
         'Cần pin ngoài của audit chuyển code')
    path=safe_path(ws.project_root,pin['ref'])
    need(file_hash(path)==pin['sha256'],'Audit chuyển code khác byte pin')
    a=json_file(path)
    need(type(a.get('schema_version')) is int and a['schema_version']==1
         and a.get('kind')=='phase03-generation-config-loader-repair'
         and a.get('synthetic') is ws.synthetic and a.get('eligible_stage')=='validation'
         and a.get('run_id')==ws.run_id,'Audit sai schema/scope/run')
    old,new=a['before_code_files'],a['after_code_files']
    changed={key for key in old.keys()|new.keys() if old.get(key)!=new.get(key)}
    need(changed<=ALLOWED_CHANGES and 'src/core9/phase03/model_io.py' in changed
         and new==(code_files() if source_files is None else source_files)
         and digest(old)==a['before_code_sha256'] and digest(new)==a['after_code_sha256'],
         'Chuyển code vượt phạm vi loader/guards hoặc source hiện tại không khớp')
    need(expected['code_sha256']==a['after_code_sha256'] and expected['config_sha256']==a['config_sha256']
         and expected['source_handoff']==a['source_handoff'] and expected['candidate']==a['candidate']
         and ws.pin('candidate/manifest.json')==a['candidate']
         and ws.pin('verification/report.json')==a['verification']
         and ws.pin('checkpoints/validation/session.json')==a['validation_session'], 'Input/artifact của audit thay đổi')
    verification=json_file(ws.path('verification/report.json'))
    need(verification.get('kind')=='phase03-official-copy-verification'
         and verification['teacher_handoff_verified'] is True
         and verification['copy_verification']['technical_verified'] is True
         and verification['binding']=={k:v for k,v in expected.items() if k in verification['binding']} | {
             'code_sha256':a['before_code_sha256']},'Verification cũ không đúng binding của audit')
    evidence=a['cpu_evidence']
    need(evidence['ref'].startswith('artifacts/phase03/')
         and file_hash(safe_path(ws.project_root,evidence['ref']))==evidence['sha256'], 'CPU evidence của audit thay đổi')
    return a


def require_zero_output(ws,session):
    head=json_file(ws.path('checkpoints/validation/head.json'))
    need(type(head.get('cursor')) is int and head['cursor']==0 and head['checkpoint'] is None
         and head['session_sha256']==digest(session),'Chỉ chuyển loader trước output đầu tiên')
    commits=ws.path('checkpoints/validation/commits')
    need((not commits.exists() or not any(commits.iterdir()))
         and not ws.path('validation').exists()
         and not ws.path('checkpoints/validation/publication.json').exists(),'Không nhận output/commit cũ qua chuyển loader')


def register(ws,pin,expected):
    a=read_audit(ws,pin,expected)
    session=json_file(ws.path('checkpoints/validation/session.json'))
    need(session['identity']['code_sha256']==a['before_code_sha256'],'Session không thuộc code trước sửa')
    path=ws.path(REGISTRATION)
    registration={'schema_version':1,'kind':'phase03-code-transition-registration','run_id':ws.run_id,'audit':pin}
    if not path.exists():require_zero_output(ws,session)
    publish(path,registration)
    return a


def registered(ws,expected):
    path=ws.path(REGISTRATION)
    if not path.exists():return None
    r=json_file(path)
    need(type(r.get('schema_version')) is int and r['schema_version']==1
         and r.get('kind')=='phase03-code-transition-registration' and r['run_id']==ws.run_id,'Registration sai schema/run')
    return read_audit(ws,r['audit'],expected),r


def binding_matches(ws,current,actual,ref):
    if current==actual:return True
    if ref!='verification/report.json':return False
    result=registered(ws,current)
    return result is not None and actual=={**current,'code_sha256':result[0]['before_code_sha256']}


def execution_identity(ws,stage,session,current):
    if session['identity']==current:return digest(session)
    result=registered(ws,current)
    need(result is not None and stage=='validation','Session khác code/runtime; không có chuyển tiếp phù hợp')
    a,r=result
    need(session['identity']=={**current,'code_sha256':a['before_code_sha256']},
         'Chuyển loader không được đổi runtime/model/tokenizer/protocol/membership')
    receipt={'schema_version':1,'kind':'phase03-stage-code-transition','session_sha256':digest(session),
             'previous_session':a['validation_session'],'new_identity':current,'audit':r['audit']}
    path=ws.path('checkpoints/validation/code-transition.json')
    if not path.exists():require_zero_output(ws,session)
    publish(path,receipt)
    return digest(receipt)
