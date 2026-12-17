"""Run the legacy regressions, service contract tests, and rebuild checks."""

import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main():
    sys.path[:0] = [str(ROOT), str(ROOT / "repooracle-legacy")]
    suite = unittest.TestSuite()
    for directory in (ROOT / "repooracle-legacy" / "tests", ROOT / "tests"):
        suite.addTests(unittest.TestLoader().discover(str(directory)))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
