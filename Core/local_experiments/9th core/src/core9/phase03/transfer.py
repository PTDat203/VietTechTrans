"""Copy block T5 theo mapping; không loader, forward/generate hoặc đổi dtype nguồn."""

from copy import deepcopy
import hashlib
import re

from core9.phase01.storage import PipelineError


A_LAYERS = (0, 1, 2, 4, 5, 6, 7, 9, 10, 11)
EMBEDDING_KEYS = {'shared.weight', 'encoder.embed_tokens.weight', 'decoder.embed_tokens.weight'}
BLOCK_KEY = re.compile(r'^(encoder|decoder)\.block\.(\d+)\.(.+)$')


def need(condition, message):
    if not condition:
        raise PipelineError(message)


def tensor_bytes(tensor):
    """Caller đã kiểm CPU; giữ nguyên representation F16/F32, kể cả signed zero."""
    import torch

    return tensor.detach().contiguous().view(torch.uint8).numpy().tobytes()


def validate_attention_runtime(attention, config):
    """Các thuộc tính dùng trong reshape/position bias không có trong state dict."""
    expected = {'d_model': config.d_model, 'n_heads': config.num_heads,
                'key_value_proj_dim': config.d_kv, 'inner_dim': config.num_heads * config.d_kv,
                'relative_attention_num_buckets': config.relative_attention_num_buckets,
                'relative_attention_max_distance': config.relative_attention_max_distance,
                'dropout': config.dropout_rate}
    for name, value in expected.items():
        actual = getattr(attention, name, None)
        need(type(actual) is type(value) and actual == value,
             f'Attention runtime {name} khác config')


def validate_norm_runtime(norm, config):
    epsilon = getattr(norm, 'variance_epsilon', None)
    need(type(epsilon) is type(config.layer_norm_epsilon) and epsilon == config.layer_norm_epsilon,
         'Layer norm runtime epsilon khác config')


def validate_stack_runtime(stack, is_decoder, config):
    """State dict không chứa các cờ bias/role hoặc runtime index của attention."""
    need(stack.is_decoder is is_decoder, 'Sai role encoder/decoder của stack')
    for index, block in enumerate(stack.block):
        need(block.is_decoder is is_decoder and len(block.layer) == (3 if is_decoder else 2),
             f'block{index}: sai role hoặc số thành phần')
        attention = block.layer[0].SelfAttention
        validate_attention_runtime(attention, config)
        need(attention.is_decoder is is_decoder and type(attention.layer_idx) is int
             and attention.layer_idx == index,
             f'block{index}: sai role/index self-attention')
        need(attention.has_relative_attention_bias is (index == 0)
             and hasattr(attention, 'relative_attention_bias') is (index == 0),
             f'block{index}: sai relative attention bias')
        if is_decoder:
            cross = block.layer[1].EncDecAttention
            validate_attention_runtime(cross, config)
            need(cross.is_decoder is True and type(cross.layer_idx) is int and cross.layer_idx == index
                 and cross.has_relative_attention_bias is False
                 and not hasattr(cross, 'relative_attention_bias'),
                 f'block{index}: sai role/index/bias cross-attention')
        for layer in block.layer:
            validate_norm_runtime(layer.layer_norm, config)
    validate_norm_runtime(stack.final_layer_norm, config)


def validate_cpu_t5(model):
    import torch
    from transformers import T5ForConditionalGeneration

    need(type(model) is T5ForConditionalGeneration, 'Cần T5ForConditionalGeneration thuần, không PEFT/subclass')
    need(model.config.model_type == 't5' and model.config.is_encoder_decoder,
         'Cần T5 encoder-decoder')
    need(model.config.tie_word_embeddings is False and not model.config.tie_encoder_decoder,
         'Cần lm_head riêng và không tie encoder-decoder blocks')
    need(len(model.encoder.block) == model.config.num_layers
         and len(model.decoder.block) == model.config.num_decoder_layers, 'Số block khác config')
    validate_stack_runtime(model.encoder, False, model.config)
    validate_stack_runtime(model.decoder, True, model.config)
    state = model.state_dict()
    need(not any('lora_' in key for key in state), 'Không nhận LoRA chưa merge')
    for key, tensor in state.items():
        need(tensor.device.type == 'cpu', f'{key}: chỉ nhận CPU')
        need(tensor.dtype in (torch.float16, torch.float32), f'{key}: chỉ nhận F16/F32')
        need(bool(torch.isfinite(tensor).all()), f'{key}: tensor không hữu hạn')
    need(model.encoder.embed_tokens.weight is model.shared.weight
         and model.decoder.embed_tokens.weight is model.shared.weight, 'Sai shared embedding alias')
    storage_groups = {}
    for key, tensor in state.items():
        storage_groups.setdefault(tensor.untyped_storage().data_ptr(), set()).add(key)
    aliases = [keys for keys in storage_groups.values() if len(keys) > 1]
    need(len(aliases) == 1 and aliases[0] == EMBEDDING_KEYS,
         'Sai alias weights: chỉ embedding được chia sẻ, lm_head phải riêng')
    return state


def validate_layers(layers, count, label):
    need(isinstance(layers, (tuple, list)) and bool(layers), f'{label}: mapping rỗng/sai kiểu')
    need(all(type(index) is int and 0 <= index < count for index in layers),
         f'{label}: index ngoài phạm vi hoặc sai kiểu')
    need(list(layers) == sorted(set(layers)), f'{label}: mapping phải tăng dần, không lặp')
    need(layers[0] == 0, f'{label}: cần giữ block0 cho relative attention bias')
    return tuple(layers)


def target_config(source, encoder_layers, decoder_layers):
    encoder_layers = validate_layers(encoder_layers, source.config.num_layers, 'encoder')
    decoder_layers = validate_layers(decoder_layers, source.config.num_decoder_layers, 'decoder')
    config = deepcopy(source.config)
    config.num_layers, config.num_decoder_layers = len(encoder_layers), len(decoder_layers)
    return config


def source_key_for_target(key, encoder_layers, decoder_layers):
    """Một quy tắc đổi index dùng cho cả chuyển tensor và đọc báo cáo snapshot."""
    block = BLOCK_KEY.fullmatch(key)
    if not block:
        return key
    side, index, suffix = block.groups()
    layers = encoder_layers if side == 'encoder' else decoder_layers
    need(int(index) < len(layers), 'Key block đích ngoài mapping')
    return f'{side}.block.{layers[int(index)]}.{suffix}'


def transfer_plan(source, target, encoder_layers=A_LAYERS, decoder_layers=A_LAYERS):
    """Kiểm hết trước copy; key, config và shape đều chính xác, không broadcast."""
    source_state = validate_cpu_t5(source)
    target_state = validate_cpu_t5(target)
    enc = validate_layers(encoder_layers, source.config.num_layers, 'encoder')
    dec = validate_layers(decoder_layers, source.config.num_decoder_layers, 'decoder')
    need(target.config.to_dict() == target_config(source, enc, dec).to_dict(),
         'Config đích phải chỉ khác số lớp')
    mapping = {}
    for key, tensor in target_state.items():
        source_key = source_key_for_target(key, enc, dec)
        need(source_key in source_state, f'Thiếu key nguồn: {source_key}')
        need(tensor.shape == source_state[source_key].shape, f'{key}: shape khác nguồn')
        mapping[key] = source_key
    retained = set()
    for key in source_state:
        block = BLOCK_KEY.fullmatch(key)
        if not block or int(block[2]) in (enc if block[1] == 'encoder' else dec):
            retained.add(key)
    need(set(mapping.values()) == retained, 'Thừa/thiếu key của phần nguồn được giữ')
    source_storages = {tensor.untyped_storage().data_ptr() for tensor in source_state.values()}
    need(all(t.untyped_storage().data_ptr() not in source_storages for t in target_state.values()),
         'Nguồn và đích phải độc lập, không chia sẻ storage')
    return mapping


def assign_exact_state(model, state):
    """Gán đủ state của T5 mới, giữ alias sẵn có; không dùng cast ngầm khi copy."""
    import torch

    current = model.state_dict()
    need(set(current) == set(state), 'Thừa/thiếu key đích')
    # Kiểm toàn bảng trước khi thay Parameter đích.
    for key, tensor in state.items():
        need(tensor.device.type == 'cpu' and tensor.dtype in (torch.float16, torch.float32),
             f'{key}: cần tensor CPU F16/F32')
        need(tensor.shape == current[key].shape, f'{key}: shape khác đích')
        need(bool(torch.isfinite(tensor).all()), f'{key}: tensor không hữu hạn')
    for key in EMBEDDING_KEYS:
        need(state[key].dtype == state['shared.weight'].dtype
             and tensor_bytes(state[key]) == tensor_bytes(state['shared.weight']),
             'Các tên embedding có giá trị/dtype khác nhau')
    done = set()
    with torch.no_grad():
        for key, tensor in state.items():
            parameter = model.get_parameter(key)
            if id(parameter) in done:
                continue
            parameter.data = parameter.data.to(dtype=tensor.dtype)
            parameter.copy_(tensor)
            done.add(id(parameter))


def verify_transfer(source, target, encoder_layers=A_LAYERS, decoder_layers=A_LAYERS):
    mapping = transfer_plan(source, target, encoder_layers, decoder_layers)
    source_state, target_state = source.state_dict(), target.state_dict()
    for key, source_key in mapping.items():
        need(target_state[key].dtype == source_state[source_key].dtype, f'{key}: dtype khác nguồn')
        need(tensor_bytes(target_state[key]) == tensor_bytes(source_state[source_key]),
             f'{key}: giá trị khác nguồn mapping')
    return {'schema_version': 1, 'kind': 'phase03-weight-copy-verification',
            'encoder_layers': list(encoder_layers), 'decoder_layers': list(decoder_layers),
            'key_mapping': mapping, 'technical_verified': True,
            'quality_evaluated': False, 'resources_benchmarked': False,
            'teacher_handoff_verified': False}


def copy_t5_weights(source, target, encoder_layers=A_LAYERS, decoder_layers=A_LAYERS):
    mapping = transfer_plan(source, target, encoder_layers, decoder_layers)
    state = source.state_dict()
    assign_exact_state(target, {key: state[source_key] for key, source_key in mapping.items()})
    return verify_transfer(source, target, encoder_layers, decoder_layers)


def build_candidate_a(source):
    """Chỉ dựng từ model CPU caller giao; không đọc teacher/handoff hoặc chạy inference."""
    import torch
    from transformers import T5ForConditionalGeneration

    validate_cpu_t5(source)
    need(source.config.num_layers == 12 and source.config.num_decoder_layers == 12,
         'Ứng viên A yêu cầu nguồn12/12')
    # Không làm thay RNG của caller khi khởi tạo đích; mọi tensor sẽ được chép.
    with torch.random.fork_rng(devices=[]), torch.device('cpu'):
        target = T5ForConditionalGeneration(target_config(source, A_LAYERS, A_LAYERS))
    need(next(target.parameters()).device.type == 'cpu', 'Khởi tạo đích cần mặc định CPU')
    report = copy_t5_weights(source, target)
    target.eval()
    return target, report


def tensor_inventory(model):
    state = validate_cpu_t5(model)
    return {key: {'shape': list(tensor.shape), 'dtype': str(tensor.dtype),
                  'sha256': hashlib.sha256(tensor_bytes(tensor)).hexdigest()}
            for key, tensor in state.items() if key not in EMBEDDING_KEYS - {'shared.weight'}}
