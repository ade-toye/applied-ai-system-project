#!/usr/bin/env bash
# Always runs the Streamlit app using THIS project's own venv, regardless of
# whatever venv (if any) happens to be active in your current shell. This
# sidesteps the entire class of "wrong venv is active" errors (missing
# dotenv, stale cached classes, missing google-genai, etc.) by never relying
# on `source .venv/bin/activate` having actually pointed at the right place.
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
    echo "No .venv found — creating one..."
    python3 -m venv .venv
fi

echo "Installing/syncing dependencies into this project's own .venv..."
./.venv/bin/pip install -q -r requirements.txt

echo "Starting Streamlit using .venv/bin/streamlit directly..."
exec ./.venv/bin/streamlit run app.py "$@"
