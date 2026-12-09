"""``python -m grun doctor ...``, ``python -m grun status ...``, ``python -m grun vendor ...`` and ``python -m grun hold ...``"""
import sys

from . import doctor, hold, status, vendor


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "vendor":
        return vendor.main(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == "hold":
        return hold.cli(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == "status":
        return status.main(sys.argv[2:])
    return doctor.main()


if __name__ == "__main__":
    sys.exit(main())
