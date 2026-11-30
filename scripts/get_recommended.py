#!/usr/bin/env python3
"""Get Recommended, by Ask Sadman. Run with --help to see the commands."""
import sys

sys.dont_write_bytecode = True

from getrec import cli  # noqa: E402

if __name__ == "__main__":
    sys.exit(cli.main(sys.argv[1:]))
