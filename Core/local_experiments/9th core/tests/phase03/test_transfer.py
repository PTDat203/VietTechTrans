"""Kiểm mapping/mixed dtype/alias/lưu-nạp; không dataset, pretrained hoặc generate."""

from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import torch
from transformers import T5Config, T5ForConditionalGeneration

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))

from core9.phase01.storage import PipelineError, SyntheticWorkspace, atomic_document
from core9.phase03.transfer import (A_LAYERS, build_candidate_a, copy_t5_weights,
                                   target_config, tensor_bytes, tensor_inventory,
                                   validate_layers, verify_transfer)
from core9.phase03.synthetic_snapshot import (file_pin, load_synthetic_snapshot,
                                             save_synthetic_snapshot)


class TransferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.threads = torch.get_num_threads()
        torch.set_num_threads(1)

    @classmethod
    def tearDownClass(cls):
        torch.set_num_threads(cls.threads)

    def setUp(self):
        base = ROOT / 'tests/.synthetic_runs'
        base.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix='phase03-', dir=base)
        self.addCleanup(self.temp.cleanup)
        self.ws = SyntheticWorkspace(Path(self.temp.name))
        self.source = self.new_model()

    def new_model(self):
        config = T5Config(vocab_size=37, d_model=16, d_ff=32, d_kv=8, num_heads=2,
                          num_layers=12, num_decoder_layers=12, feed_forward_proj='gated-gelu',
                          tie_word_embeddings=False, pad_token_id=0, eos_token_id=1,
                          decoder_start_token_id=0, relative_attention_num_buckets=8,
                          relative_attention_max_distance=16, use_cache=False)
        config.dtype = 'float16'  # Tag config không mô tả toàn bộ dtype weights.
        with torch.random.fork_rng(devices=[]), torch.device('cpu'):
            torch.manual_seed(171)
            model = T5ForConditionalGeneration(config)
        with torch.no_grad():
            for ordinal, (name, parameter) in enumerate(model.named_parameters()):
                # Giá trị khác theo Parameter, đủ phân biệt chép nhầm lớp cùng shape.
                parameter.fill_((ordinal + 1) / 1024)
                if not name.endswith('.wo.weight'):
                    parameter.data = parameter.data.half()
        model.eval()
        return model

    def candidate(self):
        return build_candidate_a(self.source)[0]

    def test_a_exact_keys_bytes_dtype_bias_alias_and_source_unchanged(self):
        before = tensor_inventory(self.source)
        rng = torch.get_rng_state().clone()
        model, report = build_candidate_a(self.source)
        self.assertEqual(len(model.encoder.block), 10)
        self.assertEqual(len(model.decoder.block), 10)
        self.assertEqual(tensor_inventory(self.source), before)
        self.assertTrue(torch.equal(rng, torch.get_rng_state()))
        self.assertTrue(report['technical_verified'])
        self.assertFalse(report['quality_evaluated'])
        self.assertFalse(report['resources_benchmarked'])
        for target_key, source_key in report['key_mapping'].items():
            left, right = model.state_dict()[target_key], self.source.state_dict()[source_key]
            self.assertEqual(left.dtype, right.dtype)
            self.assertEqual(tensor_bytes(left), tensor_bytes(right))
            self.assertNotEqual(left.untyped_storage().data_ptr(), right.untyped_storage().data_ptr())
        self.assertEqual(sum(p.dtype == torch.float32 for p in model.parameters()), 20)
        self.assertIs(model.encoder.embed_tokens.weight, model.shared.weight)
        self.assertIs(model.decoder.embed_tokens.weight, model.shared.weight)
        self.assertIsNot(model.lm_head.weight, model.shared.weight)
        self.assertTrue(model.encoder.block[0].layer[0].SelfAttention.has_relative_attention_bias)
        self.assertFalse(model.encoder.block[1].layer[0].SelfAttention.has_relative_attention_bias)

    def test_identity_control_copies_every_tensor(self):
        layers = tuple(range(12))
        target = self.new_model()
        report = copy_t5_weights(self.source, target, layers, layers)
        self.assertEqual(tensor_inventory(target), tensor_inventory(self.source))
        self.assertTrue(all(k == v for k, v in report['key_mapping'].items()))

    def test_invalid_mappings_stop(self):
        for layers in [(), (0, 0), (0, 2, 1), (1, 2), (0, 12), (0, -1), (False, 1), '0,1']:
            with self.subTest(layers=layers), self.assertRaises(PipelineError):
                validate_layers(layers, 12, 'fixture')

    def test_source_depth_and_wrong_target_config_stop(self):
        self.source.config.num_layers = 11
        with self.assertRaises(PipelineError): build_candidate_a(self.source)
        self.source.config.num_layers = 12
        target = self.candidate()
        target.config.layer_norm_epsilon *= 2
        with self.assertRaisesRegex(PipelineError, 'epsilon'): verify_transfer(self.source, target)
        target = self.candidate()
        target.config.use_cache = True
        with self.assertRaisesRegex(PipelineError, 'Config đích'): verify_transfer(self.source, target)

    def test_missing_key_shape_and_extra_retained_key_stop_before_mutation(self):
        for mode in ('missing', 'shape', 'extra'):
            with self.subTest(mode=mode):
                source = self.new_model()
                target = T5ForConditionalGeneration(target_config(source, A_LAYERS, A_LAYERS))
                before = tensor_inventory(target)
                if mode == 'missing': source.decoder.block[11].layer[2].DenseReluDense.wo.register_parameter('weight', None)
                elif mode == 'shape':
                    module = source.decoder.block[11].layer[2].DenseReluDense.wo
                    module.weight = torch.nn.Parameter(module.weight[:, :-1].clone())
                else: source.decoder.block[11].register_parameter('unexpected', torch.nn.Parameter(torch.ones(1)))
                with self.assertRaises(PipelineError): copy_t5_weights(source, target)
                self.assertEqual(before, tensor_inventory(target))

    def test_nonfinite_unsupported_dtype_and_non_cpu_stop(self):
        for mode in ('nan', 'dtype', 'meta'):
            with self.subTest(mode=mode):
                source = self.new_model()
                p = source.encoder.block[0].layer[0].SelfAttention.q.weight
                if mode == 'nan':
                    with torch.no_grad(): p[0, 0] = float('nan')
                elif mode == 'dtype': p.data = p.data.double()
                else:
                    source.encoder.block[0].layer[0].SelfAttention.q.weight = torch.nn.Parameter(
                        torch.empty(p.shape, device='meta'))
                with self.assertRaises(PipelineError): build_candidate_a(source)

    def test_bad_embedding_head_or_cross_block_alias_rejected(self):
        for mode in ('embedding', 'head', 'blocks'):
            with self.subTest(mode=mode):
                source = self.new_model()
                if mode == 'embedding': source.encoder.embed_tokens = deepcopy(source.encoder.embed_tokens)
                elif mode == 'head': source.lm_head.weight = source.shared.weight
                else:
                    source.encoder.block[1].layer[0].SelfAttention.q.weight = source.encoder.block[0].layer[0].SelfAttention.q.weight
                with self.assertRaisesRegex(PipelineError, 'alias'): build_candidate_a(source)

    def test_same_shape_wrong_layer_dtype_or_value_is_detected(self):
        for mode in ('layer', 'dtype', 'value'):
            with self.subTest(mode=mode):
                target = self.candidate()
                p = target.encoder.block[3].layer[0].SelfAttention.q.weight
                with torch.no_grad():
                    if mode == 'layer': p.copy_(self.source.encoder.block[3].layer[0].SelfAttention.q.weight)
                    elif mode == 'dtype': p.data = p.data.float()
                    else: p[0, 0] += 1
                with self.assertRaises(PipelineError): verify_transfer(self.source, target)

    def test_signed_zero_bytes_are_preserved_and_checked(self):
        with torch.no_grad(): self.source.shared.weight[0, 0] = -0.0
        target = self.candidate()
        with torch.no_grad(): target.shared.weight[0, 0] = 0.0
        with self.assertRaisesRegex(PipelineError, 'giá trị'): verify_transfer(self.source, target)

    def test_lora_state_and_shared_source_target_rejected(self):
        self.source.encoder.block[3].register_parameter('lora_A', torch.nn.Parameter(torch.ones(1)))
        with self.assertRaisesRegex(PipelineError, 'LoRA'): build_candidate_a(self.source)
        source = self.new_model()
        with self.assertRaisesRegex(PipelineError, 'độc lập'):
            copy_t5_weights(source, source, tuple(range(12)), tuple(range(12)))

    def test_roundtrip_preserves_mixed_dtype_config_and_alias_without_inference(self):
        target = self.candidate()
        with patch.object(T5ForConditionalGeneration, 'forward', side_effect=AssertionError('Không inference')), \
             patch.object(T5ForConditionalGeneration, 'generate', side_effect=AssertionError('Không generate')):
            folder = save_synthetic_snapshot(self.ws, 'snapshots/a', self.source, target)
            loaded = load_synthetic_snapshot(self.ws, folder)
        self.assertEqual(target.config.to_dict(), loaded.config.to_dict())
        self.assertEqual(tensor_inventory(target), tensor_inventory(loaded))
        self.assertTrue(verify_transfer(self.source, loaded)['technical_verified'])
        self.assertFalse(torch.cuda.is_initialized())

    def test_outside_paths_and_non_synthetic_workspace_rejected(self):
        target = self.candidate()
        for ref in ('../escape', ROOT / 'jobs/phase03', self.ws.root):
            with self.subTest(ref=str(ref)), self.assertRaises(PipelineError):
                save_synthetic_snapshot(self.ws, ref, self.source, target)
        with self.assertRaises(PipelineError): load_synthetic_snapshot(object(), 'a')

    def test_second_writer_and_existing_snapshot_rejected(self):
        target = self.candidate()
        path = save_synthetic_snapshot(self.ws, 'a', self.source, target)
        before = {p.name: p.read_bytes() for p in path.iterdir()}
        with self.assertRaises(PipelineError): save_synthetic_snapshot(self.ws, 'a', self.source, target)
        self.assertEqual(before, {p.name: p.read_bytes() for p in path.iterdir()})
        with self.ws.writer(), self.assertRaises(FileExistsError):
            save_synthetic_snapshot(self.ws, 'b', self.source, target)

    def test_corrupted_or_missing_files_and_wrong_mapping_stop(self):
        target = self.candidate()
        for mode in ('weights', 'config', 'manifest', 'missing', 'mapping', 'claim'):
            with self.subTest(mode=mode):
                folder = save_synthetic_snapshot(self.ws, mode, self.source, target)
                if mode == 'missing': (folder / 'model.safetensors').unlink()
                elif mode in ('weights', 'config', 'manifest'):
                    name = {'weights': 'model.safetensors', 'config': 'config.json', 'manifest': 'manifest.json'}[mode]
                    path = folder / name
                    path.write_bytes(path.read_bytes() + b'corrupt')
                else:
                    value = self.ws.read(folder / 'manifest.json', checked=True)
                    if mode == 'mapping': value['encoder_layers'][-1] = 10
                    else: value['quality_evaluated'] = True
                    atomic_document(folder / 'manifest.json', value)
                with self.assertRaises((PipelineError, FileNotFoundError, json.JSONDecodeError)):
                    load_synthetic_snapshot(self.ws, folder)

    def test_save_failure_does_not_publish_snapshot(self):
        target = self.candidate()
        def partial_write(weights, filename, **kwargs):
            Path(filename).write_bytes(b'partial safetensors')
            raise OSError('fixture partial write failure')
        with patch('safetensors.torch.save_file', side_effect=partial_write):
            with self.assertRaises(OSError): save_synthetic_snapshot(self.ws, 'failed', self.source, target)
        self.assertFalse((self.ws.root / 'failed').exists())
        self.assertFalse(list(self.ws.root.glob('.pending-phase03-*')))
        self.assertFalse((self.ws.root / '.writer').exists())

    def test_snapshot_rejects_tensor_changes_even_with_updated_file_pin(self):
        from safetensors.torch import load_file, save_file

        target = self.candidate()
        for mode in ('key', 'shape', 'dtype', 'extra_alias'):
            with self.subTest(mode=mode):
                folder = save_synthetic_snapshot(self.ws, 'repin-' + mode, self.source, target)
                path = folder / 'model.safetensors'
                state = load_file(str(path), device='cpu')
                key = 'encoder.block.3.layer.0.SelfAttention.q.weight'
                if mode == 'key': state.pop(key)
                elif mode == 'shape': state[key] = state[key][:, :-1].contiguous()
                elif mode == 'dtype': state[key] = state[key].float()
                else: state['encoder.embed_tokens.weight'] = state['shared.weight'].clone()
                save_file(state, str(path))
                value = self.ws.read(folder / 'manifest.json', checked=True)
                value['files']['model.safetensors'] = file_pin(path)
                atomic_document(folder / 'manifest.json', value)
                with self.assertRaises(PipelineError): load_synthetic_snapshot(self.ws, folder)

    def test_reader_respects_other_writer_and_copy_report_scope(self):
        target = self.candidate()
        folder = save_synthetic_snapshot(self.ws, 'a', self.source, target)
        other_reader = SyntheticWorkspace(self.ws.root)
        with self.ws.writer(), self.assertRaisesRegex(PipelineError, 'writer'):
            load_synthetic_snapshot(other_reader, folder)
        value = self.ws.read(folder / 'manifest.json', checked=True)
        value['copy_verification']['teacher_handoff_verified'] = True
        atomic_document(folder / 'manifest.json', value)
        with self.assertRaisesRegex(PipelineError, 'phạm vi'): load_synthetic_snapshot(self.ws, folder)

    def test_reader_rejects_contradictory_copy_report(self):
        target = self.candidate()
        key = 'encoder.block.3.layer.0.SelfAttention.q.weight'
        for mode in ('encoder', 'decoder', 'key', 'missing_key', 'extra_key', 'schema',
                     'encoder_boolean', 'manifest_schema', 'manifest_encoder_boolean'):
            with self.subTest(mode=mode):
                folder = save_synthetic_snapshot(self.ws, 'report-' + mode, self.source, target)
                manifest = self.ws.read(folder / 'manifest.json', checked=True)
                report = manifest['copy_verification']
                if mode == 'encoder': report['encoder_layers'][3] = 3
                elif mode == 'decoder': report['decoder_layers'][3] = 3
                elif mode == 'key': report['key_mapping'][key] = key
                elif mode == 'missing_key': report['key_mapping'].pop(key)
                elif mode == 'extra_key': report['key_mapping']['unknown.weight'] = 'unknown.weight'
                elif mode == 'schema': report['schema_version'] = 2
                elif mode == 'encoder_boolean': report['encoder_layers'][1] = True
                elif mode == 'manifest_schema': manifest['schema_version'] = True
                else: manifest['encoder_layers'][0] = False
                atomic_document(folder / 'manifest.json', manifest)
                with self.assertRaises(PipelineError):
                    load_synthetic_snapshot(self.ws, folder)

    def test_runtime_bias_and_layer_indices_must_match_structure(self):
        for mode in ('first_bias', 'later_bias', 'encoder_index', 'encoder_index_boolean', 'decoder_index',
                     'cross_index', 'stack_role', 'block_role', 'source_bias'):
            with self.subTest(mode=mode):
                source = self.new_model()
                target = build_candidate_a(source)[0]
                if mode == 'first_bias':
                    target.encoder.block[0].layer[0].SelfAttention.has_relative_attention_bias = False
                elif mode == 'later_bias':
                    target.decoder.block[1].layer[0].SelfAttention.has_relative_attention_bias = True
                elif mode == 'encoder_index': target.encoder.block[3].layer[0].SelfAttention.layer_idx = 4
                elif mode == 'encoder_index_boolean': target.encoder.block[1].layer[0].SelfAttention.layer_idx = True
                elif mode == 'decoder_index': target.decoder.block[9].layer[0].SelfAttention.layer_idx = 11
                elif mode == 'cross_index': target.decoder.block[3].layer[1].EncDecAttention.layer_idx = 4
                elif mode == 'stack_role': target.encoder.is_decoder = True
                elif mode == 'block_role': target.decoder.block[3].is_decoder = False
                else: source.encoder.block[0].layer[0].SelfAttention.has_relative_attention_bias = False
                with self.assertRaises(PipelineError):
                    verify_transfer(source, target)

    def test_snapshot_does_not_accept_other_source_depth_as_a(self):
        target = self.candidate()
        self.source.encoder.block.append(deepcopy(self.source.encoder.block[-1]))
        self.source.config.num_layers = 13
        with self.assertRaisesRegex(PipelineError, 'nguồn12/12'):
            save_synthetic_snapshot(self.ws, 'wrong-depth', self.source, target)
        self.assertFalse((self.ws.root / 'wrong-depth').exists())

    def test_runtime_attention_fields_and_norm_epsilon_match_config(self):
        for which in ('source', 'target'):
            for mode in ('heads', 'kv', 'inner', 'd_model', 'buckets', 'distance',
                         'attention_dropout', 'self_norm', 'cross_norm', 'final_norm'):
                with self.subTest(which=which, mode=mode):
                    source = self.new_model()
                    target = build_candidate_a(source)[0]
                    model = source if which == 'source' else target
                    before = {key: tensor_bytes(value) for key, value in model.state_dict().items()}
                    config_before = deepcopy(model.config.to_dict())
                    attention = model.decoder.block[0].layer[0].SelfAttention
                    if mode in ('heads', 'kv', 'inner', 'd_model', 'buckets', 'distance'):
                        attribute = {'heads': 'n_heads', 'kv': 'key_value_proj_dim', 'inner': 'inner_dim',
                                     'd_model': 'd_model', 'buckets': 'relative_attention_num_buckets',
                                     'distance': 'relative_attention_max_distance'}[mode]
                        setattr(attention, attribute, getattr(attention, attribute) + 1)
                    elif mode == 'attention_dropout': attention.dropout += 0.25
                    elif mode == 'self_norm':
                        model.encoder.block[3].layer[0].layer_norm.variance_epsilon *= 10
                    elif mode == 'cross_norm':
                        model.decoder.block[3].layer[1].layer_norm.variance_epsilon *= 10
                    else: model.decoder.final_layer_norm.variance_epsilon *= 10
                    self.assertEqual(config_before, model.config.to_dict())
                    self.assertEqual(before, {key: tensor_bytes(value) for key, value in model.state_dict().items()})
                    with self.assertRaises(PipelineError): verify_transfer(source, target)

    def test_reparse_fixture_path_is_rejected(self):
        import stat
        from types import SimpleNamespace

        original = Path.lstat
        destination = self.ws.root
        def fake_lstat(path):
            if path == destination:
                return SimpleNamespace(st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
            return original(path)
        with patch.object(Path, 'lstat', fake_lstat), self.assertRaises(PipelineError):
            load_synthetic_snapshot(self.ws, 'a')


if __name__ == '__main__':
    unittest.main()
