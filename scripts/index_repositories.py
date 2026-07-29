#!/usr/bin/env python3
import argparse
from sweagent.config import load_config
from sweagent.workspace import Workspace

def main():
    parser = argparse.ArgumentParser(description='Index all configured repositories')
    parser.add_argument('--config', default='config.yaml')
    args = parser.parse_args()
    Workspace(load_config(args.config)).index_all()
if __name__ == '__main__':
    main()
