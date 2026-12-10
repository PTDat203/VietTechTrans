"""Producer/verifier GPU preflight riêng; code này chưa chạy GPU trong lượt xây backend."""

import gc
import random
import time

from core9.phase01.holdout_reader import _safe_path
from core9.phase01.storage import PipelineError, canonical, checked_document, digest, immutable_bytes, exact_shape
from .checkpoint import CheckpointStore, byte_hash, decode, writer_lock
from .local_model import require_environment
from .workspace import TeacherWorkspace


def require_gpu_preflight(project_root,config,ref,sha256,*,audit_sha256=None):
    if not ref or not sha256:raise PipelineError('Chưa pin bằng chứng GPU preflight; train/baseline vẫn đóng')
    path=_safe_path(project_root,ref,prefix='artifacts/phase02');raw=path.read_bytes()
    if byte_hash(raw)!=sha256:raise PipelineError('Preflight report khác byte hash')
    report=checked_document(decode(raw))
    exact_shape(report,('schema_version','kind','status','config_sha256','dataset_manifest_sha256','device',
        'audit_ref','audit_sha256','run_id','engine_identity_sha256','checkpoint','selected_train_ids',
        'generation_predictions_sha256','train_generation_probe_examples','checks','peak_allocated_bytes',
        'peak_reserved_bytes','checkpoint_file_bytes','probe_wall_seconds','throughput_benchmark','teacher_trained'),'preflight report')
    if (report.get('schema_version')!=1 or type(report['schema_version']) is not int
            or report.get('kind')!='phase02-gpu-preflight' or report.get('status')!='passed'
            or report.get('config_sha256')!=digest(config)
            or report.get('dataset_manifest_sha256')!=config['dataset']['manifest_sha256']
            or report.get('device')!=config['runtime']['device']
            or not str(report.get('device')).startswith('cuda:') or report['throughput_benchmark'] is not False
            or report['teacher_trained'] is not False):
        raise PipelineError('Preflight sai scope/config/dataset/device; CPU/mock không mở train')
    required={'finite_updates','checkpoint_reload_exact','resume_followup_update','generation_probe'}
    if set(report.get('checks',{}))!=required or any(report['checks'][key] is not True for key in required):
        raise PipelineError('Preflight thiếu kiểm thực thi bắt buộc')
    if audit_sha256 is not None and report.get('audit_sha256')!=audit_sha256:
        raise PipelineError('Preflight dùng audit khác')
    audit_path=_safe_path(project_root,report['audit_ref'],prefix='artifacts/phase02')
    if byte_hash(audit_path.read_bytes())!=report['audit_sha256']:raise PipelineError('Audit preflight đã đổi bytes')
    require_environment(config['runtime']['versions'])
    ws=TeacherWorkspace(project_root,report['run_id'],execution_enabled=True)
    run=decode(ws.path('run.json').read_bytes())
    if run.get('kind')!='teacher_preflight_run' or run.get('recipe',{}).get('purpose')!='gpu_preflight':
        raise PipelineError('Bằng chứng không thuộc run preflight riêng')
    if digest(run['recipe'])!=run['binding']['run_config_sha256']:
        raise PipelineError('Recipe preflight khác hash')
    pointer,manifest,files=CheckpointStore(ws,run['binding']).load_latest()
    identity=decode(files['adapter_config'])
    if (pointer!=report.get('checkpoint') or manifest['cursor']['optimizer_step']!=2
            or manifest['cursor']['accumulation_step']!=0 or manifest['cursor']['epoch_index']!=1
            or digest(identity)!=report.get('engine_identity_sha256')
            or identity.get('pins',{}).get('teacher_config_sha256')!=digest(config)
            or run['binding']['dataset_manifest_sha256']!=config['dataset']['manifest_sha256']):
        raise PipelineError('Checkpoint/engine preflight không khớp bằng chứng')
    from .torch_engine import load_tensors
    rng=load_tensors(files['rng'])
    if set(rng.get('torch_cuda',{}))!={config['runtime']['device']}:
        raise PipelineError('Preflight thiếu RNG CUDA đúng device')
    generated=ws.path('evaluation/preflight/train-generation.jsonl').read_bytes()
    rows=[decode(line) for line in generated.splitlines()]
    if (byte_hash(generated)!=report['generation_predictions_sha256']
            or len(rows)!=report['train_generation_probe_examples']
            or len(rows)!=len(report['selected_train_ids'])
            or {r['sample_id'] for r in rows}!=set(report['selected_train_ids'])):
        raise PipelineError('Train generation probe khác hash/count/IDs')
    import torch
    if torch.version.cuda is None:raise PipelineError('Môi trường CPU không xác minh được GPU preflight')
    props=torch.cuda.get_device_properties(config['runtime']['device'])
    actual={'name':props.name,'total_memory':props.total_memory,'capability':[props.major,props.minor],
            'uuid':str(getattr(props,'uuid','unavailable'))}
    if actual!=identity.get('gpu'):raise PipelineError('GPU đã đổi sau preflight')
    return report


def _equal_state(first,second):
    import torch
    if isinstance(first,torch.Tensor):return isinstance(second,torch.Tensor) and torch.equal(first,second)
    if isinstance(first,dict):return isinstance(second,dict) and first.keys()==second.keys() and all(_equal_state(first[k],second[k]) for k in first)
    if isinstance(first,(list,tuple)):return type(first) is type(second) and len(first)==len(second) and all(_equal_state(a,b) for a,b in zip(first,second))
    return first==second


def preflight_teacher(project_root,config,*,run_id,audit_ref,audit_sha256,output_ref,execute=False):
    """Hai update + fresh model restore + generation probe; không baseline/train chính."""
    from .backend import _ready, _workspace, prepare_runner
    _ready(config,execute,train=True)
    output=_safe_path(project_root,output_ref,prefix='artifacts/phase02')
    if output.exists():raise PipelineError('Preflight report đã tồn tại; không ghi đè')
    audit_path=_safe_path(project_root,audit_ref,prefix='artifacts/phase02')
    audit_raw=audit_path.read_bytes()
    if byte_hash(audit_raw)!=audit_sha256:raise PipelineError('Audit khác hash')
    audit=decode(audit_raw)
    # Worst-length trước, bổ sung mẫu đại diện bằng RNG riêng; không dùng test.
    from .dataset import load_split
    from .local_model import load_tokenizer
    from .tokenization import translation_examples
    all_examples=translation_examples(load_split(project_root,config,split='train',usage='preflight')['records'])
    count=config['training']['gradient_accumulation_steps']*2
    if len(all_examples)<count:raise PipelineError('Preflight cần ít nhất hai nhóm accumulation đầy đủ')
    selected=[]
    for row in [*audit.get('longest_by_stratum',{}).values(),*audit['longest']]:
        if row['sample_id'] not in selected:selected.append(row['sample_id'])
        if len(selected)==count:break
    remainder=[s['sample_id'] for s in all_examples if s['sample_id'] not in selected]
    selected+=random.Random(config['training']['data_seed']).sample(remainder,count-len(selected))
    ws=_workspace(project_root,config,run_id);started=time.monotonic()
    import torch
    from .torch_engine import load_tensors
    from .tokenization import Seq2SeqCollator
    from .validation import generate_sample
    with writer_lock(ws):
        def fresh():
            return prepare_runner(project_root,config,run_id=run_id,audit_ref=audit_ref,audit_sha256=audit_sha256,
                                  execute=True,workspace=ws,purpose='gpu_preflight',probe_ids=selected)
        first=fresh()
        torch.cuda.reset_peak_memory_stats(first.engine.device)
        first.observer=lambda r,state:r.pause() if state['optimizer_step']==1 else None
        paused=first.run()
        if paused['status']!='paused' or paused['optimizer_step']!=1:raise PipelineError('Probe chưa pause đúng update1')
        saved=first.store.load_latest()[2]
        del first;gc.collect();torch.cuda.empty_cache()
        second=fresh()
        second._restore()
        captured=second.engine.capture()
        for role in ('adapter_weights','optimizer','scheduler','scaler','rng'):
            if not _equal_state(load_tensors(saved[role]),load_tensors(captured[role])):
                raise PipelineError('GPU reload khác state checkpoint: '+role)
        result=second.run(resume=True)
        if result['optimizer_step']!=2 or result['micro_batches']!=count or result['teacher_trained']:
            raise PipelineError('Preflight follow-up/coverage/purpose sai')
        tokenizer,_=load_tokenizer(project_root,config)
        collator=Seq2SeqCollator(tokenizer,source_limit=config['training']['source_max_tokens'],target_limit=config['training']['target_max_tokens'])
        predictions=[];mode=second.engine.model.training
        try:
            second.engine.model.eval()
            for sample in second.examples:
                text=generate_sample(second.engine.model,tokenizer,collator,sample,config['evaluation']['decoding'])
                predictions.append({**{key:sample[key] for key in ('sample_id','pair_id','group','direction')},
                                    'raw_prediction':text,'split':'train','purpose':'gpu_preflight'})
        finally:second.engine.model.train(mode)
        generated=b''.join(canonical(row)+b'\n' for row in predictions)
        folder=ws.path('evaluation/preflight');folder.mkdir(parents=True,exist_ok=True)
        immutable_bytes(ws.path('evaluation/preflight/train-generation.jsonl'),generated)
        pointer,manifest,files=second.store.load_latest()
        report={'schema_version':1,'kind':'phase02-gpu-preflight','status':'passed',
            'config_sha256':digest(config),'dataset_manifest_sha256':config['dataset']['manifest_sha256'],
            'device':str(second.engine.device),'audit_ref':audit_ref,'audit_sha256':audit_sha256,'run_id':run_id,
            'engine_identity_sha256':digest(second.engine.identity),'checkpoint':pointer,'selected_train_ids':selected,
            'generation_predictions_sha256':byte_hash(generated),'train_generation_probe_examples':len(predictions),
            'checks':{key:True for key in ('finite_updates','checkpoint_reload_exact','resume_followup_update','generation_probe')},
            'peak_allocated_bytes':torch.cuda.max_memory_allocated(second.engine.device),
            'peak_reserved_bytes':torch.cuda.max_memory_reserved(second.engine.device),
            'checkpoint_file_bytes':sum(len(v) for v in files.values()),'probe_wall_seconds':time.monotonic()-started,
            'throughput_benchmark':False,'teacher_trained':False}
        report['content_sha256']=digest(report)
        output.parent.mkdir(parents=True,exist_ok=True);raw=canonical(report);immutable_bytes(output,raw)
        return {'ref':output_ref,'sha256':byte_hash(raw),'teacher_trained':False}
