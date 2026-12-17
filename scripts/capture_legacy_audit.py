"""Capture comparable test output from the original ZIP and the repaired library."""

import argparse
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile


APP = Path(__file__).resolve().parents[1]
LEGACY = APP / "repooracle-legacy"
STARTER_PREFIX = "Challenge04_Starter_Package/repooracle-legacy"
ORIGINAL_FILES = ("repooracle/__init__.py", "repooracle/oracle.py", "tests/test_oracle.py")
REGRESSION = Path("tests/test_regressions.py")
DISCOVER = "import sys, unittest; sys.path.insert(0, '.'); unittest.main(module=None)"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def capture(directory, log, label, provenance):
    args = ["-E", "-s", "-B", "-X", "utf8", "-c", DISCOVER, "discover", "-s", "tests", "-v"]
    result = subprocess.run([sys.executable, *args], cwd=directory, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, encoding="utf-8", check=False)
    header = (f"{label}\nPython {sys.version.split()[0]}\n"
              "Command: python -E -s -B -X utf8 -c <load unittest from cwd> discover -s tests -v\n"
              f"{provenance}\nProcess exit code: {result.returncode}\n\n")
    log.write_text(header + result.stdout, encoding="utf-8")
    print(f"{log}: exit {result.returncode}")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("starter_zip", type=Path)
    parser.add_argument("--log-dir", type=Path, default=APP / "docs" / "audit-logs")
    args = parser.parse_args()
    args.log_dir.mkdir(parents=True, exist_ok=True)

    with TemporaryDirectory(prefix="repo-oracle-baseline-") as temporary:
        before, after = (Path(temporary) / label for label in ("before", "after"))
        with ZipFile(args.starter_zip) as archive:
            for name in ORIGINAL_FILES:
                destination = before / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(archive.read(f"{STARTER_PREFIX}/{name}"))
        shutil.copytree(before, after)
        shutil.copyfile(LEGACY / "repooracle" / "oracle.py", after / "repooracle" / "oracle.py")
        for directory in (before, after):
            shutil.copyfile(LEGACY / REGRESSION, directory / REGRESSION)

        shared = (f"Starter ZIP SHA-256: {sha(args.starter_zip.read_bytes())}\n"
                  f"Original tests SHA-256: {sha((before / 'tests/test_oracle.py').read_bytes())}\n"
                  f"Regression tests SHA-256: {sha((before / REGRESSION).read_bytes())}")
        baseline = capture(before, args.log_dir / "legacy-before.txt", "Original starter library",
                           shared + f"\nLibrary SHA-256: {sha((before / 'repooracle/oracle.py').read_bytes())}")
        repaired = capture(after, args.log_dir / "legacy-after.txt", "Repaired library",
                           shared + f"\nLibrary SHA-256: {sha((after / 'repooracle/oracle.py').read_bytes())}")

    if baseline.returncode != 1 or "FAILED (failures=" not in baseline.stdout or "errors=" in baseline.stdout:
        sys.exit("Expected regression assertion failures from the starter library. See the captured log.")
    if repaired.returncode != 0 or "\nOK\n" not in repaired.stdout:
        sys.exit("Expected the same tests to pass with the repaired library. See the captured log.")


if __name__ == "__main__":
    main()
