"""Nối reader → tokenizer → LoRA → runner → validation. Không tự cấp phép hoặc tải file."""

import gc
from pathlib import Path
import shutil

from core9.phase01.holdout_reader import _safe_path
from core9.phase01.storage import PipelineError, canonical, digest, checked_document, immutable_bytes
from .checkpoint import atomic_bytes, byte_hash, decode, writer_lock
from .configuration import validate_config, GROUPS, DIRECTIONS
from .dataset import load_split
from .local_model import require_environment, load_teacher, load_tokenizer, verify_local_snapshot
from .runner import TrainingRunner, request_pause
from .tokenization import ENCODING_POLICY, Seq2SeqCollator, translation_examples, audit_tokens, require_audit
from .validation import evaluate_validation, read_validation_artifact
from .workspace import TeacherWorkspace


def execution_guard(config, execute):
    if execute is not True:
        raise PipelineError('EXECUTION_DISABLED: cần --execute, chưa I/O model/dataset')
    validate_config(config)
    if config['execution_enabled'] is not True:
        raise PipelineError('EXECUTION_DISABLED: teacher.execution_enabled=false')


def audit_binding(config):
    return {'split':'train','manifest_sha256':config['dataset']['manifest_sha256'],
            'verification_sha256':config['dataset']['verification_sha256'],
            'model_manifest_sha256':config['model']['artifact_manifest_sha256'],
            'tokenizer_revision':config['model']['tokenizer_revision']}


def audit_teacher_tokens(project_root, config, *, output_ref, execute=False):
    execution_guard(config,execute)
    require_environment(config['runtime']['versions'],required=('transformers','tokenizers','sentencepiece'))
    path=_safe_path(project_root,output_ref,prefix='artifacts/phase02')
    if path.exists():raise PipelineError('Audit output đã có; không ghi đè bằng chứng')
    tokenizer,_=load_tokenizer(project_root,config)
    split=load_split(project_root,config,split='train',usage='token_audit')
    report=audit_tokens(translation_examples(split['records']),tokenizer,binding=audit_binding(config))
    path.parent.mkdir(parents=True,exist_ok=True)
    immutable_bytes(path,canonical(report))
    return {'ref':output_ref,'sha256':byte_hash(canonical(report)),'directed_examples':report['directed_examples']}


def _ready(config, execute, *, train):
    execution_guard(config,execute)
    required=('torch','numpy','transformers','safetensors','sacrebleu','tokenizers','sentencepiece')
    require_environment(config['runtime']['versions'],required=required+('peft','accelerate') if train else required)
    for value in (config['runtime']['device'],config['runtime']['disk_budget_bytes'],
                  config['runtime']['checkpoint_retention'],config['evaluation']['decoding'],
                  config['evaluation']['sacrebleu_version'],config['training']['source_max_tokens'],
                  config['training']['target_max_tokens'],config['evaluation']['review_ids_ref'],
                  config['evaluation']['review_ids_sha256']):
        if value is None:raise PipelineError('Chưa pin length/decoding/device/disk/retention/metric trước chạy')
    if config['evaluation']['sacrebleu_version']!=config['runtime']['versions']['sacrebleu']:
        raise PipelineError('Metric version khác environment pin')
    # decoder_start thêm một token; target audit tính cả EOS và language prefix.
    if config['evaluation']['decoding']['max_new_tokens']<config['training']['target_max_tokens']:
        raise PipelineError('max_new_tokens không phủ chính sách target đã chọn')


def _workspace(project_root, config, run_id, *, release_variant='original'):
    ws=TeacherWorkspace(project_root,run_id,execution_enabled=config['execution_enabled'],release_variant=release_variant)
    ws.minimum_free_bytes=config['runtime']['disk_budget_bytes']
    if shutil.disk_usage(Path(project_root)).free<config['runtime']['disk_budget_bytes']:
        raise PipelineError('Dung lượng trống thấp hơn ngân sách đĩa đã khai báo')
    ws.root.mkdir(parents=True,exist_ok=True)
    return ws


def _collator(tokenizer,config):
    return Seq2SeqCollator(tokenizer,source_limit=config['training']['source_max_tokens'],
                          target_limit=config['training']['target_max_tokens'])


def _validation_binding(config,checkpoint):
    return {'split':'validation','manifest_sha256':config['dataset']['manifest_sha256'],
            'verification_sha256':config['dataset']['verification_sha256'],
            'model_manifest_sha256':config['model']['artifact_manifest_sha256'],
            'teacher_config_sha256':digest(config),'checkpoint':checkpoint,'encoding_policy':ENCODING_POLICY}


def baseline_validation(project_root, config, *, run_id, preflight_ref=None,preflight_sha256=None,execute=False):
    _ready(config,execute,train=False)
    from .preflight import require_gpu_preflight
    require_gpu_preflight(project_root,config,preflight_ref,preflight_sha256)
    ws=_workspace(project_root,config,run_id)
    with writer_lock(ws):
        split=load_split(project_root,config,split='validation',usage='baseline_validation')
        require_review_ids(project_root,config,translation_examples(split['records']))
        model,tokenizer,_=load_teacher(project_root,config,adapted=False)
        try:
            def progress(done,total):
                if done%config['operations']['logging_updates']==0 or done==total:
                    print(f'[baseline-validation] {done}/{total}',flush=True)
                    atomic_bytes(ws.path('validation-status.json'),canonical({'stage':'baseline-validation',
                                 'completed':done,'total':total,'config_sha256':digest(config)}))
            return evaluate_validation(model,tokenizer,_collator(tokenizer,config),translation_examples(split['records']),
                output_dir=ws.path('evaluation/validation/baseline'),binding=_validation_binding(config,'pretrained'),
                decoding=config['evaluation']['decoding'],metric_config=config['evaluation'],on_progress=progress)
        finally:
            del model;gc.collect()
            import torch
            torch.cuda.empty_cache()


def prepare_runner(project_root, config, *, run_id, audit_ref, audit_sha256, execute=False,workspace=None,
                   purpose='train',probe_ids=None):
    """Xây engine thật sau guard; chưa gọi API này với model thật trong lượt lập trình."""
    _ready(config,execute,train=True)
    split=load_split(project_root,config,split='train',usage='preflight' if purpose=='gpu_preflight' else 'train')
    examples=translation_examples(split['records'])
    tokenizer,_=load_tokenizer(project_root,config)
    path=_safe_path(project_root,audit_ref,prefix='artifacts/phase02')
    raw=path.read_bytes()
    if byte_hash(raw)!=audit_sha256:raise PipelineError('Audit byte hash khác pin')
    require_audit(decode(raw),examples,audit_binding(config),config['training']['source_max_tokens'],config['training']['target_max_tokens'])
    validation=[]
    if purpose!='gpu_preflight':
        validation=translation_examples(load_split(project_root,config,split='validation',usage='checkpoint_validation')['records'])
        require_review_ids(project_root,config,validation)
    if purpose=='gpu_preflight':
        if not probe_ids or len(set(probe_ids))!=len(probe_ids):raise PipelineError('Probe IDs rỗng/trùng')
        by_id={s['sample_id']:s for s in examples}
        if not set(probe_ids)<=by_id.keys():raise PipelineError('Probe nằm ngoài train')
        examples=[by_id[key] for key in probe_ids]
    ws=workspace if workspace is not None else _workspace(project_root,config,run_id)
    model,tokenizer,provenance=load_teacher(project_root,config,adapted=True)
    import torch
    from .torch_engine import TorchEngine
    collator=_collator(tokenizer,config)
    def loss(model,sample):
        return model(**{key:value.to(next(model.parameters()).device) for key,value in collator([sample]).items()}).loss
    train=config['training']
    optimizer=torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],lr=train['learning_rate'],
                               betas=tuple(train['adam_betas']),eps=train['adam_epsilon'],
                               weight_decay=train['weight_decay'],foreach=False)
    full_examples=sum(split['counts'].values())*2
    total=((full_examples+train['gradient_accumulation_steps']-1)//train['gradient_accumulation_steps'])*train['max_epochs']
    scheduler=torch.optim.lr_scheduler.LambdaLR(optimizer,lambda step:max(0.0,1-step/total))
    scaler=torch.amp.GradScaler('cuda')
    engine=TorchEngine(model,optimizer,scheduler,loss,loss_identity=ENCODING_POLICY,scaler=scaler,
        adapter_state=True,autocast_fp16=True,pinned_identity={'kind':'envit5_lora','provenance':provenance,
            'teacher_config_sha256':digest(config),'audit_sha256':audit_sha256,'planned_updates':total})
    settings={'schema_version':1,'mode':'teacher_lora','epochs':1 if purpose=='gpu_preflight' else train['max_epochs'],
        'accumulation':train['gradient_accumulation_steps'],'checkpoint_updates':config['operations']['checkpoint_updates'],
        'logging_updates':config['operations']['logging_updates'],'seed':train['seed'],'data_seed':train['data_seed']}
    binding={'run_id':run_id,'base_revision':config['model']['revision'],'tokenizer_revision':config['model']['tokenizer_revision'],
             'dataset_manifest_sha256':config['dataset']['manifest_sha256']}
    def callback(runner):
        def paused():
            runner._poll_pause()
            return runner.pause_requested
        def progress(done,total):
            if done%config['operations']['logging_updates']==0 or done==total:
                runner.state['validation_progress']={'completed':done,'total':total}
                runner._emit('validation_progress')
        relative=f"evaluation/validation/epoch-{runner.state['epoch_index']:02d}-step-{runner.state['optimizer_step']:08d}"
        result=evaluate_validation(model,tokenizer,collator,validation,output_dir=ws.path(relative),
            binding=_validation_binding(config,runner.state['last_checkpoint']),decoding=config['evaluation']['decoding'],
            metric_config=config['evaluation'],should_pause=paused,on_progress=progress)
        return {'ref':relative+'/report.json',**result}
    return TrainingRunner(ws.root,engine,examples,settings,workspace=ws,binding=binding,
                          epoch_callback=None if purpose=='gpu_preflight' else callback,purpose=purpose)


def train_teacher(project_root, config, *, run_id, audit_ref, audit_sha256, preflight_ref=None,preflight_sha256=None,
                  resume=False, execute=False,pause_after_updates=None):
    _ready(config,execute,train=True)
    from .preflight import require_gpu_preflight
    proof=require_gpu_preflight(project_root,config,preflight_ref,preflight_sha256,audit_sha256=audit_sha256)
    # Baseline là lệnh riêng, phải hoàn tất trước train để không giữ hai model lớn cùng GPU.
    ws=_workspace(project_root,config,run_id)
    with writer_lock(ws):
        validation=translation_examples(load_split(project_root,config,split='validation',usage='baseline_validation')['records'])
        require_baseline(ws,config,validation)
        runner=prepare_runner(project_root,config,run_id=run_id,audit_ref=audit_ref,audit_sha256=audit_sha256,execute=execute,workspace=ws)
        if digest(runner.engine.identity)!=proof['engine_identity_sha256']:
            raise PipelineError('Engine/GPU khác proof preflight; không update')
        if pause_after_updates is not None:
            if type(pause_after_updates) is not int or pause_after_updates<1:raise PipelineError('Số update pause phải dương')
            runner.observer=lambda r,state:r.pause() if state['optimizer_step']>=pause_after_updates else None
        return runner.run(resume=resume)


def require_baseline(workspace,config,examples):
    baseline,_=read_validation_artifact(workspace.path('evaluation/validation/baseline'))
    identity=baseline.get('identity',{})
    if (identity.get('binding')!=_validation_binding(config,'pretrained') or identity.get('examples_sha256')!=digest(examples)
            or identity.get('decoding')!=config['evaluation']['decoding'] or identity.get('metric_config')!=config['evaluation']
            or baseline.get('count')!=len(examples)):
        raise PipelineError('Baseline không phủ đúng toàn validation/config đã chọn')


def require_review_ids(project_root,config,examples):
    entry=config['evaluation']
    if entry['review_ids_ref'] is None or entry['review_ids_sha256'] is None:
        raise PipelineError('Chưa pin review IDs trước sinh validation')
    path=_safe_path(project_root,entry['review_ids_ref'],prefix='artifacts/phase02');raw=path.read_bytes()
    if byte_hash(raw)!=entry['review_ids_sha256']:raise PipelineError('Review IDs khác hash')
    value=decode(raw)
    if set(value)!=set(('schema_version','kind','sample_ids')) or type(value['schema_version']) is not int or value['schema_version']!=1 or value['kind']!='phase02-validation-review':
        raise PipelineError('Review IDs sai schema')
    ids=value['sample_ids']
    if not isinstance(ids,list) or any(not isinstance(i,str) for i in ids) or not ids or len(set(ids))!=len(ids):
        raise PipelineError('Review IDs rỗng/trùng/sai kiểu')
    rows={s['sample_id']:s for s in examples}
    if not set(ids)<=rows.keys():raise PipelineError('Review có ID ngoài validation')
    selected=[rows[i] for i in ids]
    if set(s['group'] for s in selected)!=set(GROUPS):raise PipelineError('Review thiếu group')
    by_pair={}
    for s in selected:by_pair.setdefault(s['pair_id'],set()).add(s['direction'])
    if any(d!=set(DIRECTIONS) for d in by_pair.values()):raise PipelineError('Review cần cùng cặp cho hai hướng')
    return value


def checkpoint_validation(project_root,config,*,run_id,audit_ref,audit_sha256,preflight_ref=None,preflight_sha256=None,execute=False):
    _ready(config,execute,train=True)
    from .preflight import require_gpu_preflight
    require_gpu_preflight(project_root,config,preflight_ref,preflight_sha256,audit_sha256=audit_sha256)
    ws=_workspace(project_root,config,run_id)
    with writer_lock(ws):
        runner=prepare_runner(project_root,config,run_id=run_id,audit_ref=audit_ref,audit_sha256=audit_sha256,execute=execute,workspace=ws)
        runner._restore()
        if runner.cursor or not runner.state['epoch_index']:raise PipelineError('Chỉ chấm checkpoint cuối epoch')
        previous=runner.state.get('validation_reports',{}).get(str(runner.state['epoch_index']))
        if previous:
            read_validation_artifact(runner.workspace.path(previous['ref']).parent,expected_report_sha256=previous['report_sha256'])
            return previous
        runner.active_base=runner.state['active_seconds'];runner.started=runner.clock.monotonic()
        runner.state.update(status='evaluating',stage='validation')
        return runner.epoch_callback(runner)


def pause_teacher(project_root,config,*,run_id,execute=False):
    execution_guard(config,execute)
    ws=TeacherWorkspace(project_root,run_id,execution_enabled=True)
    record=decode(ws.path('run.json').read_bytes())
    if record.get('recipe',{}).get('engine',{}).get('pins',{}).get('teacher_config_sha256')!=digest(config):
        raise PipelineError('Config điều khiển khác config run')
    return request_pause(ws.root,workspace=ws)
