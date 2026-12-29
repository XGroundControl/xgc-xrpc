#!/usr/bin/env bash
# Run from the checkout root inside the selected XGC2 image.
set -euo pipefail
export GOTOOLCHAIN=local
case "${1:?expected an SDK or matrix check}" in
  matrix)
    python3 tools/check-matrix.py
    python3 -m unittest discover -s tools -p 'test_*.py' -v
    ;;
  python)
    python3 - <<'PY'
import sys
from importlib.metadata import version

assert sys.version_info[:2] == (3, 8), sys.version
for package, expected in (("aiohttp", "3.10.11"), ("httpx", "0.28.1"), ("httpcore", "1.0.9")):
    assert version(package) == expected, package
PY
    PYTHONPATH=python python3 -m unittest discover -s python/tests
    ;;
  go)
    cd go
    go version
    test -z "$(gofmt -l .)"
    go vet ./...
    go test ./... -timeout 300s
    CGO_ENABLED=1 go test -race ./... -timeout 600s
    ;;
  rust)
    cd rust
    rustc --version
    export CARGO_HOME="${RUNNER_TEMP:?}/cargo"
    cargo test --locked
    ;;
  node)
    node --version
    for sdk in node ts; do
      (cd "$sdk" && npm ci --no-audit --no-fund && npm test)
    done
    ;;
  *)
    echo "Unknown SDK check: $1" >&2
    exit 2
    ;;
esac
