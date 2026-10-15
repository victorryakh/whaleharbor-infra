FROM docker.io/nousresearch/hermes-agent:v0.22.2

RUN hermes plugins install crawl4ai


USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends ripgrep yq jq glab gh \
    && rm -rf /var/lib/apt/lists/*

# Bake in the optional ddgs Python package (DuckDuckGo search backend).
# Mirrors the install strategy used by `hermes setup` (uv pip install),
# which sets VIRTUAL_ENV to the runtime venv root before invoking uv.
# ENV VIRTUAL_ENV=/opt/hermes/.venv
# ENV PATH="/opt/hermes/.venv/bin:${PATH}"
# RUN uv pip install -U ddgs --quiet

# IMPORTANT: do NOT set `USER hermes` here.
# The base image intentionally starts as root so the s6-overlay stage2 hook
# (/opt/hermes/docker/stage2-hook.sh -> /etc/cont-init.d/01-hermes-setup) can
# run root-only bootstrap before services start:
#   * usermod/groupmod the `hermes` user to HERMES_UID/HERMES_GID (or PUID/PGID)
#   * targeted chown of $HERMES_HOME (/opt/data) to that UID
#   * seed config/.env/API_SERVER_KEY
# With `USER hermes` the hook runs as uid 10000 instead of 0, `usermod -u`
# fails ("user hermes is currently used by process 1", exit 8), the remap and
# chown never happen, and every service (dropped via s6-setuidgid to uid 10000)
# hits EACCES against a bind mount owned by the host UID -> restart loop.
# Pass the UID via env instead: HERMES_UID/HERMES_GID, or PUID/PGID.
USER root
