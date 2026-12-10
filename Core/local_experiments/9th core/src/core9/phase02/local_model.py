"""Pin local và môi trường; mọi loader HF đều local_files_only, không tải model."""

import hashlib
import importlib.metadata
import platform
from pathlib import Path

from core9.phase01.holdout_reader import _safe_path
from core9.phase01.storage import PipelineError, digest, exact_shape
from .checkpoint import decode
from .configuration import relative_ref, revision, sha256


PACKAGES=('torch','numpy','transformers','peft','accelerate','safetensors','sacrebleu','tokenizers','sentencepiece')


def environment_inventory():
    versions={'python':platform.python_version()}
    for name in PACKAGES:
        try: versions[name]=importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError: versions[name]=None
    versions.update(torch_build=None,cuda_build=None)
    if versions['torch'] is not None:
        import torch
        versions.update(torch_build=str(torch.__version__),cuda_build=torch.version.cuda)
    return versions


def require_environment(expected, *, required=PACKAGES):
    actual=environment_inventory()
    if expected is None or set(expected)!=set(actual) or actual!=expected:
        raise PipelineError('Môi trường khác pin hoặc chưa pin đủ version')
    missing=[name for name in required if actual[name] is None]
    if missing:
        raise PipelineError('Thiếu dependency, không tự install: '+', '.join(missing))
    return actual


def file_sha256(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def _check_indirect_files(project_root, manifest, roots):
    """Chặn shard/tokenizer JSON trỏ file ra ngoài các bytes đã pin."""
    declared=set(manifest['files'])
    def target(parent,value):
        relative_ref(value,'file gián tiếp trong snapshot')
        ref=(parent/value).relative_to(Path(project_root).absolute()).as_posix()
        path=_safe_path(project_root,ref,prefix='artifacts/phase02')
        if ref not in declared or not path.is_relative_to(parent):
            raise PipelineError('File gián tiếp không thuộc thư mục/file đã pin')
    def walk(value,parent):
        if not isinstance(value,dict):return
        if value.get('auto_map') or value.get('pretrained_vocab_files_map'):
            raise PipelineError('Không nhận custom code hoặc nguồn vocab gián tiếp')
        for key,item in value.items():
            if key=='weight_map':
                if not isinstance(item,dict) or not item:raise PipelineError('Shard index không có weight_map')
                for filename in item.values():target(parent,filename)
            elif key.endswith('_file') and item is not None:
                if not isinstance(item,str):raise PipelineError('Ref file gián tiếp sai kiểu')
                target(parent,item)
            elif key.endswith('_files') and item is not None:
                if not isinstance(item,list) or any(not isinstance(f,str) for f in item):
                    raise PipelineError('Danh sách file gián tiếp sai kiểu')
                for filename in item:target(parent,filename)
            elif isinstance(item,dict):walk(item,parent)
            elif isinstance(item,list):
                for child in item:
                    if isinstance(child,dict):walk(child,parent)
    for ref in manifest['files']:
        path=_safe_path(project_root,ref,prefix='artifacts/phase02')
        if path.name=='adapter_config.json':raise PipelineError('Cần base pretrained, không gói adapter')
        if path.suffix=='.json':walk(decode(path.read_bytes()),path.parent)


def verify_local_snapshot(project_root, model_pin):
    if model_pin['artifact_manifest_ref'] is None:
        raise PipelineError('Chưa pin manifest model/tokenizer local')
    manifest_path=_safe_path(project_root,model_pin['artifact_manifest_ref'],prefix='artifacts/phase02')
    if file_sha256(manifest_path)!=model_pin['artifact_manifest_sha256']:
        raise PipelineError('Manifest model local khác byte hash')
    m=decode(manifest_path.read_bytes())
    exact_shape(m,('schema_version','kind','model_id','base_revision','tokenizer_revision',
                   'model_ref','tokenizer_ref','files'),'local model manifest')
    if (type(m['schema_version']) is not int or m['schema_version']!=1 or m['kind']!='phase02-local-model'
            or m['model_id']!=model_pin['id'] or m['base_revision']!=model_pin['revision']
            or m['tokenizer_revision']!=model_pin['tokenizer_revision']):
        raise PipelineError('Model/tokenizer revision hoặc identity không khớp pin')
    revision(m['base_revision'],'base revision');revision(m['tokenizer_revision'],'tokenizer revision')
    roots={key:_safe_path(project_root,m[key],prefix='artifacts/phase02') for key in ('model_ref','tokenizer_ref')}
    if not isinstance(m['files'],dict) or not m['files']:
        raise PipelineError('Manifest model không có file')
    for ref, pin in m['files'].items():
        relative_ref(ref,'model file');exact_shape(pin,('sha256','bytes'),'model file pin')
        sha256(pin['sha256'],'file SHA256')
        path=_safe_path(project_root,ref,prefix='artifacts/phase02')
        if not any(path.is_relative_to(folder) for folder in roots.values()):
            raise PipelineError('File nằm ngoài snapshot đã pin')
        if type(pin['bytes']) is not int or pin['bytes']<0 or path.stat().st_size!=pin['bytes'] or file_sha256(path)!=pin['sha256']:
            raise PipelineError('Model/tokenizer file khác bytes/hash: '+ref)
    # Không cho from_pretrained tự đọc file phụ chưa pin, kể cả index/shard/config/tokenizer.
    declared=set(m['files'])
    for folder in set(roots.values()):
        actual={p.relative_to(Path(project_root).absolute()).as_posix() for p in folder.rglob('*') if p.is_file()}
        if not actual<=declared:
            raise PipelineError('Snapshot có file chưa pin')
    if not (roots['model_ref']/'config.json').is_file():
        raise PipelineError('Snapshot thiếu config.json')
    _check_indirect_files(project_root,m,roots)
    return m,roots


def load_tokenizer(project_root, config):
    snapshot,folders=verify_local_snapshot(project_root,config['model'])
    from transformers import AutoTokenizer
    tokenizer=AutoTokenizer.from_pretrained(folders['tokenizer_ref'],local_files_only=True,trust_remote_code=False)
    return tokenizer,snapshot


def load_teacher(project_root, config, *, adapted=True):
    """Chỉ được backend gọi sau guard cấp phép/pin; chưa gọi trong lượt xây code."""
    require_environment(config['runtime']['versions'],required=PACKAGES if adapted else tuple(n for n in PACKAGES if n not in ('peft','accelerate')))
    snapshot,folders=verify_local_snapshot(project_root,config['model'])
    import torch
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
    device=torch.device(config['runtime']['device'])
    if device.type!='cuda' or torch.version.cuda is None or not torch.cuda.is_available():
        raise PipelineError('Thiếu CUDA cho recipe FP16; không fallback CPU')
    torch.cuda.set_device(device)
    torch.random.default_generator.manual_seed(config['training']['seed'])
    torch.cuda.manual_seed(config['training']['seed'])
    tokenizer=AutoTokenizer.from_pretrained(folders['tokenizer_ref'],local_files_only=True,trust_remote_code=False)
    model=AutoModelForSeq2SeqLM.from_pretrained(folders['model_ref'],local_files_only=True,
                                              trust_remote_code=False,torch_dtype=torch.float16)
    if model.config.model_type!='t5':raise PipelineError('Teacher không cùng họ T5 đã chốt')
    if (len(tokenizer)>model.config.vocab_size or model.config.pad_token_id!=tokenizer.pad_token_id
            or model.config.eos_token_id!=tokenizer.eos_token_id or model.config.decoder_start_token_id is None):
        raise PipelineError('Tokenizer vocab/special IDs không tương thích model')
    model.requires_grad_(False);model.config.use_cache=False
    targeted=[name for name,module in model.named_modules() if name.split('.')[-1] in ('q','v') and isinstance(module,torch.nn.Linear)]
    if not targeted:raise PipelineError('Không tìm thấy Linear q/v')
    if adapted:
        from peft import LoraConfig, TaskType, get_peft_model
        recipe=config['lora']
        model=get_peft_model(model,LoraConfig(task_type=TaskType.SEQ_2_SEQ_LM,r=recipe['r'],
            lora_alpha=recipe['alpha'],lora_dropout=recipe['dropout'],target_modules=recipe['target_modules'],bias=recipe['bias']))
        trainable=[name for name,p in model.named_parameters() if p.requires_grad]
        if not trainable or any('lora_A' not in name and 'lora_B' not in name for name in trainable):
            raise PipelineError('Tham số trainable ngoài LoRA')
        adapted_modules=[name for name,module in model.named_modules() if hasattr(module,'lora_A') and hasattr(module,'lora_B')]
        if len(adapted_modules)!=len(targeted) or any(not any(name.endswith('.'+target) for name in adapted_modules) for target in targeted):
            raise PipelineError('LoRA không phủ đúng toàn bộ q/v đã xác định')
        for parameter in model.parameters():
            if parameter.requires_grad:parameter.data=parameter.data.float()
        if config['runtime']['gradient_checkpointing']:
            model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={'use_reentrant':False})
    model=model.to(device)
    from .torch_engine import require_finite
    for parameter in model.parameters():require_finite(parameter,'trọng số model vừa nạp')
    return model,tokenizer,{'snapshot':snapshot,'targeted_modules':targeted,
                                     'snapshot_sha256':config['model']['artifact_manifest_sha256']}
