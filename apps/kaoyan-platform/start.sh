#!/bin/sh
set -eu
cd "$(dirname "$0")"
test -f books/catalog.json || { echo '缺少 SVG 资源包 books/catalog.json'; exit 1; }
if [ ! -e .env ]; then
  (umask 077; printf "STUDY_PASSWORD=%s\n" "$(openssl rand -hex 32)" > .env)
fi
docker compose up -d --build
