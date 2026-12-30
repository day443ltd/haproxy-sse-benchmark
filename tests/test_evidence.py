"""Check the published figures offline, independently of the analysis script."""
import csv
import hashlib
import json
import re
import unittest
from decimal import Decimal
from pathlib import Path
from statistics import median

REFERENCE = Path(__file__).resolve().parents[1] / "reference"
BUILD = REFERENCE / "build"
MAIN = REFERENCE / "results"
CLOSE = REFERENCE / "close-check" / "results"
# Median longest gap, close-check median longest gap, median batch delivery p95 (ms).
EXPECTED = {
    "direct":      ("102.65", "103.1", "0.09"),
    "3.4.6":       ("303.65", "303.7", "81.73"),
    "3.4.6-flag":  ("104.95", "101.3", "0.27"),
    "3.4.11":      ("103.35", "102.65", "0.41"),
    "3.4.11-flag": ("102.9", "106.9", "0.555"),
    "3.5.2":       ("102.55", "101.9", "0.27"),
}
PROXIES = set(EXPECTED) - {"direct"}


class EvidenceTests(unittest.TestCase):
    def test_source_pins(self):
        versions = {arm.removesuffix("-flag") for arm in PROXIES}
        archives = {f"haproxy-{v}.tar.gz" for v in versions}
        records = list(BUILD.glob("*.tar.gz.sha256"))
        self.assertCountEqual([p.stem for p in records], archives)
        pins = (REFERENCE.parent / "scripts/sources.sha256").read_text().splitlines()
        self.assertCountEqual(pins, [p.read_text().strip() for p in records])
        self.assertCountEqual([line.split()[1] for line in pins], archives)

    def test_recorded_builds(self):
        tool = "haproxy-3.5.2/dev/sse-latency/sse-latency"
        hashes = (BUILD / "benchmark.sha256").read_text().splitlines()
        tools = {name: digest for digest, name in (line.split() for line in hashes)}
        for root in (MAIN, CLOSE):
            lines = (root / "commands.jsonl").read_text().splitlines()
            header, *commands = map(json.loads, lines)
            probe = root.parent / "sse_probe.py"
            self.assertEqual(header["probe_hash"], hashlib.sha256(probe.read_bytes()).hexdigest())
            self.assertEqual(header["tool_hash"], tools[tool])
            builds = [cmd for cmd in commands if "arm" in cmd]
            self.assertCountEqual([cmd["arm"] for cmd in builds], PROXIES)
            for cmd in builds:
                arm = cmd["arm"]
                version = arm.removesuffix("-flag")
                digest, name = (BUILD / f"binary-{version}.sha256").read_text().split()
                self.assertEqual(name, f"haproxy-{version}/haproxy")
                self.assertEqual(cmd["sha256"], digest, (root, arm))
                config = root / "config" / f"{arm}.cfg"
                self.assertEqual(cmd["config_sha256"], hashlib.sha256(config.read_bytes()).hexdigest())

    def test_only_port_and_flag_vary(self):
        base = (MAIN / "config/3.4.6.cfg").read_text()
        flag = "    option http-no-delay\n"
        self.assertNotIn("http-no-delay", base)
        for root in (MAIN, CLOSE):
            configs = list((root / "config").glob("*.cfg"))
            self.assertCountEqual([p.stem for p in configs], PROXIES)
            for path in configs:
                text = path.read_text()
                self.assertEqual(text.count(flag), int(path.stem.endswith("-flag")), path)
                normalised, count = re.subn(
                    r"(?m)^    bind 127\.0\.0\.1:\d+$", "    bind 127.0.0.1:18801", text
                )
                self.assertEqual(count, 1, path)
                self.assertEqual(normalised.replace(flag, ""), base, path)

    def summary(self, root):
        with (root / "summary.csv").open(newline="", encoding="utf-8") as file:
            rows = list(csv.DictReader(file))
        self.assertCountEqual([row["arm"] for row in rows], EXPECTED.keys())
        return {row["arm"]: row for row in rows}

    def check_stats(self, row, workload, metric, values):
        for stat in (min, median, max):
            key = f"{workload}_{stat.__name__}_{metric}_ms"
            self.assertEqual(stat(values), Decimal(row[key]), (row["arm"], key))

    def trace(self, root, arm, trial):
        path = root / "python" / f"{trial:02}_{arm}.txt"
        lines = path.read_text(encoding="utf-8").splitlines()
        ids, elapsed, intervals = zip(*(line.split() for line in lines[1:-1]), strict=True)
        self.assertEqual(list(map(int, ids)), list(range(1, 22)), path)
        self.assertEqual(intervals[0], "-")
        times = list(map(Decimal, elapsed))
        gaps = list(map(Decimal, intervals[1:]))
        for a, b, gap in zip(times[:-1], times[1:], gaps, strict=True):
            self.assertGreaterEqual(b, a, path)
            self.assertGreaterEqual(gap, 0, path)
            # Both timestamps and the interval were rounded independently.
            self.assertLessEqual(abs(b - a - gap), Decimal("0.1"), path)
        footer = re.findall(r"\d+\.\d+", lines[-1])
        self.assertEqual(list(map(Decimal, footer)), [times[0], times[-1], max(gaps)], path)
        return times, gaps

    def test_first_run_at_printed_precision(self):
        # Equal rounded reads do not establish packet boundaries or exact simultaneity.
        plain, gaps = self.trace(MAIN, "3.4.6", 1)
        flagged, _ = self.trace(MAIN, "3.4.6-flag", 1)
        self.assertEqual(list(map(str, plain[2:5])), ["514.0"] * 3)
        self.assertEqual(gaps[2:4], [0, 0])
        self.assertEqual(list(map(str, flagged[2:5])), ["309.5", "410.0", "509.4"])
        self.assertEqual([str(plain[-1]), str(flagged[-1])], ["2108.2", "2110.8"])

    def test_numbered_streams(self):
        for index, root in enumerate((MAIN, CLOSE)):
            log = (root / "python/source.log").read_text(encoding="utf-8")
            self.assertEqual(log.count('"GET /events HTTP/1.1" 200'), 60)
            self.assertEqual(log.count("ConnectionResetError:"), (50, 0)[index])
            self.assertEqual(len(list((root / "python").glob("*.txt"))), 60)
            for arm, row in self.summary(root).items():
                with self.subTest(root=root, arm=arm):
                    runs = [self.trace(root, arm, i) for i in range(1, 11)]
                    if root == MAIN:
                        grouped = sum(times[4] - times[2] < 1 for times, _ in runs)
                        self.assertEqual(grouped, 10 if arm == "3.4.6" else 0)
                    longest = [max(gaps) for _, gaps in runs]
                    self.assertEqual(median(longest), Decimal(EXPECTED[arm][index]))
                    self.check_stats(row, "python", "max_gap", longest)
                    self.check_stats(row, "python", "first", [t[0] for t, _ in runs])
                    self.check_stats(row, "python", "last", [t[-1] for t, _ in runs])
                    for _, gaps in runs:
                        self.assertEqual(sum(g < 1 for g in gaps), 13 if arm == "3.4.6" else 0)

    def test_chat_batches(self):
        # Each batch reports p95 for 5 × (200 − 1) updates after the first.
        self.assertEqual(len(list((MAIN / "native").glob("*.txt"))), 60)
        requests = updates = 0
        for arm, row in self.summary(MAIN).items():
            delays = []
            for i in range(1, 11):
                path = MAIN / "native" / f"{i:02}_{arm}.txt"
                text = path.read_text(encoding="utf-8")
                self.assertIn("concurrency=5, tokens=200, think=0ms, delay=5ms", text)
                self.assertIn("5 requests, 5 ok, 0 failed, 1000 tokens", text)
                pairs = re.findall(r"^gw +([0-9]+): ok .*?tokens=(\d+)", text, re.M)
                self.assertCountEqual(pairs, [(str(j), "200") for j in range(5)], path)
                requests += len(pairs)
                updates += sum(int(n) for _, n in pairs)
                pattern = r"^emit->recv \(tokens\) +n=995 .*? p95=([\d.]+)ms"
                (p95,) = re.findall(pattern, text, re.M)
                delays.append(Decimal(p95))
            self.assertEqual(median(delays), Decimal(EXPECTED[arm][2]), arm)
            self.check_stats(row, "native", "delivery_p95", delays)
        self.assertEqual((requests, updates), (300, 60_000))
