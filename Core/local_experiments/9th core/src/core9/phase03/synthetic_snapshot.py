"""Snapshot kiểm CPU chỉ dưới SyntheticWorkspace; không loader teacher thật."""

import hashlib
import json
import os
from pathlib import Path
import uuid

from core9.phase01.storage import SyntheticWorkspace, atomic_document, canonical, unique_object
from .transfer import (A_LAYERS, EMBEDDING_KEYS, assign_exact_state, need,
                       source_key_for_target, tensor_inventory, validate_cpu_t5, validate_layers, verify_transfer)


def file_pin(path):
    with Path(path).open('rb') as handle:
        sha = hashlib.file_digest(handle, 'sha256').hexdigest()
    return {'bytes': Path(path).stat().st_size, 'sha256': sha}


def fixture_path(workspace, ref):
    need(type(workspace) is SyntheticWorkspace, 'Chỉ nhận SyntheticWorkspace, không reader teacher thật')
    path = workspace.path(ref)
    need(path != workspace.root, 'Snapshot cần folder con riêng')
    return path


def save_synthetic_snapshot(workspace, ref, source, candidate):
    """Công bố folder mới sau khi đủ file/hash; không ghi đè hoặc tạo handoff giả."""
    from safetensors.torch import save_file

    destination = fixture_path(workspace, ref)
    need(not destination.exists(), 'Snapshot đã tồn tại; không ghi đè')
    need(source.config.num_layers == 12 and source.config.num_decoder_layers == 12,
         'Snapshot A chỉ nhận nguồn12/12')
    report = verify_transfer(source, candidate)
    with workspace.writer():
        need(not destination.exists(), 'Snapshot đã tồn tại; không ghi đè')
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = workspace.path(destination.parent / ('.pending-phase03-' + uuid.uuid4().hex))
        temporary.mkdir()
        try:
            (temporary / 'config.json').write_bytes(canonical(candidate.config.to_dict()))
            state = validate_cpu_t5(candidate)
            weights = {key: value.detach().contiguous().clone() for key, value in state.items()
                       if key not in EMBEDDING_KEYS - {'shared.weight'}}
            save_file(weights, str(temporary / 'model.safetensors'), metadata={'format': 'pt'})
            manifest = {'schema_version': 1, 'kind': 'phase03-synthetic-snapshot', 'synthetic': True,
                        'candidate': 'A-10-10', 'encoder_layers': list(A_LAYERS), 'decoder_layers': list(A_LAYERS),
                        'files': {name: file_pin(temporary / name) for name in ('config.json', 'model.safetensors')},
                        'tensors': tensor_inventory(candidate), 'copy_verification': report,
                        'teacher_handoff_verified': False, 'quality_evaluated': False,
                        'resources_benchmarked': False}
            atomic_document(temporary / 'manifest.json', manifest, immutable=True)
            # Đọc lại bằng chính reader trước công bố, không gọi forward/generate.
            reloaded = load_synthetic_snapshot(workspace, temporary)
            verify_transfer(source, reloaded)
            need(not destination.exists(), 'Đích xuất hiện trong lúc ghi')
            os.rename(temporary, destination)
        finally:
            # Chỉ dọn ba file tự tạo dưới scope đã kiểm; không xóa đệ quy.
            if temporary.exists():
                for name in ('manifest.json', 'model.safetensors', 'config.json'):
                    workspace.path(temporary / name).unlink(missing_ok=True)
                workspace.path(temporary).rmdir()
    return destination


def load_synthetic_snapshot(workspace, ref):
    import torch
    from safetensors.torch import load_file
    from transformers import T5Config, T5ForConditionalGeneration

    folder = fixture_path(workspace, ref)
    manifest_path = workspace.path(folder / 'manifest.json')
    manifest = workspace.read(manifest_path, checked=True)
    need(manifest.get('kind') == 'phase03-synthetic-snapshot'
         and type(manifest.get('schema_version')) is int and manifest['schema_version'] == 1
         and manifest.get('synthetic') is True and manifest.get('candidate') == 'A-10-10', 'Sai kind/synthetic snapshot')
    need(validate_layers(manifest.get('encoder_layers'), 12, 'encoder snapshot') == A_LAYERS
         and validate_layers(manifest.get('decoder_layers'), 12, 'decoder snapshot') == A_LAYERS,
         'Sai mapping snapshot A')
    need(all(manifest.get(key) is False for key in ('teacher_handoff_verified', 'quality_evaluated',
                                                  'resources_benchmarked')), 'Snapshot giả không được nhận kết quả thật')
    verification = manifest.get('copy_verification', {})
    need(isinstance(verification, dict)
         and verification.get('kind') == 'phase03-weight-copy-verification'
         and type(verification.get('schema_version')) is int and verification['schema_version'] == 1
         and verification.get('technical_verified') is True
         and all(verification.get(key) is False for key in ('teacher_handoff_verified', 'quality_evaluated',
                                                           'resources_benchmarked')),
         'Sai phạm vi báo cáo kiểm copy giả')
    need(validate_layers(verification.get('encoder_layers'), 12, 'encoder báo cáo') == A_LAYERS
         and validate_layers(verification.get('decoder_layers'), 12, 'decoder báo cáo') == A_LAYERS,
         'Mapping báo cáo copy khác snapshot A')
    need(set(manifest.get('files', {})) == {'config.json', 'model.safetensors'}, 'Thừa/thiếu file manifest')
    for name, pin in manifest['files'].items():
        need(file_pin(workspace.path(folder / name)) == pin, f'{name}: hash/size khác manifest')
    config = json.loads(workspace.path(folder / 'config.json').read_text(encoding='utf-8'), object_pairs_hook=unique_object)
    need(config.get('num_layers') == 10 and config.get('num_decoder_layers') == 10, 'Snapshot A cần config10/10')
    need(config.get('tie_word_embeddings') is False, 'Snapshot A cần lm_head riêng')
    # Nạp safetensors CPU không qua from_pretrained(dtype=...), tránh cast theo config.
    state = load_file(str(workspace.path(folder / 'model.safetensors')), device='cpu')
    need('shared.weight' in state, 'Thiếu shared.weight')
    need(not (EMBEDDING_KEYS - {'shared.weight'}) & set(state), 'Snapshot phải lưu shared một lần')
    for key in EMBEDDING_KEYS - {'shared.weight'}:
        state[key] = state['shared.weight']
    expected_mapping = {key: source_key_for_target(key, A_LAYERS, A_LAYERS) for key in state}
    need(verification.get('key_mapping') == expected_mapping,
         'Bảng key nguồn trong báo cáo copy khác mapping tensor snapshot')
    with torch.random.fork_rng(devices=[]), torch.device('cpu'):
        model = T5ForConditionalGeneration(T5Config.from_dict(config))
    assign_exact_state(model, state)
    model.eval()
    need(tensor_inventory(model) == manifest.get('tensors'), 'Tensor khác inventory snapshot')
    return model
