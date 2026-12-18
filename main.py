#!/usr/bin/env python3
"""Entry point for Vaulty File Decoder (GUI by default, CLI when arguments are passed)."""

import sys

from vdecoder.cli import main

if __name__ == "__main__":
    sys.exit(main())
