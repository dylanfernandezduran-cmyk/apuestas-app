#!/usr/bin/env bash
# Alerta de NRNM: aviso al celular (ntfy) + issue en GitHub con la etiqueta «alerta» (GitHub te manda correo).
# Uso: scripts/alerta.sh "Título" "Detalle"   (necesita GH_TOKEN, REPO; NTFY_TOPIC opcional). Nunca hace fallar al que la llama.
T="${1:-Alerta NRNM}"; B="${2:-}"
RUN="${GITHUB_SERVER_URL:-https://github.com}/${REPO:-$GITHUB_REPOSITORY}/actions/runs/${GITHUB_RUN_ID:-}"
echo "::error::$T — $B"
if [ -n "${NTFY_TOPIC:-}" ]; then
  curl -s -m 20 -H "Title: $T" -H "Priority: high" -d "$B $RUN" "https://ntfy.sh/$NTFY_TOPIC" >/dev/null || true
fi
if [ -n "${GH_TOKEN:-}" ]; then
  R="${REPO:-$GITHUB_REPOSITORY}"
  gh label create alerta -R "$R" --color B60205 --description "Fallo de almacenamiento o actualización de NRNM" >/dev/null 2>&1 || true
  n=$(gh issue list -R "$R" --label alerta --state open --search "$T in:title" --json number --jq '.[0].number' 2>/dev/null || true)
  if [ -n "$n" ]; then gh issue comment "$n" -R "$R" --body "$(date -u +%FT%TZ) — $B
$RUN" >/dev/null 2>&1 || true
  else gh issue create -R "$R" --label alerta --title "$T" --body "$B

Corrida: $RUN

Este issue lo abrió el workflow automáticamente. Ciérralo cuando se resuelva." >/dev/null 2>&1 || true; fi
fi
exit 0
