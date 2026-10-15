#!/usr/bin/env sh

# Подгружает из env файла нужные секреты, чтобы не хранить их в образе при сборке Dockerfile
set -e
(
    set -a
    . /opt/data/.env
    echo "$GITLAB_TOKEN" | glab auth login -h "$GITLAB_URI" --stdin
    echo "$GITHUB_ACCESS_TOKEN" | gh auth login --hostname $GITHUB_URI --with-token 
    set +a
)

exec /init /opt/hermes/docker/main-wrapper.sh "$@"
