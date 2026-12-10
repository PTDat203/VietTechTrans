"""Luồng minh họa cho notebook: gọi pipeline Python, chỉ dùng fixture viết tay."""

from pathlib import Path
import tempfile
import unicodedata

from core9.phase01.audit import CLEANING_STEPS
from core9.phase01.configuration import load_scaffold
from core9.phase01.contracts import GROUPS
from core9.phase01.generation import create_run, prepare_batch, progress
from core9.phase01.holdout import lock_holdout, select_holdout
from core9.phase01.processing import batch_report, export_dataset, finalize_train, process_batch
from core9.phase01.storage import SyntheticWorkspace, canonical


def run_demo(project_root):
    """Trả audit thực của hai batch synthetic; dọn run tạm trước khi trả kết quả."""
    root = Path(project_root).resolve()
    if root != Path(__file__).resolve().parents[2]:
        raise ValueError("Chỉ chạy minh họa trong đúng project 9th core")
    base = root / "tests" / ".synthetic_runs"
    base.mkdir(exist_ok=True)
    temporary = tempfile.TemporaryDirectory(prefix="notebook-", dir=base)
    run_root = Path(temporary.name).resolve()
    if not run_root.is_relative_to(base):
        raise ValueError("Đường run synthetic không hợp lệ")
    try:
        ws = SyntheticWorkspace(run_root)

        def write(name, value):
            path = ws.path(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(canonical(value))
            return path

        rows = [{"status": "accepted", "pair": {"pair_id": f"gia-lap-{split}",
            "en": f"SYNTHETIC EN {split}", "vi": f"GIẢ LẬP VI {split}", "group": "general",
            "data_type": "real", "development_use": split == "validation",
            "permitted_uses": ["research", split], "source": {"project_ref": "synthetic-source",
            "source_ref": "fixture-notebook", "ordinal": i,
            "rights_evidence_ref": "quyen-gia-lap", "attribution_ref": "credit-gia-lap"}}}
            for i, split in enumerate(("validation", "test"))]
        source = write("source.json", {"schema_version": 1, "source_project": "synthetic-source", "records": rows,
            "evidence": {"quyen-gia-lap": "Quyền GIẢ LẬP chỉ để kiểm thử", "credit-gia-lap": "Credit GIẢ LẬP"}})
        one = {g: int(g == "general") for g in GROUPS}
        candidate = select_holdout(source, {"validation": one, "test": one}, seed=17,
                                   purpose="research", workspace=ws)
        holdout = lock_holdout(candidate, ws.root / "holdout.json", workspace=ws)
        targets = {g: 10 if g == "general" else 0 for g in GROUPS}
        state = create_run(holdout, targets, max_batches=2, batch_pair_limit=10,
                           request_byte_limit=10000, workspace=ws)
        def pair(en, vi):
            return {"en": en, "vi": vi, "group": "general"}

        nfd = unicodedata.normalize("NFD", "café")
        raw_pairs = [pair("", "rỗng giả lập"), pair("x\0", "control giả lập"),
            pair(rows[1]["pair"]["en"], rows[1]["pair"]["vi"]),
            pair("SYNTHETIC duplicate", "GIẢ LẬP trùng"), pair("SYNTHETIC duplicate", "GIẢ LẬP trùng"),
            pair("https://a.example", "https://b.example"), pair("a@example.test", "b@example.test"),
            pair("Open https://a.example", "Mở https://b.example"),
            pair('"https://a.example"', '"https://b.example"'), pair(f"{nfd} `key_{nfd}`", "GIẢ LẬP literal")]
        request = prepare_batch("minh-hoa-1", "general", 10, holdout=holdout, runtime_ready=True, workspace=ws)
        response = write("responses/minh-hoa-1.json", {"batch_id": request.batch_id, "pairs": raw_pairs})
        process_batch(request, response, holdout=holdout, accepted_train_ref=state, workspace=ws)
        first = batch_report(request, workspace=ws)
        # Hai batch fixture được chỉ định sẵn, không mô phỏng quyết định bên ngoài.
        request2 = prepare_batch("minh-hoa-2", "general", 6, holdout=holdout, runtime_ready=True, workspace=ws)
        response2 = write("responses/minh-hoa-2.json", {"batch_id": request2.batch_id,
            "pairs": [pair(f"SYNTHETIC second batch {i}", f"GIẢ LẬP batch hai {i}") for i in range(6)]})
        process_batch(request2, response2, holdout=holdout, accepted_train_ref=state, workspace=ws)
        second = batch_report(request2, workspace=ws)
        finalize_train(state, targets, workspace=ws)
        exported = export_dataset(state, ws.root / "dataset.json", workspace=ws)
        dataset = ws.read(exported, checked=True)
        config = load_scaffold(root)
        return {"synthetic": True, "steps": list(CLEANING_STEPS), "batches": [first, second],
            "progress": progress(workspace=ws), "export": {"train_counts": dataset["train_counts"],
                "holdout_counts": {split: len(dataset["holdout"][split]) for split in ("validation", "test")}},
            "guards": {"actions": config.project["actions"], "dispatch": config.generation["dispatch_enabled"]}}
    finally:
        temporary.cleanup()
