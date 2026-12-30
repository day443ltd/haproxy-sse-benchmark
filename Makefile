SHELL := /bin/bash
.NOTPARALLEL:
.PHONY: help verify build smoke reproduce

help:
	@echo "make verify      Recompute the recorded results offline"
	@echo "make build       Fetch, verify and compile pinned HAProxy releases"
	@echo "make smoke       Build and run one round of each workload"
	@echo "make reproduce   Build and run all rounds including the close check"

verify:
	python3 -I -B scripts/verify.py

build:
	bash scripts/build.sh

smoke: verify build
	python3 -I -B scripts/reproduce.py --rounds 1

reproduce: verify build
	python3 -I -B scripts/reproduce.py --rounds 10
