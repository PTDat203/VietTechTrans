"""CPU optimizer updates cannot query CUDA or change the CUDA execution path."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import torch
from core9.phase01.storage import PipelineError
from core9.phase02.synthetic import make_fixture_runner

ROOT = Path(__file__).resolve().parents[2]


class CpuIsolationTests(unittest.TestCase):
    def setUp(self):
        base = ROOT/'tests/.synthetic_runs';base.mkdir(parents=True,exist_ok=True)
        temp = tempfile.TemporaryDirectory(prefix='cpu-isolation-',dir=base)
        self.addCleanup(temp.cleanup)
        settings=json.loads((ROOT/'configs/phase02/synthetic-runner.json').read_text())
        self.runner=make_fixture_runner(Path(temp.name),settings,console=io.StringIO())

    def test_real_cpu_optimizer_and_scaler_never_query_accelerator(self):
        for scaled in (False,True):
            with self.subTest(scaler=scaled):
                if scaled:self.runner.engine.scaler=torch.amp.GradScaler('cpu')
                engine=self.runner.engine;before=engine.optimizer._accelerator_graph_capture_health_check
                with patch('torch.cuda._lazy_init',side_effect=AssertionError('CUDA init')) as init, \
                     patch('torch.accelerator.current_stream',side_effect=AssertionError('Accelerator query')), \
                     patch.object(torch.optim.Optimizer,'_accelerator_graph_capture_health_check',
                                  side_effect=AssertionError('CPU called accelerator health check')):
                    engine.micro_step(self.runner.examples[0],1);engine.update()
                    init.assert_not_called()
                self.assertEqual(engine.optimizer._accelerator_graph_capture_health_check,before)
        self.assertFalse(torch.cuda.is_initialized())

    def test_optimizer_instance_hook_restored_after_failure(self):
        engine=self.runner.engine;calls=[]
        original=lambda:calls.append('original')
        engine.optimizer._accelerator_graph_capture_health_check=original
        with self.assertRaisesRegex(OSError,'synthetic step'):
            with engine._optimizer_step_scope():
                engine.optimizer._accelerator_graph_capture_health_check()
                raise OSError('synthetic step')
        self.assertIs(engine.optimizer._accelerator_graph_capture_health_check,original)
        self.assertFalse(calls)

    def test_cpu_scope_rejects_accelerator_state_and_capturable_groups(self):
        engine=self.runner.engine;parameter=next(engine.model.parameters())
        engine.optimizer.state[parameter]['invalid']=torch.empty(1,device='meta')
        with self.assertRaisesRegex(PipelineError,'ngoài CPU'):
            with engine._optimizer_step_scope():self.fail('Accepted non-CPU state')
        engine.optimizer.state.clear();engine.optimizer.param_groups[0]['capturable']=True
        with self.assertRaisesRegex(PipelineError,'graph capture'):
            with engine._optimizer_step_scope():self.fail('Accepted capturable CPU group')

    def test_cuda_scope_keeps_native_optimizer_health_check(self):
        engine=self.runner.engine;native=engine.optimizer._accelerator_graph_capture_health_check
        engine.device=torch.device('cuda:0')  # Metadata only, no GPU tensor or call.
        with patch('torch.cuda._lazy_init',side_effect=AssertionError('CUDA init')) as init:
            with engine._optimizer_step_scope():
                self.assertEqual(engine.optimizer._accelerator_graph_capture_health_check,native)
            init.assert_not_called()
        self.assertFalse(torch.cuda.is_initialized())
