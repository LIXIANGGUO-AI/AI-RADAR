from __future__ import annotations

import argparse
import json
import sys

from src.config import load_config
from src.pipeline.run import run_pipeline
from src.utils.http import HttpError


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="ai-frontier",
        description="Collect AI frontier updates from RSS and push to Notion.",
    )
    parser.add_argument("--config", default="configs/sources.json", help="Path to source config json.")
    parser.add_argument("--env-file", default=".env", help="Path to env file.")
    parser.add_argument("--dry-run", action="store_true", help="Do not write to Notion.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        config = load_config(source_config_path=args.config, env_path=args.env_file)
        result = run_pipeline(config, dry_run=args.dry_run)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except FileNotFoundError as exc:
        print(f"[error] Missing required file: {exc}", file=sys.stderr)
        return 2
    except HttpError as exc:
        print(f"[error] HTTP request failed: {exc}", file=sys.stderr)
        return 3
    except Exception as exc:  # noqa: BLE001
        print(f"[error] Pipeline failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
