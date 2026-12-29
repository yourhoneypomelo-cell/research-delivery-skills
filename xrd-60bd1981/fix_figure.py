#!/usr/bin/env python3
"""Public entry point for the XRD repair Skill."""

import sys

from xrd_impl import main


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
