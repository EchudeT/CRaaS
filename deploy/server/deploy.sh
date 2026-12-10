#!/usr/bin/env bash
set -euo pipefail

server_dir=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$server_dir/../.." && pwd)
cd "$root"
case "$#" in
  0) source_dist='' ;;
  2) [[ $1 == --dist ]] || { echo "Usage: $0 [--dist DIRECTORY]" >&2; exit 2; }
     source_dist=$(cd "$2" && pwd) ;;
  *) echo "Usage: $0 [--dist DIRECTORY]" >&2; exit 2 ;;
esac

CRAAS_RUNTIME_DIR=$(cd "${CRAAS_RUNTIME_DIR:-$root}" && pwd)
export CRAAS_RUNTIME_DIR
compose=(docker compose -p "${COMPOSE_PROJECT_NAME:-gjh-craas}" -f "$server_dir/compose.yaml")
for file in llm.local.json reviewer.htpasswd; do
  [[ -s "$CRAAS_RUNTIME_DIR/private/$file" ]] || {
    echo "缺少 $CRAAS_RUNTIME_DIR/private/$file，请先按服务器部署说明配置。" >&2
    exit 1
  }
done
[[ -d "$CRAAS_RUNTIME_DIR/data" ]] || install -d -m 700 "$CRAAS_RUNTIME_DIR/data"
"${compose[@]}" config -q

if [[ -z "$source_dist" ]]; then
  source_dist=$(mktemp -d)
  trap 'rm -rf -- "$source_dist"' EXIT
  docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp \
    -v "$root/frontend:/src:ro" -v "$source_dist:/out" node:22-alpine \
    sh -ec 'mkdir /tmp/app && cd /tmp/app
      cp /src/package*.json ./
      npm ci --no-audit --no-fund
      cp -R /src/src /src/public /src/index.html /src/*.config.* /src/tsconfig.json .
      npm run build -- --outDir /out'
fi
[[ -s "$source_dist/index.html" && -d "$source_dist/assets" ]] || {
  echo "前端构建目录缺少 index.html 或 assets：$source_dist" >&2
  exit 1
}

"${compose[@]}" build backend
dist="$root/frontend/dist"
mkdir -p "$dist"
if [[ ! "$source_dist" -ef "$dist" ]]; then
  rsync -rc --chmod=D755,F644 --exclude=/index.html "$source_dist/" "$dist/"
  rsync -c --chmod=F644 "$source_dist/index.html" "$dist/index.html"
fi
"${compose[@]}" up -d --no-build --force-recreate --wait
"${compose[@]}" ps
