"""Read-only scaffold commands. No data-operation commands are registered."""

import argparse
import json
from pathlib import Path

from core9 import __version__
from .configuration import holdout_readiness, load_scaffold


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="core9-phase01")
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("command", choices=("check-config", "status"))
    args = parser.parse_args(argv)
    try:
        config = load_scaffold(args.project_root, allow_holdout_action=True, allow_train_actions=True,
                               allow_glossary_action=True, allow_export_action=True)
    except (ValueError, OSError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False))
        return 2
    result = {
        "project": "core9-phase01", "version": __version__, "mode": "scaffold",
        "scope": "configuration_only", "configuration_valid": True,
        "pipeline_implemented": True, "implementation_validation": "synthetic_only", "ready_for_data": False,
        "actions": config.project["actions"], "data_commands": [],
    }
    if args.command == "status":
        result["targets"] = config.policy["targets"]
        result["holdout_membership_ref"] = config.active_holdout["membership_ref"]
        result["active_holdout"] = config.active_holdout
        result["historical_holdout_ref"] = config.holdout["locked_membership_ref"]
        result["holdout_preparation"] = holdout_readiness(config)
        result["note"] = "Configuration only; implemented file pipeline not executed, no data inspection or generation performed"
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0
