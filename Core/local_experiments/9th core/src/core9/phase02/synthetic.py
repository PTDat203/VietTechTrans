"""Small CPU fixture factory; all execution uses TrainingRunner, not a separate loop."""

import math
import random

import numpy as np
import torch

from core9.phase01.storage import SyntheticWorkspace
from .runner import TrainingRunner, validate_settings
from .torch_engine import TorchEngine


class TinyAdapter(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.base = torch.nn.Parameter(torch.tensor([[0.2, 0.3]], dtype=torch.float64), requires_grad=False)
        self.a = torch.nn.Parameter(torch.randn(1, 2, dtype=torch.float64) * 0.1)
        self.b = torch.nn.Parameter(torch.zeros(1, 1, dtype=torch.float64))
        self.dropout = torch.nn.Dropout(0.25)

    def forward(self, inputs):
        return inputs @ self.base.T + (self.dropout(inputs) @ self.a.T) @ self.b.T


def fixture_loss(model, example):
    # Exercise Python, NumPy and Torch RNG, not only a deterministic counter.
    perturbation = random.random() * 0.01 + float(np.random.random()) * 0.01
    x = torch.tensor(example["x"], dtype=torch.float64).reshape(1, 2) + perturbation
    target = torch.tensor(example["y"], dtype=torch.float64).reshape(1, 1)
    return torch.nn.functional.mse_loss(model(x), target)


def make_fixture_runner(root, settings, *, examples=None, model=None, scaler=None, **runner_options):
    SyntheticWorkspace(root)  # Reject unsafe scope before constructing any model.
    validate_settings(settings)
    if examples is None:
        examples = [{"sample_id": f"synthetic-{i}", "x": [i / 8, (i % 3) / 3],
                     "y": [3 * i / 8 - 2 * (i % 3) / 3]} for i in range(8)]
    if model is None:
        torch.random.default_generator.manual_seed(1234)
        model = TinyAdapter()
    optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=0.03, foreach=False)
    updates = math.ceil(len(examples) / settings["accumulation"]) * settings["epochs"]
    scheduler = torch.optim.lr_scheduler.LinearLR(optimizer, start_factor=1, end_factor=0.1, total_iters=updates)
    engine = TorchEngine(model, optimizer, scheduler, fixture_loss,
                         loss_identity="synthetic-regression-rng3-v1", scaler=scaler)
    return TrainingRunner(root, engine, examples, settings, **runner_options)
