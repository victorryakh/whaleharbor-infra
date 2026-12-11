#!/usr/bin/env bash
# Validate Compose projects and standalone modules via `docker compose config --quiet`.
# Used by pre-commit hook and can be invoked manually.
set -euo pipefail

if ! command -v docker >/dev/null 2>&1; then
    echo "docker not found in PATH" >&2
    exit 1
fi

if ! docker compose version >/dev/null 2>&1; then
    echo "docker compose v2 not available (install 'docker-compose-plugin')" >&2
    exit 1
fi

fail=0
while IFS= read -r -d '' file; do
    # The tenant root validates Immich with its original project directory and .env.
    if [[ "$file" == ./g580/aiesecmoscow/immich.compose.yml ]]; then
        continue
    fi
    dir=$(dirname "$file")
    name=$(basename "$file")
    if ! (cd "$dir" && docker compose -f "$name" config --quiet); then
        echo "FAIL: $file" >&2
        fail=1
    fi
done < <(find . \( -name 'compose.yml' -o -name '*.compose.yml' \) \
            -not -path './.git/*' -not -path './lighthouse/_common/*' \
            -print0)

if [ "$fail" -ne 0 ]; then
    echo "compose validation failed" >&2
    exit 1
fi

echo "all compose files validated"
