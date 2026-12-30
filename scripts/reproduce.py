"""Run both captured protocols sequentially, always writing to a fresh directory."""
import argparse
import csv
import datetime
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "reference"


def summary(path):
    with path.open(encoding="utf-8", newline="") as file:
        return {r["arm"]: r for r in csv.DictReader(file)}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--rounds", type=int, default=10)
    args = ap.parse_args()
    if args.rounds < 1:
        ap.error("rounds must be positive")
    if sys.version_info < (3, 10) or sys.platform != "linux":
        ap.error("Use Python 3.10+ on Linux for a fresh run.")
    if sys.flags.optimize:
        ap.error("Run without -O to preserve the original harness assertions.")
    os.environ.pop("PYTHONOPTIMIZE", None)
    os.environ.pop("PYTHONPATH", None)
    os.environ.pop("PYTHONHOME", None)
    base = ROOT / "runs"
    base.mkdir(exist_ok=True)
    prefix = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ-")
    dest = Path(tempfile.mkdtemp(prefix=prefix, dir=base))
    print(f"Output {dest}", flush=True)
    for lab, target in ((REF, dest / "main"), (REF / "close-check", dest / "close-check")):
        subprocess.run([sys.executable, "-I", "-B", lab / "run.py", ROOT / ".build",
                        target, "--rounds", str(args.rounds)], check=True, cwd=ROOT)
        subprocess.run([sys.executable, "-I", "-B", REF / "analyse.py", target],
                       check=True, cwd=ROOT)
        for cfg in (lab / "results/config").glob("*.cfg"):
            if cfg.read_bytes() != (target / "config" / cfg.name).read_bytes():
                raise ValueError(f"Config changed: {cfg.name}")
    print("\nMedian longest gap between numbered events (ms)")
    print(f"{'Route':<18}{'Reference':>12}{'Local':>12}{'Local close':>14}")
    saved = summary(REF / "results/summary.csv")
    primary = summary(dest / "main/summary.csv")
    closing = summary(dest / "close-check/summary.csv")
    metric = "python_median_max_gap_ms"
    for arm in saved:
        print(f"{arm:<18}{saved[arm][metric]:>12}{primary[arm][metric]:>12}{closing[arm][metric]:>14}")
    print(f"See {dest} for raw logs and summary tables.")


if __name__ == "__main__":
    main()
