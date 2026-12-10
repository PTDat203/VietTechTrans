"""Phương án A: cộng FP32 trên base ĐÃ NẠP, cast một lần, không sửa PEFT."""

from core9.phase01.storage import PipelineError


MERGE_A_POLICY = {
    'name': 'fp32-add-cast-once-v1',
    'base_values': 'already-loaded-per-tensor-dtype',
    'delta_and_add_dtype': 'float32',
    'stored_dtype': 'original-base-tensor-dtype',
}


def merge_fp32_add_once(model):
    """Chỉ vanilla Linear q/v, một adapter FP32; unload không merge lần hai."""
    import torch
    from peft.tuners.lora.layer import Linear, LoraLayer
    from .torch_engine import require_finite

    plans = []
    with torch.no_grad():
        for name, layer in model.named_modules():
            if not isinstance(layer, LoraLayer):
                continue
            if (not isinstance(layer, Linear) or name.rsplit('.', 1)[-1] not in ('q', 'v')
                    or layer.merged or layer.disable_adapters or layer.fan_in_fan_out
                    or layer.lora_variant or len(layer.active_adapters) != 1):
                raise PipelineError('Merge A chỉ nhận một vanilla Linear LoRA q/v chưa merge')
            adapter = layer.active_adapters[0]
            if (set(layer.lora_A) != {adapter} or set(layer.lora_B) != {adapter}
                    or layer.lora_bias[adapter]):
                raise PipelineError('Merge A không nhận adapter phụ hoặc LoRA bias')
            base = layer.get_base_layer()
            A, B = layer.lora_A[adapter].weight, layer.lora_B[adapter].weight
            if (not isinstance(base, torch.nn.Linear) or base.weight.dtype not in (torch.float16, torch.float32)
                    or A.dtype != torch.float32 or B.dtype != torch.float32):
                raise PipelineError('Merge A cần base FP16/FP32 và adapter FP32')
            require_finite([base.weight, A, B], 'merge A input')
            # Tắt autocast để B@A và phép cộng thực sự FP32. .float() dùng
            # đúng giá trị base đã nạp (có thể đã làm tròn FP16), không reload.
            with torch.autocast(device_type=base.weight.device.type, enabled=False):
                delta = (B @ A) * layer.scaling[adapter]
                result = (base.weight.float() + delta).to(base.weight.dtype)
            require_finite(result, 'merge A result')
            plans.append((base.weight, result))
        if not plans:
            raise PipelineError('Merge A không tìm thấy Linear LoRA q/v')
        # Kiểm hết trước khi đụng vào base; lỗi giữa chừng không xuất snapshot.
        for weight, result in plans:
            weight.copy_(result)
    merged = model.unload()  # PEFT merge=False: không cộng thêm delta.
    if any('lora_' in key for key in merged.state_dict()):
        raise PipelineError('Merge A còn adapter sau unload')
    return merged
