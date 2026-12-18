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
flock -w 120 9 || { echo "Deploy già in corso." >&2; exit 1; }

compose=(sudo -n docker compose -f docker-compose.yml -f compose.public.yml)
image=woo-rag-api:issue7
candidate=woo-rag-api:demo-candidate
plugin=/var/www/html/wp-content/plugins/woo-rag-assistant
stage=/var/www/html/wp-content/.trama-deploy-"$commit"
build_dir="$(mktemp -d)"
api_changed=false
plugin_staged=false
completed=false

cleanup() {
    local status=$? rollback_failed=false
    trap - EXIT
    set +e
    if [[ "$completed" == false && "$api_changed" == true ]]; then
        echo "Deploy incompleto. Ripristino del plugin e dell’API precedenti." >&2
        if [[ "$plugin_staged" == true ]]; then
            "${compose[@]}" exec -u root -T wordpress sh -ec '
                if [ -d "$2/previous" ]; then
                    if [ -e "$1" ]; then mv "$1" "$2/failed"; fi
                    mv "$2/previous" "$1"
                fi
            ' sh "$plugin" "$stage" || { echo "Ripristino plugin fallito." >&2; rollback_failed=true; }
        fi
        if ! sudo -n docker image tag "$previous" "$image" ||
            ! "${compose[@]}" up -d --no-deps --wait --wait-timeout 60 chatbot-api; then
            echo "Ripristino API fallito." >&2
            rollback_failed=true
        fi
    fi
    if [[ "$plugin_staged" == true && "$rollback_failed" == false ]]; then
        "${compose[@]}" exec -u root -T wordpress rm -rf -- "$stage"
    fi
    rm -rf -- "$build_dir"
    exit "$status"
}
trap cleanup EXIT

git -C "$build_dir" init -q
git -C "$build_dir" fetch -q --depth=1 \
    https://github.com/emilianogastaldo/woo-rag-assistant.git refs/heads/main
if [[ "$(git -C "$build_dir" rev-parse FETCH_HEAD)" != "$commit" ]]; then
    echo "Lo SHA richiesto deve corrispondere al commit attuale di main." >&2
    exit 2
fi
if [[ -f private/deployed-demo-sha && "$(cat private/deployed-demo-sha)" == "$commit" ]]; then
    echo "Questo commit è già pubblicato."
    exit 0
fi
git -C "$build_dir" archive "$commit" chatbot wordpress widget scripts/build_wordpress_plugin.py |
    tar -xf - -C "$build_dir"
python3 "$build_dir/scripts/build_wordpress_plugin.py"
python3 -m zipfile -e "$build_dir/dist/woo-rag-assistant.zip" "$build_dir/plugin"

live_id="$("${compose[@]}" ps -q chatbot-api)"
previous="$(sudo -n docker inspect --format '{{.Image}}' "$live_id")"
sudo -n docker build --tag "$candidate" --label "org.opencontainers.image.revision=$commit" \
    "$build_dir/chatbot"

"${compose[@]}" exec -u root -T wordpress mkdir -m 700 -- "$stage"
plugin_staged=true
tar -C "$build_dir/plugin" -cf - woo-rag-assistant |
    "${compose[@]}" exec -u root -T wordpress sh -ec '
        tar -xf - -C "$1"
        php -l "$1/woo-rag-assistant/woo-rag-auth.php"
        php -l "$1/woo-rag-assistant/woo-rag-admin.php"
        chown -R www-data:www-data "$1/woo-rag-assistant"
    ' sh "$stage"

api_changed=true
sudo -n docker image tag "$candidate" "$image"
"${compose[@]}" up -d --no-deps --wait --wait-timeout 60 chatbot-api

"${compose[@]}" exec -u root -T wordpress sh -ec '
    test -d "$1"
    mv "$1" "$2/previous"
    mv "$2/woo-rag-assistant" "$1"
' sh "$plugin" "$stage"

# Exercise the installed bridge against the live API without generating a chat turn.
"${compose[@]}" exec -T wordpress php <<'PHP'
<?php
require '/var/www/html/wp-load.php';
$config = rest_do_request('/woo-rag/v1/session/config');
$history = rest_do_request('/woo-rag/v1/chat/' . str_repeat('a', 43));
$asset = '/var/www/html/wp-content/plugins/woo-rag-assistant/widget/chat.js';
if ($config->get_status() !== 200 || empty($config->get_data()['wordpress'])
    || $history->get_status() !== 401
    || ($history->get_data()['detail'] ?? '') !== 'Sessione non valida'
    || !is_readable($asset)) {
    fwrite(STDERR, "Verifica del plugin o del backend fallita.\n");
    exit(1);
}
PHP

printf '%s\n' "$commit" > private/deployed-demo-sha.next
mv private/deployed-demo-sha.next private/deployed-demo-sha
completed=true
echo "FastAPI e plugin WordPress pronti. Commit pubblicato: $commit"
