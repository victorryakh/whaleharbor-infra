#!/usr/bin/env bash
# Validate tenant roots and standalone common configurations.
set -euo pipefail

mode=${1:---examples}
case "$mode" in
    --examples|--worktree) ;;
    *)
        echo "Usage: $0 [--examples|--worktree]" >&2
        exit 2
        ;;
esac

if ! command -v docker >/dev/null 2>&1 || ! docker compose version >/dev/null 2>&1; then
    echo "Docker Compose v2 is required" >&2
    exit 1
fi

cd "$(git rev-parse --show-toplevel)"
mapfile -d '' -t files < <(git ls-files -z -- ':(glob)*/*/compose.yml' \
    ':(exclude,glob).*/**' common/compose.yml ':(glob)common/*.compose.yml')

compose=(docker compose)
if [[ "$mode" == --examples ]]; then
    if [[ -n $(git ls-files -- '*.env') ]]; then
        echo "Working env files must not be tracked in Git" >&2
        exit 1
    fi
    snapshot=$(mktemp -d)
    trap 'rm -rf -- "$snapshot"' EXIT
    git checkout-index --all --prefix="$snapshot/"
    while IFS= read -r -d '' example; do
        # Only the validation snapshot gets dummy secrets; templates remain empty.
        sed -E 's/^([A-Z_]*(PASSWORD|TOKEN))=\s*$/\1=compose-validation-only/' \
            "$snapshot/$example" > "$snapshot/${example%.example}"
    done < <(git ls-files -z -- '*.env.example')
    cd "$snapshot"
    compose=(env -i "PATH=$PATH" "HOME=$HOME" "DOCKER_CONFIG=${DOCKER_CONFIG:-$HOME/.docker}" docker compose --profile '*')
fi

fail=0
for file in "${files[@]}"; do
    if ! (cd "${file%/*}" && "${compose[@]}" -f "${file##*/}" config --quiet); then
        echo "FAIL: $file" >&2
        fail=1
    fi
done

if [ "$fail" -ne 0 ]; then
    echo "compose validation failed" >&2
    exit 1
fi

echo "Validated ${#files[@]} Compose entry points"
