#!/usr/bin/env python3
import argparse
from sweagent.config import load_config
from sweagent.workspace import Workspace
from sweagent.runner import PipelineRunner

def main():
    parser = argparse.ArgumentParser(description='Multi-repo SWE agent dispatcher')
    sub = parser.add_subparsers(dest='command', required=True)
    p_pull = sub.add_parser('pull', help='Pull all configured repositories')
    p_pull.add_argument('--config', default='config.yaml')
    p_index = sub.add_parser('index', help='Index all configured repositories')
    p_index.add_argument('--config', default='config.yaml')
    p_exec = sub.add_parser('execute', help='Execute a task')
    p_exec.add_argument('--config', default='config.yaml')
    p_exec.add_argument('--task', required=True)
    p_exec.add_argument('--branch', default=None)
    p_exec.add_argument('--dry-run', action='store_true')
    p_exec.add_argument('--no-push', action='store_true')
    p_exec.add_argument('--no-pr', action='store_true')
    args = parser.parse_args()
    cfg = load_config(args.config)
    ws = Workspace(cfg)
    if args.command == 'pull':
        ws.pull_all()
    elif args.command == 'index':
        ws.index_all()
    elif args.command == 'execute':
        PipelineRunner(cfg=cfg, workspace=ws, task=args.task, branch=args.branch, push=not args.no_push and (not args.dry_run), create_pr=not args.no_pr and (not args.dry_run), dry_run=args.dry_run).run()
if __name__ == '__main__':
    main()
