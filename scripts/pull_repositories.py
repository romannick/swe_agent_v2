#!/usr/bin/env python3
import argparse
from sweagent.config import load_config
from sweagent.workspace import Workspace

def main():
    parser = argparse.ArgumentParser(description='Clone or refresh all repositories configured in config.yaml')
    parser.add_argument('--config', default='config.yaml')
    args = parser.parse_args()
    Workspace(load_config(args.config)).pull_all()
if __name__ == '__main__':
    main()
