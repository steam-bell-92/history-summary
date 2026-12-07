from __future__ import annotations

import sys

from .cli import build_parser, run_cli


def main() -> int:
    """Application entry point."""
    parser = build_parser()
    args = parser.parse_args()
    if not getattr(args, "command", None):
        parser.print_help(sys.stderr)
        return 2
    return run_cli(args)


if __name__ == "__main__":
    sys.exit(main())
