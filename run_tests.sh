#!/usr/bin/env bash
# One command for CI and for local runs:  ./run_tests.sh
#
#   - starts a fresh stub (unless BASE_URL points at an API that is already running)
#   - waits until it answers (polling, not a fixed sleep)
#   - runs the suite RUNS times (default 1), each in a new random order
#   - writes a JUnit XML report per run to reports/ and prints a metrics summary
#   - exits non-zero if any run failed
#
# Examples:
#   ./run_tests.sh                                   # one run against a fresh stub
#   RUNS=3 ./run_tests.sh                            # three runs: flaky-test check
#   BASE_URL=https://real-api/graphql ./run_tests.sh # run against another implementation
set -u
cd "$(dirname "$0")"

RUNS="${RUNS:-1}"
PYTHON="${PYTHON:-python3}"
[ -x .venv/bin/python ] && PYTHON=.venv/bin/python
# A random free port per run (or STUB_PORT), so two runs on one machine never share a stub
PORT="${STUB_PORT:-$("$PYTHON" -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')}"

STUB_PID=""
stop_stub() { [ -n "$STUB_PID" ] && kill "$STUB_PID" 2>/dev/null && wait "$STUB_PID" 2>/dev/null; }
trap stop_stub EXIT   # the stub is stopped even if the script fails or is interrupted

if [ -z "${BASE_URL:-}" ]; then
    export BASE_URL="http://127.0.0.1:${PORT}/graphql"
    # Refuse to run if something already listens on the port: the tests would hit that
    # old server (with leftover data) instead of a fresh stub.
    if "$PYTHON" -c "import socket,sys; sys.exit(socket.socket().connect_ex(('127.0.0.1', $PORT)) != 0)"; then
        echo "Port $PORT is already in use. Stop that process or set STUB_PORT to a free port."; exit 3
    fi
    "$PYTHON" -m uvicorn stub.server:app --port "$PORT" --log-level warning &
    STUB_PID=$!
    # Poll until the stub answers, give up after 15 s
    "$PYTHON" - "$BASE_URL" <<'PY' || { echo "Stub did not start on $BASE_URL"; exit 3; }
import sys, time, httpx
deadline = time.monotonic() + 15
while time.monotonic() < deadline:
    try:
        httpx.post(sys.argv[1], json={"query": "{ __typename }"}, timeout=1)
        sys.exit(0)
    except httpx.TransportError:
        time.sleep(0.1)   # polling interval while waiting for startup, not a wait inside a test
sys.exit(1)
PY
    # The server that answered must be OUR stub, not another run's server on the same port
    if command -v lsof >/dev/null; then
        lsof -a -p "$STUB_PID" -iTCP:"$PORT" -sTCP:LISTEN -t >/dev/null \
            || { echo "Port $PORT answered, but not from this run's stub"; exit 3; }
    else
        kill -0 "$STUB_PID" 2>/dev/null || { echo "Stub exited during start-up"; exit 3; }
    fi
fi
echo "Testing $BASE_URL ($RUNS run(s))"

mkdir -p reports
rm -f reports/junit-run*.xml
final_exit=0
for run in $(seq 1 "$RUNS"); do
    echo "=== run $run of $RUNS ==="
    "$PYTHON" -m pytest -p randomly --durations=5 --junitxml="reports/junit-run${run}.xml"
    code=$?                                   # save pytest's code before another command replaces it
    [ "$code" -ne 0 ] && final_exit=$code
done
cp "reports/junit-run${RUNS}.xml" reports/junit.xml 2>/dev/null

"$PYTHON" tools/summarize.py reports/junit-run*.xml | tee reports/summary.md
exit "$final_exit"
