"""Vòng update/checkpoint dùng chung; teacher chỉ nhận workspace/binding được cấp phép."""

from copy import deepcopy
import math
import random
import signal
import sys
import threading
import time
import uuid

from core9.phase01.storage import PipelineError, SyntheticWorkspace, canonical, digest, exact_shape, integer
from .checkpoint import CheckpointStore, atomic_bytes, decode, writer_lock


class ValidationPaused(RuntimeError):
    """Validation dở được chạy lại; epoch train đã checkpoint không chạy lại."""


def validate_settings(settings):
    exact_shape(settings, ("schema_version", "mode", "epochs", "accumulation", "checkpoint_updates",
                           "logging_updates", "seed", "data_seed"), "runner settings")
    if type(settings["schema_version"]) is not int or settings["schema_version"] != 1 or settings["mode"] not in ('synthetic_cpu','teacher_lora'):
        raise PipelineError('Runner schema/mode không hợp lệ')
    for key in ("epochs", "accumulation", "checkpoint_updates", "logging_updates"):
        integer(settings[key], key, 1)
    for key in ("seed", "data_seed"):
        integer(settings[key], key)
    if settings['mode']=='synthetic_cpu' and (settings["epochs"] > 4 or settings["accumulation"] > 16):
        raise PipelineError("Fixture runner limits exceeded")
    if settings["seed"] >= 2**32 or settings["data_seed"] >= 2**32:
        raise PipelineError("Fixture seeds must be uint32")


def _tuples(value):
    return tuple(_tuples(x) for x in value) if isinstance(value, list) else value


def request_pause(root, *, workspace=None):
    workspace = workspace if workspace is not None else SyntheticWorkspace(root)
    record = decode(workspace.path("run.json").read_bytes())
    if record.get("kind") not in ('synthetic_cpu_run','teacher_lora_run','teacher_preflight_run'):
        raise PipelineError("Not an initialized fixture run")
    request = {"request_id": uuid.uuid4().hex, "binding": record["binding"]}
    atomic_bytes(workspace.path("pause.request.json"), canonical(request))
    return {"pause_requested": True, "paused": False, "request_id": request["request_id"]}


class TrainingRunner:
    def __init__(self, root, engine, examples, settings, *, console=None, observer=None, clock=time, save_fault=None,
                 workspace=None, binding=None, epoch_callback=None,purpose='train'):
        validate_settings(settings)
        if settings['mode']=='teacher_lora':
            from .workspace import TeacherWorkspace
            if not isinstance(workspace,TeacherWorkspace) or binding is None or not engine.adapter_state:
                raise PipelineError('Teacher cần workspace/PEFT/binding được backend cấp phép')
            self.workspace=workspace
        else:self.workspace = SyntheticWorkspace(root)
        if not isinstance(examples, list) or not examples or (settings['mode']=='synthetic_cpu' and len(examples)>64):
            raise PipelineError("Expected 1..64 explicitly supplied synthetic examples")
        ids = []
        for example in examples:
            if (not isinstance(example, dict) or not isinstance(example.get("sample_id"), str)
                    or (settings['mode']=='synthetic_cpu' and not example['sample_id'].startswith('synthetic-'))):
                raise PipelineError("Fixture example needs a synthetic sample_id")
            ids.append(example["sample_id"])
        if len(ids) != len(set(ids)):
            raise PipelineError("Duplicate sample_id")
        self.examples, self.settings = deepcopy(examples), deepcopy(settings)
        self.example_count = len(self.examples)
        self.example_hashes = [digest(x) for x in self.examples]
        self.examples_sha256=digest(self.examples)
        self.engine = engine
        self.recipe = {"settings": self.settings, "engine": deepcopy(engine.identity)}
        if purpose not in ('train','gpu_preflight'):raise PipelineError('Purpose không hợp lệ')
        self.purpose=purpose
        if purpose!='train':self.recipe['purpose']=purpose
        self.binding = {"run_id": self.workspace.root.name,
                        "base_revision": digest(engine.identity)[0:40],
                        "tokenizer_revision": digest("no-tokenizer-cpu-fixture")[0:40],
                        "run_config_sha256": digest(self.recipe), "dataset_manifest_sha256": digest(self.examples)}
        if binding is not None:
            self.recipe['examples_sha256']=self.examples_sha256
            self.binding={**binding,'run_config_sha256':digest(self.recipe)}
        self.run_kind='teacher_preflight_run' if purpose=='gpu_preflight' else settings['mode']+'_run'
        self.epoch_callback=epoch_callback
        self.store = CheckpointStore(self.workspace, self.binding, fault=save_fault)
        self.console = console if console is not None else sys.stderr
        self.observer, self.clock = observer, clock
        self.pause_requested = False
        self.session_id = uuid.uuid4().hex
        self._used = False

    def pause(self):
        self.pause_requested = True

    def _check_binding(self, *, full_data=False):
        if (digest(self.recipe) != self.binding["run_config_sha256"]
                or self.settings != self.recipe["settings"]
                or self.engine.identity != self.recipe["engine"]
                or len(self.examples) != self.example_count
                or (full_data and digest(self.examples) != self.examples_sha256)):
            raise PipelineError("Run configuration/model/data binding changed")

    def _snapshot(self):
        state = deepcopy(self.state)
        state["active_seconds"] = self.active_base + max(0.0, self.clock.monotonic() - self.started)
        state["updated_at"] = self.clock.time()
        speed = state["micro_batches"] / state["active_seconds"] if state["active_seconds"] > 0 and state["micro_batches"] else None
        state["examples_per_second"] = speed
        total = len(self.examples) * self.settings["epochs"]
        state["eta_seconds_estimate"] = max(0, total - state["micro_batches"]) / speed if speed else None
        state["total_micro_batches"] = total
        state["planned_updates"] = math.ceil(len(self.examples) / self.settings["accumulation"]) * self.settings["epochs"]
        state["lr"] = self.engine.lr if math.isfinite(self.engine.lr) else None
        window = state.get("loss_window", [])
        state["mean_loss"] = sum(window) / len(window) if window else None
        state['memory']=self.engine.memory()
        state["session_id"] = self.session_id
        state["mode"] = self.settings["mode"]
        state['purpose']=self.purpose
        state["teacher_trained"] = self.purpose=='train' and self.settings['mode']=='teacher_lora' and state['status']=='training_completed'
        state["binding"] = self.binding
        return state

    def _emit(self, event, **details):
        snapshot = self._snapshot()
        row = {"event": event, "state": snapshot, **details}
        path = self.workspace.path(f"events/{self.session_id}.jsonl")
        raw = canonical(row) + b"\n"
        with path.open("ab") as handle:
            if handle.write(raw) != len(raw):
                raise OSError("Short event log write")
            handle.flush()
            import os
            os.fsync(handle.fileno())
        atomic_bytes(self.workspace.path("status.json"), canonical(snapshot))
        if event == 'amp_policy':
            print(f"[amp_policy] {details['policy']} previous={details['previous_policy']}",
                  file=self.console, flush=True)
        elif event in ('amp_overflow_retry', 'amp_overflow_exhausted'):
            print(f"[{event}] next_update={snapshot['optimizer_step'] + 1} retry={details['retry']} "
                  f"scale={details['old_scale']}->{details['new_scale']} "
                  f"discarded_micro={len(details['discarded_sample_ids'])} counters_rolled_back=True",
                  file=self.console, flush=True)
        if snapshot['stage'] == 'validation':
            progress = snapshot.get('validation_progress')
            count = (f"{progress['completed']}/{progress['total']} "
                     f"({100 * progress['completed'] / progress['total']:.1f}%)"
                     if progress and progress.get('total', 0) > 0 else 'unavailable')
            print(f"[{snapshot['status']}/validation] epoch={snapshot['epoch_display']}/{self.settings['epochs']} "
                  f"validation={count} train_update={snapshot['optimizer_step']}/{snapshot['planned_updates']} "
                  f"VRAM={snapshot['memory']}", file=self.console, flush=True)
            return snapshot
        speed = snapshot["examples_per_second"]
        eta = snapshot["eta_seconds_estimate"]
        print(f"[{snapshot['status']}/{snapshot['stage']}] epoch={snapshot['epoch_display']}/{self.settings['epochs']} "
              f"micro={snapshot['micro_batches']}/{snapshot['total_micro_batches']} "
              f"update={snapshot['optimizer_step']}/{snapshot['planned_updates']} "
              f"accum={snapshot['accumulation_step']} loss={snapshot['loss']} lr={snapshot['lr']} "
              f"speed={speed if speed is not None else 'unavailable'} "
              f"ETA~{eta if eta is not None else 'unavailable'}s VRAM={snapshot['memory']}", file=self.console, flush=True)
        return snapshot

    def _poll_pause(self):
        path = self.workspace.path("pause.request.json")
        if path.exists():
            record = decode(path.read_bytes())
            exact_shape(record, ("request_id", "binding"), "pause request")
            if (record["binding"] != self.binding or not isinstance(record["request_id"], str)
                    or len(record["request_id"]) != 32):
                raise PipelineError("Pause request binding mismatch")
            if record["request_id"] != self.state.get("handled_pause_request"):
                self.pause_requested = True
                self.state["handled_pause_request"] = record["request_id"]
        if self.pause_requested and self.state["status"] != "pausing":
            self.state["status"] = "pausing"
            self._emit("pause_requested")

    def _save(self):
        self._check_binding(full_data=True)
        minimum_free = getattr(self.workspace, 'minimum_free_bytes', None)
        if minimum_free is not None:
            import shutil
            if shutil.disk_usage(self.workspace.root).free < minimum_free:
                raise PipelineError('Dung lượng trống thấp hơn mức tối thiểu trước checkpoint; dừng, giữ checkpoint cũ')
        if self.state["accumulation_step"]:
            raise PipelineError("Cannot save partial accumulated gradients")
        previous_stage = self.state["stage"]
        self.state["stage"] = "save"
        self._emit("checkpoint_started")
        files = self.engine.capture()
        files.update(adapter_config=canonical(self.engine.identity), sampler=canonical({
            "order": self.order, "cursor": self.cursor, "random_state": self.sampler_rng.getstate()}),
            progress=canonical(self._snapshot()), run_config=canonical(self.recipe))
        cursor = {"epoch_index": self.state["epoch_index"], "optimizer_step": self.state["optimizer_step"],
                  "next_sample_index": self.cursor, "accumulation_step": 0}
        self.state["last_checkpoint"] = self.store.save(files, cursor)
        self.state["stage"] = previous_stage
        self._emit("checkpoint_saved")

    def _restore(self):
        run = decode(self.workspace.path("run.json").read_bytes())
        if run != {"kind": self.run_kind, "binding": self.binding, "recipe": self.recipe}:
            raise PipelineError("Run/model/data/config binding mismatch; no reset")
        pointer, manifest, files = self.store.load_latest()
        if decode(files["run_config"]) != self.recipe or decode(files["adapter_config"]) != self.engine.identity:
            raise PipelineError("Checkpoint recipe/model mismatch")
        progress, sampler = decode(files["progress"]), decode(files["sampler"])
        amp_fields = {'amp_overflow_policy', 'amp_overflow_count', 'amp_discarded_micro_batches', 'amp_update_retries'}
        if amp_fields.intersection(progress):
            if (not amp_fields <= progress.keys() or self.engine.overflow_policy is None
                    or progress['amp_overflow_policy'] != self.engine.overflow_policy):
                raise PipelineError('Checkpoint AMP recovery policy thiếu hoặc khác phiên hiện tại')
            for field in amp_fields - {'amp_overflow_policy'}:
                integer(progress[field], field)
            if progress['amp_update_retries'] > self.engine.overflow_policy['max_retries_per_update']:
                raise PipelineError('Checkpoint AMP retry budget không hợp lệ')
        exact_shape(sampler, ("order", "cursor", "random_state"), "sampler")
        integer(sampler["cursor"], "sampler cursor")
        n, accumulation = len(self.examples), self.settings["accumulation"]
        order = sampler["order"]
        if (not isinstance(order, list) or (order and (any(type(x) is not int for x in order) or sorted(order) != list(range(n))))
                or not 0 <= sampler["cursor"] < n or (not order and sampler["cursor"] != 0)):
            raise PipelineError("Invalid saved shuffle/cursor")
        for field in ("epoch_index", "optimizer_step", "micro_batches", "accumulation_step"):
            integer(progress.get(field), field)
        epoch, cursor = progress["epoch_index"], sampler["cursor"]
        expected_step = epoch * math.ceil(n / accumulation) + cursor // accumulation
        if (epoch > self.settings["epochs"] or progress["accumulation_step"] != 0 or cursor % accumulation
                or progress["micro_batches"] != epoch * n + cursor or progress["optimizer_step"] != expected_step
                or manifest["cursor"] != {"epoch_index": epoch, "optimizer_step": expected_step,
                                         "next_sample_index": cursor, "accumulation_step": 0}
                or progress.get("binding") != self.binding or (epoch == self.settings["epochs"] and order)):
            raise PipelineError("Checkpoint counters/cursor are inconsistent")
        for field in ("active_seconds", "paused_seconds"):
            value = progress.get(field)
            if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                raise PipelineError("Invalid saved elapsed time")
        self.sampler_rng = random.Random()
        self.sampler_rng.setstate(_tuples(sampler["random_state"]))
        self.order, self.cursor, self.state = order, cursor, progress
        self.engine.restore(files)
        if expected_step and "Adam" in type(self.engine.optimizer).__name__ and not self.engine.optimizer.state:
            raise PipelineError("Missing optimizer history after successful updates")
        if self.engine.scheduler.last_epoch != self.engine.identity["scheduler_initial"]["last_epoch"] + expected_step:
            raise PipelineError("Scheduler counter does not match checkpoint")
        self.state["last_checkpoint"] = pointer
        previous = None
        status_path = self.workspace.path("status.json")
        if status_path.exists():
            try:
                previous = decode(status_path.read_bytes())
            except (ValueError, OSError):
                previous = None
        self.rollback = {"checkpoint_micro_batches": self.state["micro_batches"], "observed_micro_batches": None,
                         "replayed_micro_batches": None, "unreported_work_possible": True}
        if isinstance(previous, dict) and previous.get("binding") == self.binding:
            observed = previous.get("micro_batches")
            if type(observed) is int and observed >= self.state["micro_batches"]:
                self.rollback.update(observed_micro_batches=observed,
                                     replayed_micro_batches=observed - self.state["micro_batches"])
            if (previous.get("status") == "paused" and previous.get("last_checkpoint") == pointer
                    and type(previous.get("paused_at")) in (int, float)):
                self.state["paused_seconds"] += max(0, self.clock.time() - previous["paused_at"])

    def _pending_validation(self):
        epoch=self.state['epoch_index']
        if self.epoch_callback is None or not epoch or epoch in self.state.get('validation_epochs',[]):
            return True
        self._poll_pause()
        if self.pause_requested:return False
        self.state['stage']='validation';self._emit('validation_started',epoch=epoch)
        rng=self.engine.capture_rng()
        try:
            report=self.epoch_callback(self)
        except ValidationPaused:
            return False
        finally:
            self.engine.restore_rng(rng)
        self.state.setdefault('validation_epochs',[]).append(epoch)
        self.state.setdefault('validation_reports',{})[str(epoch)]=report
        self.state['stage']='train';self._emit('validation_completed',epoch=epoch,report=report)
        self._save()
        return True

    def _paused(self):
        self._save()
        self.state.update(status="paused", stage="idle", paused_at=self.clock.time())
        self._emit("paused")
        return self._snapshot()

    def run(self, *, resume=False):
        from .torch_engine import AmpOverflow
        if self._used:
            raise PipelineError("Use a new runner instance to resume; never continue suspect memory")
        self._used = True
        with writer_lock(self.workspace):
            self._check_binding(full_data=True)
            if resume:
                try:
                    self._restore()  # Refusal cannot overwrite the existing run's status/evidence.
                except (ValueError, OSError, RuntimeError):
                    raise
                except Exception as error:
                    raise PipelineError("Invalid or incomplete checkpoint state") from error
                self.active_base = self.state["active_seconds"]
            else:
                if self.workspace.path("run.json").exists() or self.workspace.path("latest.json").exists():
                    raise PipelineError("Run already exists; use resume without resetting")
                self.active_base = 0.0
                self.sampler_rng = random.Random(self.settings["data_seed"])
                self.order, self.cursor = [], 0
                self.engine.seed(self.settings["seed"])
                self.state = {"status": "prepared", "stage": "initialize", "epoch_index": 0,
                              "epoch_display": 1, "optimizer_step": 0, "micro_batches": 0,
                              "accumulation_step": 0, "loss": None, "loss_window": [], "paused_seconds": 0.0,
                              "last_checkpoint": None, "handled_pause_request": None, 'validation_epochs':[], 'validation_reports':{}}
                atomic_bytes(self.workspace.path("run.json"), canonical({"kind": self.run_kind,
                             "binding": self.binding, "recipe": self.recipe}))
            self.started = self.clock.monotonic()
            self.workspace.path("events").mkdir(exist_ok=True)
            previous_signal = None
            if threading.current_thread() is threading.main_thread():
                previous_signal = signal.getsignal(signal.SIGINT)
                def interrupt(signum, frame):
                    if self.pause_requested:
                        raise KeyboardInterrupt
                    self.pause()
                signal.signal(signal.SIGINT, interrupt)
            try:
                self.state.update(status="running", stage="train")
                self._emit("resumed" if resume else "started", **({"rollback": self.rollback} if resume else {}))
                previous_policy = self.state.get('amp_overflow_policy', 'strict-v1')
                policy = self.engine.overflow_policy
                if policy is not None:
                    self.state['amp_overflow_policy'] = policy
                    self.state.setdefault('amp_overflow_count', 0)
                    self.state.setdefault('amp_discarded_micro_batches', 0)
                    self.state.setdefault('amp_update_retries', 0)
                    self._emit('amp_policy', previous_policy=previous_policy, policy=policy)
                if not resume:
                    self._save()  # Initial optimizer/model/RNG checkpoint enables recovery from update 0.
                if not self._pending_validation():return self._paused()
                retry_point = None
                retries = 0
                while self.state["epoch_index"] < self.settings["epochs"]:
                    self._check_binding()
                    self._poll_pause()
                    if self.pause_requested and self.state["accumulation_step"] == 0:
                        return self._paused()
                    if not self.order:
                        self.order = list(range(len(self.examples)))
                        self.sampler_rng.shuffle(self.order)
                        self.cursor = 0
                    self.state["epoch_display"] = self.state["epoch_index"] + 1
                    if policy is not None and retry_point is None:
                        retry_point = {'cursor': self.cursor, 'state': deepcopy(self.state),
                                       'engine': self.engine.capture_retry_state()}
                        retries = self.state['amp_update_retries']
                    index = self.order[self.cursor]
                    sample = self.examples[index]
                    if digest(sample) != self.example_hashes[index]:
                        raise PipelineError("Example binding changed during run")
                    group_start = self.cursor // self.settings["accumulation"] * self.settings["accumulation"]
                    divisor = min(self.settings["accumulation"], len(self.order) - group_start)
                    loss = self.engine.micro_step(sample, divisor)
                    if digest(sample) != self.example_hashes[index]:
                        raise PipelineError("Loss function mutated input data")
                    self.cursor += 1
                    self.state["micro_batches"] += 1
                    self.state["accumulation_step"] += 1
                    self.state["loss"] = loss
                    self.state["loss_window"].append(loss)
                    self.state["loss_window"] = self.state["loss_window"][-self.settings["accumulation"] * self.settings["logging_updates"]:]
                    boundary = self.state["accumulation_step"] == divisor
                    epoch_end = self.cursor == len(self.order)
                    if boundary:
                        try:
                            self.engine.update()
                        except AmpOverflow as error:
                            if retry_point is None:
                                raise PipelineError('AMP overflow thiếu điểm replay; dừng') from error
                            retries += 1
                            overflow_count = self.state['amp_overflow_count'] + 1
                            discarded = self.state['amp_discarded_micro_batches'] + divisor
                            handled_pause = self.state.get('handled_pause_request')
                            discarded_ids = [self.examples[i]['sample_id']
                                             for i in self.order[retry_point['cursor']:self.cursor]]
                            self.cursor = retry_point['cursor']
                            self.state = deepcopy(retry_point['state'])
                            self.state.update(amp_overflow_count=overflow_count,
                                              amp_discarded_micro_batches=discarded,
                                              amp_update_retries=retries,
                                              handled_pause_request=handled_pause)
                            self.engine.restore_retry_state(retry_point['engine'])
                            allowed = (retries <= policy['max_retries_per_update']
                                       and error.new_scale >= policy['minimum_scale'])
                            self._emit('amp_overflow_retry' if allowed else 'amp_overflow_exhausted',
                                       retry=retries, old_scale=error.old_scale, new_scale=error.new_scale,
                                       discarded_sample_ids=discarded_ids, counters_rolled_back=True)
                            if not allowed:
                                raise PipelineError('AMP overflow vượt giới hạn replay/scale; dừng') from error
                            continue
                        retry_point = None
                        if policy is not None:
                            self.state['amp_update_retries'] = 0
                        self.state["optimizer_step"] += 1
                        self.state["accumulation_step"] = 0
                    if epoch_end:
                        self.state["epoch_index"] += 1
                        self.order, self.cursor = [], 0
                    snapshot = self._emit("micro_batch", sample_id=sample["sample_id"], update_committed=boundary)
                    if self.observer is not None:
                        self.observer(self, snapshot)
                    self._poll_pause()
                    if self.pause_requested and boundary:
                        return self._paused()
                    if boundary and self.state["optimizer_step"] % self.settings["logging_updates"] == 0:
                        self._emit("update_summary")
                    if boundary and (epoch_end or self.state["optimizer_step"] % self.settings["checkpoint_updates"] == 0):
                        self._save()
                    if epoch_end and not self._pending_validation():return self._paused()
                self.state.update(status="training_completed", stage="idle")
                self._emit("training_completed")
                return self._snapshot()
            except Exception as error:
                self.state.update(status="failed", stage="failed", error={"type": type(error).__name__, "message": str(error)})
                try:
                    self._emit("failed")
                except Exception as log_error:
                    print(f"FAILED: {error}; failure log unavailable: {log_error}", file=self.console, flush=True)
                raise
            finally:
                if previous_signal is not None:
                    signal.signal(signal.SIGINT, previous_signal)
