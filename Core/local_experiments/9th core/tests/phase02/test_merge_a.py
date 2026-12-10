"""Merge A trên CPU với PEFT/T5 nhỏ thật; không dữ liệu/model/GPU thật."""
from copy import deepcopy
import contextlib
import importlib.util
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import torch
from transformers import AutoModelForSeq2SeqLM
from phase02 import test_completion as completion_fixtures
from core9.phase01.storage import PipelineError, canonical, digest
from core9.phase02 import completion as c
from core9.phase02.checkpoint import decode
from core9.phase02.cli import main
from core9.phase02.dataset import load_frozen_test
from core9.phase02.manual import command
from core9.phase02.merge_export import MERGE_A_POLICY, merge_fp32_add_once
from core9.phase02.workspace import TeacherWorkspace


@unittest.skipUnless(importlib.util.find_spec('peft'), 'Cần PEFT sẵn có; toàn bộ phép kiểm dùng CPU')
class MergeATests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.threads = torch.get_num_threads(); torch.set_num_threads(1)

    @classmethod
    def tearDownClass(cls):
        torch.set_num_threads(cls.threads)

    def setUp(self):
        self.f = completion_fixtures.CompletionTests(); self.f.setUp(); self.addCleanup(self.f.doCleanups)
        self.root, self.config = self.f.root, self.f.config
        self.original = self.f.ws
        self.a = TeacherWorkspace(self.root, self.original.run_id, execution_enabled=True, release_variant='merge-a')

    def mixed_model(self):
        from peft import LoraConfig, TaskType, get_peft_model
        model = self.f.f.new_model().half()
        for name, module in model.named_modules():
            if name.endswith('.wo'): module.float()
        before = {k: v.clone() for k, v in model.state_dict().items()}
        net = get_peft_model(model, LoraConfig(task_type=TaskType.SEQ_2_SEQ_LM, r=4, lora_alpha=8,
            lora_dropout=0, target_modules=['q', 'v'], bias='none'))
        with torch.no_grad():
            for name, parameter in net.named_parameters():
                if 'lora_' in name:
                    parameter.data = parameter.data.float()
                    parameter.zero_()
        net.eval()
        return net, before

    def test_fp32_add_differs_from_early_rounding_and_uses_loaded_base_values(self):
        net, _ = self.mixed_model()
        layer = net.base_model.model.encoder.block[0].layer[0].SelfAttention.q
        original = torch.tensor(0.10001, dtype=torch.float32)
        loaded = original.half()
        deltas = torch.linspace(-.005, .005, 20001, dtype=torch.float32)
        early = loaded + deltas.half()
        once = (loaded.float() + deltas).half()
        wrong_base = (original + deltas).half()
        witness = torch.nonzero((early != once) & (once != wrong_base))[0].item()
        delta = deltas[witness]
        with torch.no_grad():
            layer.base_layer.weight.fill_(loaded.item())
            layer.lora_A['default'].weight[0].fill_(1)
            layer.lora_B['default'].weight[:, 0].fill_(float(delta / 2))
        with torch.autocast('cpu', dtype=torch.bfloat16):
            merged = merge_fp32_add_once(net)
        actual = merged.encoder.block[0].layer[0].SelfAttention.q.weight
        self.assertTrue(torch.equal(actual, torch.full_like(actual, once[witness])))
        self.assertFalse(torch.equal(actual, torch.full_like(actual, early[witness])))
        self.assertFalse(torch.equal(actual, torch.full_like(actual, wrong_base[witness])))
        self.assertEqual(actual.dtype, torch.float16)

    def test_preserves_non_lora_tensor_dtype_and_value_and_removes_adapter(self):
        net, before = self.mixed_model()
        with torch.no_grad():
            for name, p in net.named_parameters():
                if 'lora_A' in name: p.fill_(.2)
                if 'lora_B' in name: p.fill_(.03)
        adapter_before = {k: p.clone() for k,p in net.named_parameters() if 'lora_' in k}
        merged = merge_fp32_add_once(net)
        after = merged.state_dict()
        self.assertEqual(before.keys(), after.keys())
        changed = 0
        for key, original in before.items():
            self.assertEqual(after[key].dtype, original.dtype)
            if key.endswith(('.q.weight', '.v.weight')):
                changed += int(not torch.equal(original, after[key]))
            else:
                self.assertTrue(torch.equal(original, after[key]), key)
        self.assertEqual(changed, 6)
        self.assertFalse(any('lora_' in key for key in after))
        self.assertFalse(any(hasattr(m, 'lora_A') for m in merged.modules()))
        self.assertTrue(any(v.dtype == torch.float32 for k,v in after.items() if '.wo.weight' in k))
        self.assertEqual(len(adapter_before), 12)

    def test_nonfinite_or_wrong_adapter_dtype_refused_before_any_base_change(self):
        for kind in ('nonfinite', 'dtype'):
            net, _ = self.mixed_model()
            layers=[m for m in net.modules() if hasattr(m,'lora_A')]
            before=[m.base_layer.weight.clone() for m in layers]
            with torch.no_grad():
                if kind == 'nonfinite': layers[-1].lora_B['default'].weight.fill_(float('nan'))
                else: layers[-1].lora_A['default'].weight.data=layers[-1].lora_A['default'].weight.data.half()
            with self.subTest(kind=kind), self.assertRaises(PipelineError): merge_fp32_add_once(net)
            self.assertTrue(all(torch.equal(m.base_layer.weight,v) for m,v in zip(layers,before)))

    def test_cast_overflow_fails_without_mutating_base(self):
        net, _ = self.mixed_model()
        layers=[m for m in net.modules() if hasattr(m,'lora_A')]
        before=[m.base_layer.weight.clone() for m in layers]
        with torch.no_grad():
            layers[-1].lora_A['default'].weight.fill_(1e5)
            layers[-1].lora_B['default'].weight.fill_(1e5)
        with self.assertRaisesRegex(PipelineError,'Non-finite'): merge_fp32_add_once(net)
        self.assertTrue(all(torch.equal(m.base_layer.weight,v) for m,v in zip(layers,before)))

    def cpu_merge_a(self):
        self.f.ws = self.a
        return self.f.merge_on_cpu()

    def evaluate_a(self):
        def loader(ws, config):
            _, folder = c.verify_snapshot(ws,config)
            return AutoModelForSeq2SeqLM.from_pretrained(folder,local_files_only=True), self.f.tokenizer
        with patch.object(c,'load_merged',side_effect=loader),patch('torch.cuda.empty_cache'),contextlib.redirect_stdout(io.StringIO()):
            return c.verify_merged_validation(self.a,self.root,self.config)

    def test_a_export_reload_preserves_checkpoint_selection_and_legacy_artifacts(self):
        self.f.create_run();self.f.accept();self.f.snapshot()
        protected={p:p.read_bytes() for p in self.original.root.rglob('*') if p.is_file()}
        result=self.cpu_merge_a()
        self.assertEqual(result['ref'],'release/merge-a/teacher-merged/artifact.json')
        manifest, folder=c.verify_snapshot(self.a,self.config)
        self.assertEqual(manifest['merge_policy'],MERGE_A_POLICY)
        reloaded=AutoModelForSeq2SeqLM.from_pretrained(folder,local_files_only=True)
        self.assertFalse(any('lora_' in key for key in reloaded.state_dict()))
        proof=self.evaluate_a()
        self.assertEqual(proof['summary']['outputs']['different_text_count'], 0)
        self.assertEqual(proof['validation']['ref'],'evaluation/validation/merged-a/report.json')
        self.assertEqual(proof['artifact'],result)
        for path,data in protected.items():self.assertEqual(path.read_bytes(),data)
        with self.assertRaisesRegex(PipelineError,'không ghi đè'): self.cpu_merge_a()

    def test_mixed_dtype_serialization_reload_has_exact_tensor_values(self):
        from safetensors.torch import load_file
        net,_=self.mixed_model();merged=merge_fp32_add_once(net)
        folder=self.root/'synthetic-mixed-a';merged.save_pretrained(folder,safe_serialization=True)
        tensors=load_file(folder/'model.safetensors')
        for key,value in tensors.items():
            self.assertTrue(torch.equal(value,merged.state_dict()[key]))
            self.assertEqual(value.dtype,merged.state_dict()[key].dtype)
        reloaded=AutoModelForSeq2SeqLM.from_pretrained(folder,local_files_only=True,torch_dtype=torch.float16)
        for key,value in tensors.items():
            self.assertEqual(reloaded.state_dict()[key].dtype,value.dtype)
            self.assertTrue(torch.equal(reloaded.state_dict()[key],value),key)

    def test_legacy_pass_does_not_open_a_freeze_or_test(self):
        self.f.create_run();self.f.accept();self.f.snapshot();c.freeze(self.original,self.root,self.config)
        with self.assertRaisesRegex(PipelineError,'original'):c.freeze(self.a,self.root,self.config)
        with patch('core9.phase02.dataset._records',side_effect=AssertionError('Opened synthetic test')):
            with self.assertRaises(FileNotFoundError):load_frozen_test(self.root,self.config,run_id=self.a.run_id,release_variant='merge-a')
        self.cpu_merge_a()
        copied=self.original.path('release/merge-verification.json').read_bytes()
        self.a.path(self.a.release_ref('merge-verification.json')).write_bytes(copied)
        with self.assertRaises((PipelineError,FileNotFoundError)):
            c.freeze(self.a,self.root,self.config)
        self.assertFalse(self.a.path(self.a.release_ref('freeze.json')).exists())

    def test_copying_legacy_validation_to_a_is_rejected(self):
        self.f.create_run();self.f.accept();self.f.snapshot();self.cpu_merge_a()
        folder=self.a.path(self.a.merged_validation_ref);folder.mkdir()
        for name in ('report.json','predictions.jsonl'):
            folder.joinpath(name).write_bytes(self.original.path('evaluation/validation/merged/'+name).read_bytes())
        with self.assertRaisesRegex(PipelineError,'identity'):c.comparison(self.a,self.root,self.config)

    def test_a_mismatch_is_reported_and_unselected_a_stays_blocked(self):
        self.f.create_run();self.f.accept();self.f.snapshot();self.cpu_merge_a()
        original=self.original.path('release/merge-verification.json').read_bytes()
        from core9.phase02.validation import generate_details
        def altered(*args,**kwargs):
            value=generate_details(*args,**kwargs)
            return {**value,'raw_prediction':value['raw_prediction']+' SYNTHETIC_CHANGE'}
        with patch('core9.phase02.validation.generate_details',side_effect=altered):
            result=self.evaluate_a()
            self.assertGreater(result['summary']['outputs']['different_text_count'],0)
        proof=c.document(self.a.path(self.a.release_ref('merge-verification.json')))
        self.assertFalse(proof['comparison']['accepted'])
        self.assertEqual(original,self.original.path('release/merge-verification.json').read_bytes())
        with self.assertRaisesRegex(PipelineError,'original'):c.freeze(self.a,self.root,self.config)

    def test_a_cannot_freeze_test_or_handoff_when_owner_chose_original(self):
        self.f.create_run();self.f.accept();self.f.snapshot();self.cpu_merge_a();self.evaluate_a()
        for action in (c.freeze,c.test,c.handoff):
            with self.subTest(action=action.__name__), patch('core9.phase02.dataset._records',side_effect=AssertionError('Test opened')):
                with self.assertRaises((PipelineError,FileNotFoundError)):
                    action(self.a,self.root,self.config)
        for name in ('freeze.json','test-summary.json','phase03-handoff.json'):
            self.assertFalse(self.a.path(self.a.release_ref(name)).exists())
        self.assertTrue(self.original.path('release/merge-comparison.json').exists())

    def test_manual_a_actions_route_explicitly_and_cli_guard_precedes_io(self):
        profile={'run_id':self.a.run_id,'config':{'ref':'synthetic-config'}}
        for action in ('merge','verify-merged-validation','freeze','test','handoff'):
            with patch('core9.phase02.manual.profile',return_value=(profile,self.config,self.a)):
                args=command(self.root,action+'-a')
            self.assertEqual(args[0],action)
            self.assertEqual(args[-2:],['--release-variant','merge-a'])
            with patch.object(Path,'read_bytes',side_effect=AssertionError('I/O')),contextlib.redirect_stdout(io.StringIO()) as output:
                code=main([action,'--config','missing','--project-root',str(self.root),'--run-id',self.a.run_id,'--release-variant','merge-a'])
            self.assertEqual(code,2);self.assertIn('EXECUTION_DISABLED',output.getvalue())

    def test_a_notebook_reads_a_paths_and_never_falls_back_to_legacy(self):
        from core9.phase02.notebook_views import load_view
        self.f.create_run();self.f.accept();self.f.snapshot()
        profile={'config':{'ref':'synthetic-config','sha256':'0'*64},'run_id':self.a.run_id}
        with patch('core9.phase02.notebook_views.profile',return_value=(profile,self.config,self.original)),patch('torch.cuda.is_available',side_effect=AssertionError('GPU')):
            view=load_view(self.root,'merge',release_variant='merge-a')
        self.assertIn('Chưa thực hiện',str(view['rows']))
        self.assertIn('A',view['title'])


if __name__=='__main__':unittest.main()
