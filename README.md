# Three events at once

**A small HAProxy benchmark for Server-Sent Events (SSE).** A Python loop flushed one event every 100 ms. Through HAProxy 3.4.6, the client read events 3, 4 and 5 at **514.0 ms**. Change one setting and the readings were 309.5, 410.0 and 509.4 ms. Both responses finished in about 2.1 seconds.

[First trace](reference/results/python/01_3.4.6.txt) · [Same build with the flag](reference/results/python/01_3.4.6-flag.txt) · [Configs](reference/results/config/) · [All results](reference/results/summary.csv) · [Method](METHOD.md)

![Client arrival times for events 1–8 and the median longest gap over ten runs for each route](reference/HAProxy-SSE-Results.png)

## Try it

To **check the published numbers offline**, download the repository, open its root directory and run the following with Python 3.10 or later. No third-party Python packages are required.

```sh
python3 -I -B scripts/verify.py
```

The verifier checks the reference file hashes, recreates eight CSVs from the logs in a temporary directory and compares them byte for byte. Three independent tests then check the individual readings, both numbered workloads and the chat benchmark summaries. With GNU Make installed, `make verify` does the same thing.

To **repeat the experiment** use an isolated Linux machine with glibc. On Debian 13, install the prerequisites if needed.

```sh
sudo apt-get update
sudo apt-get install -y build-essential python3 curl ca-certificates tar gzip coreutils
```

Run the lab as an ordinary user. The first run downloads and builds three pinned upstream releases. Each source archive is checked against [its recorded SHA-256](scripts/sources.sha256) before extraction. The client, server and proxies use the same host. No GPU, model, container runtime or API key is required.

```sh
make reproduce
```

For a single round to check your setup, use `make smoke`. Builds default to four compiler jobs. Set `JOBS=2` for a smaller machine. Only the first build needs network access. Use a fresh checkout to rebuild from scratch.

Keep TCP ports 18765, 18766 and 18801–18805 free on 127.0.0.1. Run one copy at a time. The historical builds are for this local test only. All listeners bind to loopback. The harness stops them when it finishes.

Each run prints a comparison and saves its own logs under `runs/<timestamp>-<id>/`. Open `main/summary.csv` there and compare it with [the recorded summary](reference/results/summary.csv). Scheduling, kernel and machine load affect timings. The live test checks that all streams completed and that the tested configs match the reference. It does not require the same latency on your host.

## What changed

In this run, explicit `option http-no-delay` made a large difference on 3.4.6. Both 3.4.11 and 3.5.2 already delivered the small events regularly without it. Check the full patch number and the response Content-Type before changing a gateway.

| Route | First event | Last event | Longest gap | Chat delivery p95 |
| --- | ---: | ---: | ---: | ---: |
| Direct | 104.5 ms | 2104.8 ms | 102.65 ms | 0.09 ms |
| 3.4.6 | 208.55 ms | 2106.2 ms | 303.65 ms | 81.73 ms |
| 3.4.6 + flag | 104.45 ms | 2104.3 ms | 104.95 ms | 0.27 ms |
| 3.4.11 | 104.25 ms | 2104.5 ms | 103.35 ms | 0.41 ms |
| 3.4.11 + flag | 104.8 ms | 2104.85 ms | 102.90 ms | 0.555 ms |
| 3.5.2 | 105.25 ms | 2104.9 ms | 102.55 ms | 0.27 ms |

The first three columns are medians over ten streams per route. The longest gap includes the intended 100 ms spacing. The final column comes from another workload, the median of ten per-batch p95 delays from emission to receipt, excluding the first content update. The raw tool logs report batch percentiles. No pooled p95 was calculated.

The [3.5 release article](https://www.haproxy.com/blog/announcing-haproxy-3-5) describes automatic low-latency forwarding for SSE. The [3.4.7 announcement](https://www.mail-archive.com/haproxy@formilux.org/msg47598.html) documents the backport, and the [3.4 changelog](https://www.haproxy.org/download/3.4/src/CHANGELOG) records support for trailing parameters in 3.4.8. The benchmark covers releases on either side of these changes.

## Follow the evidence

- [Numbered SSE](reference/sse_probe.py) · [runner](reference/run.py) · [all 1,260 reads](reference/results/events.csv) · [per-stream summaries](reference/results/numbered.csv)
- [HAProxy logs](reference/results/proxy/) · [commands and run order](reference/results/commands.jsonl) · [compiler and version records](reference/build/)
- [Chat benchmark output](reference/results/native/) · [300 request summaries](reference/results/native-requests.csv) · [60 batch summaries](reference/results/native-batches.csv)
- [Connection close control](reference/close-check/results/summary.csv) · [probe changes](reference/close-check/probe-changes.diff) · [independent tests](tests/test_evidence.py)

All requests were synthetic and travelled over local HTTP/1.1. These numbers describe client reads on one host. A browser, a real LLM and a production network would add their own timing effects. See [the methodology](METHOD.md) for details, including the connection resets in the original server log.

This is an independent experiment. HAProxy and the upstream sse-latency tool come from the [HAProxy project](https://www.haproxy.org/). A coding agent built the binaries, executed the tests and prepared the captured results on 30 December 2026.
