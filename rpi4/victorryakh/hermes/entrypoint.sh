#!/usr/bin/env sh

# Loads secrets from env file so they're not baked into the Docker image.
# Also performs one-time plugin initialisation that cannot live in the
# Dockerfile because bind-mount ./hermes/data:/opt/data shadows any files
# baked under $HERMES_HOME at build time.
set -e
(
    set -a
    . /opt/data/.env
    set +a

    # GitHub CLI — optional. Empty token or URI → skip.
    if [ -n "$GITHUB_URI" ] && [ -n "$GITHUB_ACCESS_TOKEN" ]; then
        printf '%s' "$GITHUB_ACCESS_TOKEN" \
            | gh auth login --hostname "$GITHUB_URI" --with-token \
            || echo "[entrypoint] gh auth login failed (token invalid?) — continuing"
    fi

    # GitLab CLI — optional, symmetric.
    if [ -n "$GITLAB_URI" ] && [ -n "$GITLAB_TOKEN" ]; then
        printf '%s' "$GITLAB_TOKEN" \
            | glab auth login -h "$GITLAB_URI" --stdin \
            || echo "[entrypoint] glab auth login failed — continuing"
    fi

    # Mnemosyne memory provider — register plugin on first start of a fresh
    # $HERMES_HOME. Idempotent: skip when the wrapper.json marker exists.
    # Failure is logged but non-fatal (degraded mode = built-in memory).
    #
    # Why runtime, not Dockerfile: mnemosyne-hermes install writes
    #   $HERMES_HOME/plugins/mnemosyne/mnemosyne-wrapper.json
    #   $HERMES_HOME/skills/memory/mnemosyne-memory-override/{SKILL.md,.sha256}
    # which all live on the bind-mounted volume `./hermes/data:/opt/data`,
    # and Docker bind-mounts shadow image content under the mount point.
    # The pip install (the python package itself) is baked into the image
    # by the Dockerfile, so this guard only handles per-home registration
    # and provider activation.
    HERMES_HOME="${HERMES_HOME:-/opt/data}"
    MNEMOSYNE_BIN="/opt/hermes/.venv/bin/mnemosyne-hermes"
    HERMES_BIN="/opt/hermes/.venv/bin/hermes"
    if [ -x "$MNEMOSYNE_BIN" ] \
       && [ ! -f "$HERMES_HOME/plugins/mnemosyne/mnemosyne-wrapper.json" ]; then
        echo "[entrypoint] installing mnemosyne plugin (one-time)"
        if "$MNEMOSYNE_BIN" install --mode symlink; then
            if "$HERMES_BIN" config set memory.provider mnemosyne; then
                echo "[entrypoint] memory.provider=mnemosyne activated"
            else
                echo "[entrypoint] failed to set memory.provider=mnemosyne"
            fi
        else
            echo "[entrypoint] mnemosyne install failed — built-in memory remains active"
        fi
    fi
)

exec /init /opt/hermes/docker/main-wrapper.sh "$@"
