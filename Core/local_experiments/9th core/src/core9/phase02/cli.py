"""Phase 2: kế hoạch, kiểm CPU và lệnh teacher riêng; mặc định không mở thực thi."""

import argparse
import json
from pathlib import Path

from .configuration import BACKEND_COMMANDS, COMPLETION_COMMANDS, RESERVED_COMMANDS, build_plan, load_config, training_arithmetic
from .workspace import RELEASE_VARIANTS

SYNTHETIC_COMMANDS = ("synthetic-run", "synthetic-pause", "synthetic-resume")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("capabilities", help="Liệt kê chức năng đã có/chưa triển khai; không I/O")
    commands.add_parser('runtime-info',help='Đọc version dependency local; không hỏi GPU hoặc tải file')
    plan = commands.add_parser("plan", help="Đọc cấu hình và xem kế hoạch; chưa kiểm dữ liệu hoặc chạy train")
    plan.add_argument("--config", type=Path, required=True)
    dataset = commands.add_parser("dataset-check", help="Kiểm/đọc split đã pin; không model hoặc train")
    dataset.add_argument("--project-root", type=Path, required=True)
    dataset.add_argument("--config", type=Path, required=True)
    dataset.add_argument("--split", choices=("train", "validation"), required=True)
    for name in (*BACKEND_COMMANDS, *COMPLETION_COMMANDS):
        command=commands.add_parser(name,help='Backend teacher: mặc định đóng, cần --execute và config đã cấp phép')
        command.add_argument('--config',type=Path,required=True)
        command.add_argument('--project-root',type=Path,required=True)
        command.add_argument('--execute',action='store_true')
        if name in COMPLETION_COMMANDS:
            command.add_argument('--release-variant', choices=RELEASE_VARIANTS, default='original',
                                 help='Nhánh snapshot/evidence; không đổi recipe train')
        if name=='audit':command.add_argument('--output-ref',required=True)
        else:command.add_argument('--run-id',required=True)
        if name in ('preflight','train','resume','checkpoint-validation'):
            command.add_argument('--audit-ref',required=True)
            command.add_argument('--audit-sha256',required=True)
        if name=='preflight':command.add_argument('--output-ref',required=True)
        if name in ('baseline-validation','train','resume','checkpoint-validation'):
            command.add_argument('--preflight-ref',required=True)
            command.add_argument('--preflight-sha256',required=True)
        if name=='train':command.add_argument('--pause-after-updates',type=int)
    for name in SYNTHETIC_COMMANDS:
        command = commands.add_parser(name, help="Thử runner CPU bằng dữ liệu giả trong tests/.synthetic_runs")
        command.add_argument("--workspace", type=Path, required=True)
        if name != "synthetic-pause":
            command.add_argument("--config", type=Path, required=True)
            if name == "synthetic-run":
                command.add_argument("--pause-after-micro", type=int)
    for name in RESERVED_COMMANDS:
        command = commands.add_parser(name, help="Chưa triển khai; dừng trước I/O model/dữ liệu")
        command.add_argument("--config", type=Path)
    args = parser.parse_args(argv)
    if args.command == "capabilities":
        result = {"implemented_commands": ["capabilities", "plan", "dataset-check"],
                  "synthetic_commands": list(SYNTHETIC_COMMANDS),
                  "unimplemented_commands": list(RESERVED_COMMANDS), "runtime_available": False,
                  "synthetic_cpu_runner_available": True,'backend_commands':list(BACKEND_COMMANDS),
                  'backend_implementation_available':True,'teacher_execution_enabled_by_default':False}
        result['completion_commands']=list(COMPLETION_COMMANDS)
    elif args.command=='runtime-info':
        from .local_model import environment_inventory
        result={'versions':environment_inventory(),'gpu_queried':False,'model_loaded':False}
    elif args.command in (*BACKEND_COMMANDS, *COMPLETION_COMMANDS):
        try:
            if args.execute is not True:raise ValueError('EXECUTION_DISABLED: cần --execute trước I/O model/dataset/config')
            config=load_config(args.config)
            from . import backend
            if args.command in COMPLETION_COMMANDS:
                from .completion import execute
                result=execute(args.command,args.project_root,config,run_id=args.run_id,execute=True,
                               release_variant=args.release_variant)
            elif args.command=='audit':
                result=backend.audit_teacher_tokens(args.project_root,config,output_ref=args.output_ref,execute=True)
            elif args.command=='preflight':
                from .preflight import preflight_teacher
                result=preflight_teacher(args.project_root,config,run_id=args.run_id,audit_ref=args.audit_ref,
                    audit_sha256=args.audit_sha256,output_ref=args.output_ref,execute=True)
            elif args.command=='baseline-validation':
                result=backend.baseline_validation(args.project_root,config,run_id=args.run_id,execute=True,
                    preflight_ref=args.preflight_ref,preflight_sha256=args.preflight_sha256)
            elif args.command=='pause':
                result=backend.pause_teacher(args.project_root,config,run_id=args.run_id,execute=True)
            else:
                function=backend.checkpoint_validation if args.command=='checkpoint-validation' else backend.train_teacher
                options={} if args.command=='checkpoint-validation' else {'resume':args.command=='resume'}
                if args.command=='train':options['pause_after_updates']=args.pause_after_updates
                result=function(args.project_root,config,run_id=args.run_id,audit_ref=args.audit_ref,
                    audit_sha256=args.audit_sha256,preflight_ref=args.preflight_ref,
                    preflight_sha256=args.preflight_sha256,execute=True,**options)
        except (ValueError,OSError,RuntimeError,ImportError) as error:
            print(json.dumps({'error':str(error),'operation_complete':False},ensure_ascii=False))
            return 2
    elif args.command == "dataset-check":
        try:
            from .dataset import load_split, read_handoff_metadata
            config = load_config(args.config)
            value = load_split(args.project_root, config, split=args.split, usage=args.split)
            manifest, _ = read_handoff_metadata(args.project_root, config)
            result = {"split": args.split, "counts": value['counts'], "records_read": len(value['records']),
                      "manifest_sha256": value['manifest_sha256'],
                      "verification_sha256": value['verification_sha256'],
                      "global_integrity_source": value['global_integrity_source'],
                      "arithmetic": training_arithmetic(config, manifest['counts']),
                      "model_loaded": False, "training_started": False, "test_evaluated": False}
        except (ValueError, OSError) as error:
            print(json.dumps({"error": str(error), "operation_complete": False}, ensure_ascii=False))
            return 2
    elif args.command in SYNTHETIC_COMMANDS:
        try:
            from core9.phase01.storage import SyntheticWorkspace
            SyntheticWorkspace(args.workspace)  # No model import or config reads before scope guard.
            from .checkpoint import decode
            from .runner import request_pause, validate_settings
            if args.command == "synthetic-pause":
                result = request_pause(args.workspace)
            else:
                settings = decode(args.config.read_bytes())
                validate_settings(settings)
                threshold = getattr(args, "pause_after_micro", None)
                if threshold is not None and threshold < 1:
                    raise ValueError("pause-after-micro must be positive")
                from .synthetic import make_fixture_runner
                def observer(runner, state):
                    if threshold is not None and state["micro_batches"] >= threshold:
                        runner.pause()
                runner = make_fixture_runner(args.workspace, settings, observer=observer)
                result = runner.run(resume=args.command == "synthetic-resume")
        except (ValueError, OSError, RuntimeError, ImportError) as error:
            print(json.dumps({"error": str(error), "operation_complete": False}, ensure_ascii=False))
            return 2
    elif args.command in RESERVED_COMMANDS:
        print(json.dumps({"error": "NOT_IMPLEMENTED", "command": args.command,
                          "operation_complete": False, "artifacts_written": False,
                          "detail": "No model/data I/O or execution; runtime is not implemented"}))
        return 2
    else:
        try:
            result = build_plan(load_config(args.config))
        except (ValueError, OSError) as error:
            print(json.dumps({"error": str(error), "operation_complete": False}, ensure_ascii=False))
            return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0
