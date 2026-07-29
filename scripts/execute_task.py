#!/usr/bin/env python3
import argparse
from sweagent.config import load_config
from sweagent.workspace import Workspace
from sweagent.runner import PipelineRunner

def main():
    parser = argparse.ArgumentParser(description='Execute a task against prepared workspaces')
    parser.add_argument('--config', default='config.yaml')
    parser.add_argument('--task', required=True)
    parser.add_argument('--branch', default=None)
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--no-push', action='store_true')
    parser.add_argument('--no-pr', action='store_true')
    args = parser.parse_args()
    cfg = load_config(args.config)
    ws = Workspace(cfg)
    PipelineRunner(cfg=cfg, workspace=ws, task=args.task, branch=args.branch, push=not args.no_push and (not args.dry_run), create_pr=not args.no_pr and (not args.dry_run), dry_run=args.dry_run).run()
if __name__ == '__main__':
    main()
