#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")"
test -f .env || { echo 'Copy .env.example to .env and set the shared INTERNAL_API_KEY.' >&2; exit 1; }
if grep -q 'replace-with-a-long-random-key' .env; then echo 'Set INTERNAL_API_KEY in .env.' >&2; exit 1; fi
module=transport
file=compose.yaml
gpu=false
nobuild=false
for arg in "$@"; do
  case "$arg" in
    --host-ollama) test "$module" = agent || exit 1; file=compose.host-ollama.yaml ;;
    --gpu) test "$module" = agent || exit 1; gpu=true ;;
    --no-build) nobuild=true ;;
    *) echo "Unknown option: $arg" >&2; exit 1 ;;
  esac
done
docker info >/dev/null
if "$nobuild"; then
  docker image inspect "abzac-$module:1.0.0" >/dev/null
else
  docker build -t "abzac-$module:1.0.0" .
fi
if "$gpu"; then
  test "$file" = compose.yaml || { echo 'GPU option requires container Ollama.' >&2; exit 1; }
  docker compose --env-file .env -f "$file" -f compose.gpu.yaml up -d --no-build
else
  docker compose --env-file .env -f "$file" up -d --no-build
fi
