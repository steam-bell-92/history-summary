"""Zero-install entry point: ``python -m src.main``."""

from .gitlens_zero.main import main


if __name__ == "__main__":
    raise SystemExit(main())
