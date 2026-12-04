#!/usr/bin/env bash
# 20-round end-to-end run on Lifelong AgentBench x SkillRL (vanilla vs. srt), then the report.
#   bash scripts/smoke.sh            # real models (needs API keys)
#   bash scripts/smoke.sh mock       # offline backend, no keys
set -euo pipefail
cd "$(dirname "$0")/.."
BACKEND="${1:-litellm}"
python -m srt check --backend "$BACKEND"
python -m srt run --exp smoke --backend "$BACKEND" --out runs
