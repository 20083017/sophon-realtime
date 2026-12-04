#!/usr/bin/env python3
"""Explicit application-relay entry point; help/import never starts a service."""
from pathlib import Path
import sys


def main():
    # -I omits cwd/script directory; add only this trusted repository sibling.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from sophon_live.s1_application import main as run
    run()


if __name__ == '__main__':
    main()
