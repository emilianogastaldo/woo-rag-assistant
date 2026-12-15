#!/usr/bin/env bash
set -euo pipefail

commit=${SSH_ORIGINAL_COMMAND:-}
if [[ ! "$commit" =~ ^[0-9a-f]{40}$ ]]; then
    echo "Il comando di deploy richiede lo SHA di un commit." >&2
    exit 2
fi

app_dir=/home/ubuntu/trama
cd "$app_dir"
exec 9>private/deploy-api.lock
flock -n 9 || { echo "Deploy già in corso." >&2; exit 1; }

build_dir="$(mktemp -d)"
trap 'rm -rf -- "$build_dir"' EXIT
git -C "$build_dir" init -q
git -C "$build_dir" fetch -q --depth=1 \
    https://github.com/emilianogastaldo/woo-rag-assistant.git refs/heads/main
if [[ "$(git -C "$build_dir" rev-parse FETCH_HEAD)" != "$commit" ]]; then
    echo "Lo SHA richiesto deve corrispondere al commit attuale di main." >&2
    exit 2
fi
git -C "$build_dir" archive "$commit" chatbot | tar -xf - -C "$build_dir"

compose=(sudo -n docker compose -f docker-compose.yml -f compose.public.yml)
image=woo-rag-api:issue7
candidate=woo-rag-api:demo-candidate
live_id="$("${compose[@]}" ps -q chatbot-api)"
previous="$(sudo -n docker inspect --format '{{.Image}}' "$live_id")"

sudo -n docker build --tag "$candidate" --label "org.opencontainers.image.revision=$commit" \
    "$build_dir/chatbot"
sudo -n docker image tag "$candidate" "$image"

if ! "${compose[@]}" up -d --no-deps --wait --wait-timeout 60 chatbot-api; then
    echo "La nuova API non è pronta. Ripristino dell’immagine precedente." >&2
    sudo -n docker image tag "$previous" "$image"
    "${compose[@]}" up -d --no-deps --wait --wait-timeout 60 chatbot-api
    exit 1
fi

echo "API pronta. Commit pubblicato: $commit"
