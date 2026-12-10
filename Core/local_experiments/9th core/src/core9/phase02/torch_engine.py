"""Engine tensor dùng chung; CPU fixture hoặc PEFT/CUDA đã được loader cấp phép."""

import io
import math
import random
from contextlib import contextmanager, nullcontext

import numpy as np
import torch

from core9.phase01.storage import PipelineError, canonical, digest


def tensor_bytes(value):
    buffer = io.BytesIO()
    torch.save(value, buffer)
    return buffer.getvalue()


def load_tensors(raw):
    return torch.load(io.BytesIO(raw), map_location="cpu", weights_only=True)


def require_finite(value, label):
    if isinstance(value, torch.Tensor):
        if not torch.isfinite(value).all().item():
            raise PipelineError(f"Non-finite {label}")
    elif isinstance(value, float) and not math.isfinite(value):
        raise PipelineError(f"Non-finite {label}")
    elif isinstance(value, dict):
        for item in value.values():
            require_finite(item, label)
    elif isinstance(value, (list, tuple)):
        for item in value:
            require_finite(item, label)


class AmpOverflow(RuntimeError):
    """AMP đã bỏ optimizer step và giảm scale; runner phải replay cả accumulation."""

    def __init__(self, old_scale, new_scale):
        super().__init__(f'AMP overflow: scale {old_scale} -> {new_scale}')
        self.old_scale, self.new_scale = old_scale, new_scale


class TorchEngine:
    def __init__(self, model, optimizer, scheduler, loss_fn, *, loss_identity, scaler=None,
                 pinned_identity=None, adapter_state=False, autocast_fp16=False):
        self.model, self.optimizer, self.scheduler = model, optimizer, scheduler
        self.loss_fn, self.scaler = loss_fn, scaler
        parameters = list(model.parameters())
        self.adapter_state, self.autocast_fp16 = adapter_state, autocast_fp16
        if not parameters:raise PipelineError('Model không có parameter')
        self.device=parameters[0].device
        if pinned_identity is None and (sum(p.numel() for p in parameters) > 4096
                or any(p.device.type != "cpu" for p in [*parameters, *model.buffers()])):
            raise PipelineError("Only tiny CPU fixture models are currently executable")
        if not any(p.requires_grad for p in parameters):
            raise PipelineError("No trainable parameters")
        self.check_finite()
        # Fingerprint initial values and recipe, independent of torch.save storage IDs.
        from .checkpoint import byte_hash, decode
        weights = {name: {"shape": list(p.shape), "dtype": str(p.dtype),
                          "bytes": byte_hash(p.detach().contiguous().numpy().tobytes())}
                   for name, p in model.state_dict().items()} if pinned_identity is None else None
        self.identity = {"engine": "torch_peft_v1" if adapter_state else "torch_cpu_v1", "torch": str(torch.__version__),
                         "numpy": np.__version__, "model": type(model).__qualname__, "model_structure": repr(model),
                         "initial_weights": weights, "loss": loss_identity,
                         "trainable": [n for n, p in model.named_parameters() if p.requires_grad],
                         "optimizer": type(optimizer).__qualname__, "defaults": optimizer.defaults,
                         "initial_param_groups": optimizer.state_dict()["param_groups"],
                         "scheduler": type(scheduler).__qualname__, "scheduler_initial": scheduler.state_dict(),
                         "scaler": {"type": type(scaler).__qualname__, "initial": scaler.state_dict()}
                         if scaler is not None else None, "pins":pinned_identity,
                         "device":str(self.device),"adapter_state":adapter_state,"autocast_fp16":autocast_fp16}
        if self.device.type=='cuda':
            props=torch.cuda.get_device_properties(self.device)
            self.identity['gpu']={'name':props.name,'total_memory':props.total_memory,
                                  'capability':[props.major,props.minor],'uuid':str(getattr(props,'uuid','unavailable'))}
        # Normalize tuples (Adam betas, etc.) before comparing with a JSON round trip.
        self.identity = decode(canonical(self.identity))

    @property
    def lr(self):
        return float(self.optimizer.param_groups[0]["lr"])

    @property
    def overflow_policy(self):
        # Policy vận hành ghi riêng trong events/progress; không đổi recipe/pin cũ.
        if self.scaler is None or not self.scaler.is_enabled():
            return None
        return {'version': 'amp-replay-v1', 'max_retries_per_update': 4, 'minimum_scale': 1.0}

    def capture_retry_state(self):
        return {'rng': self.capture_rng(),
                'buffers': {key: value.detach().clone() for key, value in self.model.named_buffers()}}

    def restore_retry_state(self, state):
        buffers = dict(self.model.named_buffers())
        if buffers.keys() != state['buffers'].keys():
            raise PipelineError('Model buffers thay đổi trong AMP retry')
        with torch.no_grad():
            for key, value in state['buffers'].items():
                buffers[key].copy_(value)
        self.restore_rng(state['rng'])

    def _check_cpu_optimizer(self):
        """CPU steps cannot participate in an accelerator graph or hold accelerator tensors."""
        def check(value):
            if isinstance(value, torch.Tensor):
                if value.device.type != 'cpu':raise PipelineError('CPU optimizer có tensor ngoài CPU')
            elif isinstance(value, dict):
                for item in value.values():check(item)
            elif isinstance(value, (tuple,list)):
                for item in value:check(item)
        check([*self.model.parameters(), *self.model.buffers()])
        check(self.optimizer.param_groups);check(self.optimizer.state)
        if any(group.get('capturable',False) for group in self.optimizer.param_groups):
            raise PipelineError('CPU optimizer không hỗ trợ accelerator graph capture')

    @contextmanager
    def _optimizer_step_scope(self):
        if self.device.type != 'cpu':
            yield
            return
        self._check_cpu_optimizer()
        # Torch2.14 checks the current accelerator stream even for CPU Adam.
        # Replace only this optimizer's health check for this CPU step; never
        # patch CUDA/global optimizer behavior or change the real CUDA path.
        name = '_accelerator_graph_capture_health_check'
        if not hasattr(self.optimizer,name):
            yield
            return
        missing = object(); previous = self.optimizer.__dict__.get(name,missing)
        setattr(self.optimizer,name,self._check_cpu_optimizer)
        try:
            yield
        finally:
            if previous is missing:delattr(self.optimizer,name)
            else:setattr(self.optimizer,name,previous)

    def seed(self, seed):
        random.seed(seed)
        np.random.seed(seed)
        torch.random.default_generator.manual_seed(seed)
        if self.device.type=='cuda':torch.cuda.manual_seed(seed)

    def micro_step(self, sample, divisor):
        self.model.train()
        context=torch.autocast('cuda',dtype=torch.float16) if self.autocast_fp16 else nullcontext()
        with context:loss = self.loss_fn(self.model, sample)
        if not isinstance(loss, torch.Tensor) or loss.numel() != 1:
            raise PipelineError("Expected one scalar loss tensor")
        require_finite(loss, "loss")
        scaled = loss / divisor
        if self.scaler is not None:
            scaled = self.scaler.scale(scaled)
        scaled.backward()
        return float(loss.detach().item())

    def update(self):
        if self.scaler is not None:
            self.scaler.unscale_(self.optimizer)
        gradients = [p.grad for p in self.model.parameters() if p.requires_grad and p.grad is not None]
        if not gradients:
            raise PipelineError("No gradients for optimizer update")
        overflow = False
        try:
            require_finite(gradients, "gradient")
        except PipelineError:
            if self.overflow_policy is None:
                raise
            overflow = True
            # Chỉ phục hồi gradient overflow, không tiếp tục từ weights/state lỗi.
            self.check_finite()
        old_scale = self.scaler.get_scale() if self.overflow_policy else None
        executed=[]
        hook=self.optimizer.register_step_post_hook(lambda *args:executed.append(True))
        try:
            with self._optimizer_step_scope():
                if self.scaler is None:self.optimizer.step()
                else:
                    self.scaler.step(self.optimizer)
                    self.scaler.update()
        finally:hook.remove()
        if overflow:
            if executed:
                raise PipelineError('AMP đã cập nhật optimizer dù gradient non-finite; dừng')
            new_scale = self.scaler.get_scale()
            self.check_finite()
            if not 0 < new_scale < old_scale:
                raise PipelineError('AMP overflow không giảm scale; dừng')
            self.optimizer.zero_grad(set_to_none=True)
            raise AmpOverflow(old_scale, new_scale)
        if not executed:raise PipelineError('Optimizer/AMP bỏ bước; dừng strict, không tăng scheduler/counter')
        self.check_finite()
        self.scheduler.step()
        require_finite(self.scheduler.state_dict(), "scheduler")
        self.optimizer.zero_grad(set_to_none=True)

    def check_finite(self):
        require_finite(self.model_state(), "weights")
        require_finite(self.optimizer.state_dict(), "optimizer")
        if self.scaler is not None:
            require_finite(self.scaler.state_dict(), "scaler")

    def model_state(self):
        if self.adapter_state:
            from peft import get_peft_model_state_dict
            return get_peft_model_state_dict(self.model)
        return self.model.state_dict()

    def capture_rng(self):
        numpy_state = np.random.get_state()
        rng = {"python": random.getstate(), "torch_cpu": torch.get_rng_state(),
               "numpy": [numpy_state[0], numpy_state[1].tolist(), *numpy_state[2:]]}
        if self.device.type=='cuda':rng['torch_cuda']={str(self.device):torch.cuda.get_rng_state(self.device)}
        return rng

    def restore_rng(self, rng):
        required={"python","numpy","torch_cpu"}|({'torch_cuda'} if self.device.type=='cuda' else set())
        if set(rng)!=required:raise PipelineError('Incomplete CPU/CUDA RNG state')
        random.setstate(rng['python']);state=rng['numpy']
        np.random.set_state((state[0],np.asarray(state[1],dtype=np.uint32),*state[2:]))
        torch.set_rng_state(rng['torch_cpu'])
        if self.device.type=='cuda':
            if set(rng['torch_cuda'])!={str(self.device)}:raise PipelineError('CUDA RNG device mismatch')
            torch.cuda.set_rng_state(rng['torch_cuda'][str(self.device)],device=self.device)

    def memory(self):
        result={"vram_allocated":None,"vram_reserved":None,"vram_total":None,"ram":None}
        if self.device.type=='cuda':
            result.update(vram_allocated=torch.cuda.memory_allocated(self.device),
                          vram_reserved=torch.cuda.memory_reserved(self.device),
                          vram_total=torch.cuda.get_device_properties(self.device).total_memory)
        return result

    def capture(self):
        self.check_finite()
        return {"adapter_weights": tensor_bytes(self.model_state()),
                "optimizer": tensor_bytes(self.optimizer.state_dict()),
                "scheduler": tensor_bytes(self.scheduler.state_dict()),
                "scaler": tensor_bytes(self.scaler.state_dict() if self.scaler is not None else None),
                "rng": tensor_bytes(self.capture_rng())}

    def restore(self, files):
        weights=load_tensors(files['adapter_weights'])
        if self.adapter_state:
            from peft import set_peft_model_state_dict
            expected=self.model_state()
            if set(weights)!=set(expected) or any(weights[k].shape!=expected[k].shape or weights[k].dtype!=expected[k].dtype for k in expected):
                raise PipelineError('Adapter thiếu/sai key/shape/dtype')
            result=set_peft_model_state_dict(self.model,weights)
            if result.unexpected_keys:raise PipelineError('Adapter có unexpected keys')
        else:self.model.load_state_dict(weights, strict=True)
        self.optimizer.load_state_dict(load_tensors(files["optimizer"]))
        self.scheduler.load_state_dict(load_tensors(files["scheduler"]))
        scaler = load_tensors(files["scaler"])
        if (scaler is None) != (self.scaler is None):
            raise PipelineError("Scaler presence mismatch")
        if self.scaler is not None:
            self.scaler.load_state_dict(scaler)
        self.check_finite()
        require_finite(self.scheduler.state_dict(), "scheduler")
        self.restore_rng(load_tensors(files['rng']))
        self.optimizer.zero_grad(set_to_none=True)
