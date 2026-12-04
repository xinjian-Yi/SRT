# Self-Regression-Test (SRT)

SRT uses persistent regression tests to check proposed updates to evolving agent skills. When a candidate fails a test, the controller can request bounded repair or reject the update.

- [Implementation and experiment instructions](SRT/README.md)
- [Benchmark data sources and setup](SRT_benchmarks/README.md)

To run the unit tests and the offline pipeline test from a fresh checkout:

```sh
cd SRT
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m pytest -q
```

The tests use synthetic fixtures and run without API keys or benchmark downloads.
