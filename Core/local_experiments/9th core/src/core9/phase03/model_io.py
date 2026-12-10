"""Official local CPU snapshot I/O. No from_pretrained dtype coercion or downloads."""
from pathlib import Path
import shutil

from core9.phase01.storage import canonical
from .transfer import (A_LAYERS, EMBEDDING_KEYS, assign_exact_state, build_candidate_a,
                       source_key_for_target, tensor_inventory, validate_cpu_t5, validate_layers, verify_transfer)
from .workspace import file_hash, json_file, need, publish, safe_path


def file_inventory(folder):
    folder = Path(folder)
    entries = {}
    for p in sorted(folder.iterdir()):
        safe_path(folder.parent,folder.name+'/'+p.name)
        need(p.is_file(), 'Snapshot không nhận folder/shard con')
        if p.name != 'manifest.json': entries[p.name] = {'bytes':p.stat().st_size,'sha256':file_hash(p)}
    return entries


def load_local_cpu(folder):
    """Caller must establish file provenance before invoking this decoder."""
    import torch
    from safetensors.torch import load_file
    from transformers import GenerationConfig, T5Config, T5ForConditionalGeneration
    folder = Path(folder)
    config = json_file(folder / 'config.json', checked=False)
    need(config.get('model_type') == 't5' and not config.get('auto_map'), 'Cần config T5 local')
    state = load_file(str(folder / 'model.safetensors'), device='cpu')
    need('shared.weight' in state and not (EMBEDDING_KEYS - {'shared.weight'}) & set(state),
         'Weights cần lưu shared embedding một lần')
    for key in EMBEDDING_KEYS - {'shared.weight'}:
        state[key] = state['shared.weight']
    with torch.random.fork_rng(devices=[]), torch.device('cpu'):
        model = T5ForConditionalGeneration(T5Config.from_dict(config))
    assign_exact_state(model, state)
    if (folder / 'generation_config.json').is_file():
        model.generation_config = GenerationConfig.from_pretrained(folder,local_files_only=True)
    validate_cpu_t5(model)
    model.eval()
    return model


def check_snapshot(workspace, handoff, *, folder=None):
    folder = Path(folder).absolute() if folder is not None else workspace.path('candidate')
    need(folder != workspace.root and folder.is_relative_to(workspace.root), 'Snapshot phải nằm trong run Phase3')
    manifest_path = workspace.path(folder.relative_to(workspace.root).as_posix()+'/manifest.json')
    m = json_file(manifest_path)  # Check leaf reparse as well as folder before any JSON read.
    need(type(m.get('schema_version')) is int and m['schema_version'] == 1
         and m.get('kind') == 'phase03-candidate-snapshot' and m.get('synthetic') is workspace.synthetic
         and m.get('candidate') == 'A-10-10' and m.get('source_handoff') == handoff['handoff_pin']
         and m.get('source_model_manifest') == handoff['handoff']['model_manifest']
         and m.get('mapping') == {'encoder': list(A_LAYERS), 'decoder': list(A_LAYERS)}
         and all(type(i) is int for side in m['mapping'].values() for i in side), 'Snapshot sai nguồn/mapping/schema')
    need(m.get('teacher_handoff_verified') is True and m.get('quality_evaluated') is False
         and m.get('resources_benchmarked') is False, 'Snapshot tự nhận kết quả ngoài phạm vi')
    need(m['files'] == file_inventory(folder), 'Snapshot file/hash/size thay đổi')
    expected = set(handoff['artifact']['files'])
    need(set(m['files']) == expected, 'Snapshot thiếu/thừa tokenizer/config/weights')
    for name in expected - {'config.json', 'model.safetensors'}:
        need(m['files'][name] == handoff['artifact']['files'][name], 'Tokenizer/generation config khác teacher')
    cfg = json_file(folder / 'config.json', checked=False)
    from transformers import T5Config
    expected_cfg = T5Config.from_dict(handoff['model_config'])
    expected_cfg.num_layers = expected_cfg.num_decoder_layers = 10
    # JSON changes integer keys (id2label) to strings; compare canonical representations.
    need(canonical(cfg) == canonical(expected_cfg.to_dict()), 'Config A chỉ được đổi số lớp')
    verification = m['copy_verification']
    need(type(verification.get('schema_version')) is int and verification['schema_version'] == 1
         and verification.get('kind') == 'phase03-weight-copy-verification'
         and verification.get('technical_verified') is True
         and verification.get('encoder_layers') == list(A_LAYERS)
         and verification.get('decoder_layers') == list(A_LAYERS)
         and all(verification.get(k) is False for k in ('quality_evaluated','resources_benchmarked','teacher_handoff_verified')),
         'Sai báo cáo copy')
    need(validate_layers(verification['encoder_layers'],12,'encoder copy') == A_LAYERS
         and validate_layers(verification['decoder_layers'],12,'decoder copy') == A_LAYERS, 'Sai index mapping copy')
    return m


def load_candidate(workspace, handoff, *, folder=None):
    folder = Path(folder) if folder is not None else workspace.path('candidate')
    m = check_snapshot(workspace, handoff, folder=folder)
    model = load_local_cpu(folder)
    need(tensor_inventory(model) == m['tensors'], 'Tensor inventory khác snapshot')
    mapping = {k: source_key_for_target(k, A_LAYERS, A_LAYERS) for k in model.state_dict()}
    need(m['copy_verification']['key_mapping'] == mapping, 'Key nguồn trong snapshot sai mapping')
    return model


def create_candidate(workspace, handoff):
    source = load_local_cpu(handoff['model_folder'])
    target, report = build_candidate_a(source)
    with workspace.folder('candidate') as pending:
        write_candidate_snapshot(workspace,handoff,source,target,pending)
    return workspace.pin('candidate/manifest.json')


def write_candidate_snapshot(workspace,handoff,source,target,pending):
    from safetensors.torch import save_file
    report = verify_transfer(source,target)
    (pending / 'config.json').write_bytes(canonical(target.config.to_dict()))
    state = validate_cpu_t5(target)
    save_file({k: t.detach().contiguous().clone() for k,t in state.items()
               if k not in EMBEDDING_KEYS - {'shared.weight'}}, str(pending / 'model.safetensors'), metadata={'format':'pt'})
    for name in handoff['artifact']['files']:
        if name not in ('config.json', 'model.safetensors'):
            shutil.copyfile(handoff['model_folder'] / name, pending / name)
    manifest = {'schema_version':1,'kind':'phase03-candidate-snapshot','candidate':'A-10-10',
                    'synthetic':workspace.synthetic,'source_handoff':handoff['handoff_pin'],
                    'source_model_manifest':handoff['handoff']['model_manifest'],
                    'mapping':{'encoder':list(A_LAYERS),'decoder':list(A_LAYERS)},
                    'files':file_inventory(pending),'tensors':tensor_inventory(target),'copy_verification':report,
                    'teacher_handoff_verified':True,'quality_evaluated':False,'resources_benchmarked':False}
    publish(pending / 'manifest.json', manifest)
    reloaded = load_candidate(workspace, handoff, folder=pending)
    verify_transfer(source, reloaded)
    # Check that the byte-identical tokenizer package is loadable offline.
    from transformers import AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(pending,local_files_only=True,trust_remote_code=False)
    need(tokenizer.pad_token_id == target.config.pad_token_id and tokenizer.eos_token_id == target.config.eos_token_id
         and len(tokenizer) <= target.config.vocab_size, 'Tokenizer snapshot không tương thích')


def verify_candidate(workspace, handoff):
    source = load_local_cpu(handoff['model_folder'])
    candidate = load_candidate(workspace, handoff)
    report = verify_transfer(source, candidate)
    return {'schema_version':1,'kind':'phase03-official-copy-verification','synthetic':workspace.synthetic,
            'candidate':workspace.pin('candidate/manifest.json'),'source_handoff':handoff['handoff_pin'],
            'teacher_handoff_verified':True,'copy_verification':report,
            'quality_evaluated':False,'resources_benchmarked':False}
