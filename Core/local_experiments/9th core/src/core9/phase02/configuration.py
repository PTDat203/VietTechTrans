"""Read a planning config only; never resolve dataset refs or enable training."""

import json
import math
from pathlib import Path
import re

from core9.phase01.storage import PipelineError, digest, exact_shape, integer, unique_object


GROUPS = ("general", "it_communication", "it_technical")
DIRECTIONS = ("en_to_vi", "vi_to_en")
STAGES = (
    "audit", "preflight", "baseline-validation", "train", "checkpoint-validation",
    "select", "merge", "verify-merged-validation", "prepare-release", "freeze", "test", "handoff",
)
BACKEND_COMMANDS = ("audit", "preflight", "baseline-validation", "train", "checkpoint-validation", "pause", "resume")
COMPLETION_COMMANDS = ('review-prepare', 'select', 'merge', 'verify-merged-validation',
                       'prepare-release', 'freeze', 'test', 'handoff',
                       'prepare-test-v2', 'test-v2', 'handoff-v2')
RESERVED_COMMANDS = ()


def sha256(value, label):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise PipelineError(f"{label}: expected SHA256")


def revision(value, label):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{40}", value):
        raise PipelineError(f"{label}: expected pinned commit revision")


def relative_ref(value, label):
    if (not isinstance(value, str) or not value or "\\" in value or ":" in value
            or any(p in ("", ".", "..") for p in value.split("/"))):
        raise PipelineError(f"{label}: expected local relative ref")


def _fixed(value, expected, label):
    """Current agreed policy; require a deliberate schema/policy edit to change it."""
    if type(value) is not type(expected) or value != expected:
        raise PipelineError(f"{label}: differs from current phase2 policy")


def _section(value, expected, label):
    exact_shape(value, expected, label)
    for key, wanted in expected.items():
        _fixed(value[key], wanted, f"{label}.{key}")


def validate_config(config):
    exact_shape(config, ("schema_version", "execution_enabled", "model", "lora", "dataset",
                         "training", "evaluation", "operations", "runtime"), "phase2 config")
    _fixed(config["schema_version"], 1, "schema_version")
    if type(config["execution_enabled"]) is not bool:
        raise PipelineError("execution_enabled phải là boolean")
    model = config["model"]
    exact_shape(model, ("id", "revision", "tokenizer_revision", "adapter_count",
                        "artifact_manifest_ref", "artifact_manifest_sha256"), "model")
    _fixed(model["id"], "VietAI/envit5-translation", "model.id")
    _fixed(model["adapter_count"], 1, "model.adapter_count")
    for field in ("revision", "tokenizer_revision"):
        if model[field] is not None:
            revision(model[field], f"model.{field}")
    if (model['artifact_manifest_ref'] is None) != (model['artifact_manifest_sha256'] is None):
        raise PipelineError('Cần ref/hash manifest model local cùng nhau')
    if model['artifact_manifest_ref'] is not None:
        relative_ref(model['artifact_manifest_ref'], 'model manifest ref')
        if not model['artifact_manifest_ref'].startswith('artifacts/phase02/'):
            raise PipelineError('Manifest model phải nằm trong artifacts/phase02')
        sha256(model['artifact_manifest_sha256'], 'model manifest hash')
    lora = config["lora"]
    fixed_lora = {"task_type": "SEQ_2_SEQ_LM", "target_modules": ["q", "v"],
                  "dropout": 0, "bias": "none"}
    exact_shape(lora, (*fixed_lora, "r", "alpha"), "lora")
    for key, wanted in fixed_lora.items():
        _fixed(lora[key], wanted, f"lora.{key}")
    # r4 là hướng đã chọn; giữ recipe r8 làm tham chiếu, không mở rank tùy ý.
    if (type(lora['r']) is not int or type(lora['alpha']) is not int
            or (lora['r'], lora['alpha']) not in ((4, 8), (8, 16))):
        raise PipelineError('LoRA chỉ nhận r4/alpha8 hoặc recipe tham chiếu r8/alpha16')
    data = config["dataset"]
    exact_shape(data, ("manifest_ref", "manifest_sha256", "manifest_file_sha256", "hash_kind",
                       "verification_ref", "verification_sha256"), "dataset")
    _fixed(data["hash_kind"], "phase01-canonical-payload", "dataset.hash_kind")
    if len({data[k] is None for k in ('manifest_ref','manifest_sha256','manifest_file_sha256')}) != 1:
        raise PipelineError("Dataset ref/payload hash/byte hash phải được giao cùng nhau")
    if data["manifest_ref"] is not None:
        relative_ref(data["manifest_ref"], "dataset.manifest_ref")
        sha256(data["manifest_sha256"], "dataset.manifest_sha256")
        sha256(data['manifest_file_sha256'], 'dataset.manifest_file_sha256')
        if not data['manifest_ref'].startswith('exports/phase01/') or not data['manifest_ref'].endswith('/manifest.json'):
            raise PipelineError('Dataset manifest phải thuộc exports/phase01/<phiên>/manifest.json')
    if (data['verification_ref'] is None) != (data['verification_sha256'] is None):
        raise PipelineError('Cần ref/hash báo cáo bàn giao cùng nhau')
    if data['verification_ref'] is not None:
        if data['manifest_ref'] is None:
            raise PipelineError('Không pin báo cáo khi chưa pin manifest dataset')
        relative_ref(data['verification_ref'], 'dataset.verification_ref')
        sha256(data['verification_sha256'], 'dataset.verification_sha256')
        if not data['verification_ref'].startswith('artifacts/phase02/') or not data['verification_ref'].endswith('.json'):
            raise PipelineError('Báo cáo bàn giao phải nằm trong artifacts/phase02')
    train = config["training"]
    fixed_train = {"micro_batch_size": 1, "gradient_accumulation_steps": 8,
                   "learning_rate": 0.0002, "optimizer": "adamw", "scheduler": "linear",
                   "warmup_ratio": 0, "precision": "fp16", "seed": 42, "data_seed": 42,
                   "dataloader_workers": 0, "truncation": False, "label_pad_token_id": -100,
                   'weight_decay':0.0,'adam_betas':[0.9,0.999],'adam_epsilon':1e-8}
    exact_shape(train, (*fixed_train, "max_epochs", "source_max_tokens", "target_max_tokens"), "training")
    integer(train['max_epochs'],'max_epochs',1)
    if train['max_epochs']>2:raise PipelineError('Trần recipe là tối đa 2 epoch')
    for key, wanted in fixed_train.items():
        _fixed(train[key], wanted, f"training.{key}")
    for field in ("source_max_tokens", "target_max_tokens"):
        if train[field] is not None:
            integer(train[field], field, 1)
    evaluation = config["evaluation"]
    evaluation_keys = ("directions", "primary_metric", "chrf", "bleu", "sacrebleu_version",
                       "decoding", "review_ids_ref", "review_ids_sha256", "glossary_in_generation")
    # Config lịch sử không có khóa này giữ chính sách stop, không sửa bytes cũ.
    if 'cap_hit_policy' in evaluation:
        evaluation_keys += ('cap_hit_policy',)
    exact_shape(evaluation, evaluation_keys, "evaluation")
    if evaluation.get('cap_hit_policy', 'stop') not in ('stop', 'record_and_score'):
        raise PipelineError('cap_hit_policy phải là stop hoặc record_and_score')
    _fixed(evaluation["directions"], list(DIRECTIONS), "evaluation.directions")
    _fixed(evaluation["primary_metric"], "chrf++", "evaluation.primary_metric")
    _fixed(evaluation["glossary_in_generation"], False, "evaluation.glossary_in_generation")
    _section(evaluation["chrf"], {"beta": 2, "word_order": 2}, "evaluation.chrf")
    _section(evaluation["bleu"], {"tokenize": "none", "lowercase": False,
                              "effective_order": False}, "evaluation.bleu")
    if evaluation["review_ids_ref"] is not None:
        relative_ref(evaluation["review_ids_ref"], "evaluation.review_ids_ref")
        if not evaluation['review_ids_ref'].startswith('artifacts/phase02/'):
            raise PipelineError('Review IDs phải nằm trong artifacts/phase02')
        sha256(evaluation['review_ids_sha256'],'review IDs hash')
    elif evaluation['review_ids_sha256'] is not None:raise PipelineError('Thiếu review IDs ref')
    if evaluation['sacrebleu_version'] is not None and not isinstance(evaluation['sacrebleu_version'], str):
        raise PipelineError('sacrebleu_version phải là version hoặc null')
    if evaluation['decoding'] is not None:
        decoding = evaluation['decoding']
        exact_shape(decoding, ('num_beams', 'do_sample', 'max_new_tokens', 'use_cache'), 'decoding')
        integer(decoding['num_beams'], 'num_beams', 1)
        integer(decoding['max_new_tokens'], 'max_new_tokens', 1)
        _fixed(decoding['do_sample'], False, 'do_sample')
        _fixed(decoding['use_cache'], False, 'use_cache: giữ cùng điều kiện bộ nhớ')
    _section(config["operations"], {"logging_updates": 10, "checkpoint_updates": 100,
             "save_at_epoch_end": True, "pause_at_optimizer_boundary": True,
             "stop_on_error": True, "single_writer": True, "atomic_checkpoint": True}, "operations")
    runtime=config['runtime']
    exact_shape(runtime, ('versions','checkpoint_retention','disk_budget_bytes','device','gradient_checkpointing'), 'runtime')
    if runtime['versions'] is not None:
        if not isinstance(runtime['versions'], dict) or not runtime['versions']:
            raise PipelineError('Cần map version môi trường đã pin')
        if any(not isinstance(k,str) or (v is not None and not isinstance(v,str)) for k,v in runtime['versions'].items()):
            raise PipelineError('Version phải là string hoặc null cho thành phần không có')
    if runtime['checkpoint_retention'] is not None:
        _fixed(runtime['checkpoint_retention'], 'keep_all', 'retention: chưa tự xóa checkpoint')
    if runtime['disk_budget_bytes'] is not None:
        integer(runtime['disk_budget_bytes'], 'disk budget', 1)
    if runtime['device'] is not None and not re.fullmatch(r'cuda:[0-9]+', str(runtime['device'])):
        raise PipelineError('Teacher FP16 cần device CUDA rõ ràng')
    if type(runtime['gradient_checkpointing']) is not bool:
        raise PipelineError('gradient_checkpointing phải là boolean')
    if config['execution_enabled'] and any(model[k] is None for k in
            ('revision','tokenizer_revision','artifact_manifest_ref','artifact_manifest_sha256')):
        raise PipelineError('Chưa pin model local; không bật execution_enabled')


def _reject_constant(value):
    raise PipelineError(f"Non-finite JSON constant: {value}")


def load_config(path):
    config = json.loads(Path(path).read_text(encoding="utf-8"),
                        object_pairs_hook=unique_object, parse_constant=_reject_constant)
    validate_config(config)
    return config


def build_plan(config):
    validate_config(config)
    train = config["training"]
    batch = train["micro_batch_size"] * train["gradient_accumulation_steps"]
    pending = [f"{section}.{key}" for section, keys in (
        ("model", ("revision", "tokenizer_revision", "artifact_manifest_ref", "artifact_manifest_sha256")),
        ("dataset", ("manifest_ref", "manifest_sha256", "manifest_file_sha256", "verification_ref", "verification_sha256")),
        ("training", ("source_max_tokens", "target_max_tokens")),
        ("evaluation", ("sacrebleu_version", "decoding", "review_ids_ref", "review_ids_sha256")),
        ("runtime", ("versions", "checkpoint_retention", "disk_budget_bytes", "device")),
    ) for key in keys if config[section][key] is None]
    return {
        "kind": "phase02_plan", "execution_enabled": False, "ready_for_training": False,
        "dataset_validated": False, "model_loaded": False,
        "config_payload_sha256": digest(config), "pending_bindings": pending,
        "planned": {"train_pairs": None, "directed_examples_per_epoch": None,
                    "effective_batch": batch, "optimizer_updates_per_epoch": None,
                    "max_optimizer_updates": None},
        "stages": list(STAGES),
        "runtime_blocker": "Cần cấp phép, pin local/môi trường/audit và preflight; plan không mở thực thi",
    }


def training_arithmetic(config, counts):
    """Tính từ counts đã đọc; update là điều kiện, không là lịch teacher đã xác minh."""
    validate_config(config)
    exact_shape(counts, ('train','validation','test'), 'actual split counts')
    for split, groups in counts.items():
        exact_shape(groups, GROUPS, split)
        for number in groups.values():integer(number, 'actual count')
    train=config['training'];pairs=sum(counts['train'].values())
    if pairs == 0:raise PipelineError('Không có train pairs để tính')
    directed=pairs*len(DIRECTIONS)
    micro=math.ceil(directed/train['micro_batch_size'])
    full,tail=divmod(micro,train['gradient_accumulation_steps'])
    updates=full+bool(tail)
    return {'pair_counts': {s:sum(c.values()) for s,c in counts.items()},
        'directed_by_split': {s:sum(c.values())*len(DIRECTIONS) for s,c in counts.items()},
        'directed_by_group': {s:{g:{'en_to_vi':n,'vi_to_en':n,'total':n*2} for g,n in c.items()} for s,c in counts.items()},
        'effective_batch_one_gpu': train['micro_batch_size']*train['gradient_accumulation_steps'],
        'micro_batches_per_epoch': micro, 'full_updates_per_epoch': full,
        'tail_micro_batches': tail, 'tail_directed_examples': directed-full*train['micro_batch_size']*train['gradient_accumulation_steps'],
        'conditional_updates_per_epoch': updates,
        'conditional_max_updates': updates*train['max_epochs'],
        'max_directed_examples': directed*train['max_epochs'],
        'assumption': 'Một GPU, đủ mọi mẫu, không drop_last, flush tail ở cuối từng epoch; optimizer không skip bước',
        'teacher_sampler_policy_verified': False,
        'runtime_measured': False, 'gpu_throughput': None, 'vram_bytes': None}
