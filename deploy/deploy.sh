#!/usr/bin/env bash
# Puts a version of MyHug on this server: pulls its images, starts it, waits until it is healthy, and goes back to the
# previous version when it is not.   Usage: ./deploy.sh 1.2.3
set -euo pipefail
cd "$(dirname "$0")"

version="${1:?usage: ./deploy.sh <version>, for example 1.2.3}"
if ! [[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+(-rc\.[0-9]+)?$ ]]; then
  echo "not a version: $version" >&2
  exit 2
fi
[[ -f .env ]] || { echo ".env is missing: copy .env.example and fill it in" >&2; exit 2; }

# DEPLOY_MODE in .env: `caddy` (default, HTTPS by Let's Encrypt, ports 80/443) or `cloudflare` (a Cloudflare Tunnel, no port).
mode="$(sed -n 's/^DEPLOY_MODE=//p' .env | tail -n1 | tr -d '"'"'"' ')"
files=(-f docker-compose.yaml)
case "${mode:-caddy}" in
  caddy) ;;
  cloudflare) files+=(-f docker-compose.cloudflare.yaml) ;;
  *) echo "DEPLOY_MODE is caddy or cloudflare, not $mode" >&2; exit 2 ;;
esac
dc() { docker compose "${files[@]}" --env-file .env --env-file .version.env "$@"; }
previous="$(sed -n 's/^APP_VERSION=//p' .version.env 2>/dev/null || true)"

use() { echo "APP_VERSION=$1" > .version.env; }

# Healthy: the services that answer the people have their health check green.
wait_healthy() {
  local deadline=$((SECONDS + 300)) service id state
  for service in backend frontend keycloak; do
    while :; do
      id="$(dc ps -q "$service")"
      state="$([[ -n $id ]] && docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$id" || echo missing)"
      [[ $state == healthy || $state == running ]] && break
      if (( SECONDS > deadline )); then echo "$service is $state" >&2; return 1; fi
      sleep 5
    done
  done
}

use "$version"
echo "==> pulling $version"
dc pull
echo "==> starting $version"
if dc up -d --remove-orphans && wait_healthy; then
  echo "==> $version is running"
  docker image prune -f >/dev/null
  exit 0
fi

echo "==> $version did not start" >&2
dc logs --tail=50 backend migrate >&2 || true
if [[ -n $previous && $previous != "$version" ]]; then
  echo "==> back to $previous" >&2
  use "$previous"
  dc up -d --remove-orphans
else
  rm -f .version.env
fi
exit 1
