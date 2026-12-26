FROM docker.io/nousresearch/hermes-agent:v0.22.2@sha256:36099926da316742423544e055d4734777105ffe6341873af5459b957d0c2919

RUN hermes plugins install crawl4ai

# Mnemosyne memory provider — pip install of the python package.
# Plugin state (wrapper.json, skill override) lives on $HERMES_HOME/plugins/
# and is created at runtime by entrypoint.sh, not here, because the
# ./hermes/hermes:/opt/data bind-mount would shadow it on container start.
# Pinned audit-verified stable pair per Mnemosyne docs:
#   https://github.com/mnemosyne-oss/mnemosyne/blob/main/docs/hermes-integration.md#setup
RUN /opt/hermes/.venv/bin/python -m ensurepip --upgrade
RUN /opt/hermes/.venv/bin/python -m pip install --no-cache-dir \
    "mnemosyne-memory[embeddings]" \
    "mnemosyne-hermes"
USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends ripgrep yq jq glab gh \
    && rm -rf /var/lib/apt/lists/*
