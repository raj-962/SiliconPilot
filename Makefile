PY ?= python3
CONFIG ?= config/default.yaml

.PHONY: help install test verify lint extract analyze slim list dry-run run-one run-all run-stretch clean

help:
	@echo "make install      install Python requirements"
	@echo "make test         run the unit tests"
	@echo "make verify       simulate the RTL testbench (the verification gate)"
	@echo "make lint         Verilator lint (needs verilator on the host; OpenLane runs the same check)"
	@echo "make extract      parse finished runs into metrics.json files and results/processed/results.csv"
	@echo "make analyze     Phase 3: feasibility, Pareto front, ranking and plots from results.csv"
	@echo "make slim         preview disk space freed by trimming finished runs; add YES=1 to delete"
	@echo "make list         show the experiment matrix for CONFIG=$(CONFIG)"
	@echo "make dry-run      build experiment folders + run the gate, skip OpenLane (first 2 runs)"
	@echo "make run-one      ONE full RTL-to-GDSII run (CLOCK=10 UTIL=40 ASPECT=1.0)"
	@echo "make run-all      run the whole matrix"
	@echo "make run-stretch  run the matrix plus the stretch clock periods"
	@echo "make clean        remove experiment folders and generated index (keeps source)"

install:
	$(PY) -m pip install -r requirements.txt

test:
	$(PY) -m pytest -q

verify:
	mkdir -p build
	iverilog -g2012 -o build/sim.vvp designs/calculator/rtl/*.v designs/calculator/tb/tb_calculator_top.v
	cd build && vvp sim.vvp | tail -5

lint:
	mkdir -p build
	verilator --lint-only -Wall -Wno-fatal --top-module calculator_top designs/calculator/rtl/*.v > build/lint.log 2>&1 || true
	@echo "lint errors: $$(grep -c '^%Error' build/lint.log)   warnings: $$(grep -c '^%Warning' build/lint.log)   (log: build/lint.log)"
	@test $$(grep -c '^%Error' build/lint.log) -eq 0

extract:
	$(PY) scripts/extract_results.py

analyze:
	$(PY) scripts/analyze_results.py --config $(CONFIG)

slim:
	$(PY) scripts/slim_runs.py $(if $(YES),--yes)

list:
	$(PY) scripts/run_experiment.py --config $(CONFIG) --list

dry-run:
	$(PY) scripts/run_experiment.py --config $(CONFIG) --dry-run --limit 2

CLOCK  ?= 10
UTIL   ?= 40
ASPECT ?= 1.0
run-one:
	$(PY) scripts/run_experiment.py --config $(CONFIG) --clock $(CLOCK) --utilization $(UTIL) --aspect-ratio $(ASPECT)

run-all:
	$(PY) scripts/run_experiment.py --config $(CONFIG)

run-stretch:
	$(PY) scripts/run_experiment.py --config $(CONFIG) --stretch

clean:
	find openlane/runs -mindepth 1 -maxdepth 1 ! -name .gitkeep -exec rm -rf {} +
	rm -rf build results/processed/run_index.csv .pytest_cache
