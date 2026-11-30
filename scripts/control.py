#!/usr/bin/env python3
"""Thin wrapper (legacy path). Prefer the installed command: autonomous-control"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

from autonomous_ia.control import main

if __name__ == '__main__':
    main()
