#!/usr/bin/env bash
# Alerta de NRNM: aviso al celular (ntfy) + issue en GitHub con la etiqueta «alerta» (GitHub te manda correo).
# Uso: scripts/alerta.sh "Título" "Detalle"   (necesita GH_TOKEN, REPO; NTFY_TOPIC opcional). Nunca hace fallar al que la llama.
T="${1:-Alerta NRNM}"; B="${2:-}"
RUN="${GITHUB_SERVER_URL:-https://github.com}/${REPO:-$GITHUB_REPOSITORY}/actions/runs/${GITHUB_RUN_ID:-}"
echo "::error::$T — $B"
if [ -n "${GH_TOKEN:-}" ]; then
  R="${REPO:-$GITHUB_REPOSITORY}"
  gh label create alerta -R "$R" --color B60205 --description "Fallo de almacenamiento o actualización de NRNM" >/dev/null 2>&1 || true
  n=$(gh issue list -R "$R" --label alerta --state open --search "$T in:title" --json number --jq '.[0].number' 2>/dev/null || true)
  if [ -n "$n" ]; then
    # el mismo problema en cada corrida no necesita un comentario cada 12 min (el #108 juntó 59): uno cada 6 h
    ult=$(gh issue view "$n" -R "$R" --json updatedAt --jq '.updatedAt' 2>/dev/null || true)
    case "$T" in Revisi*) ult="" ;; esac          # una revisión por modelo: cada mensaje es distinto
    if [ -n "$ult" ] && [ $(( $(date -u +%s) - $(date -u -d "$ult" +%s 2>/dev/null || echo 0) )) -lt 21600 ]; then echo "alerta repetida: ya está en #$n"; exit 0; fi
    gh issue comment "$n" -R "$R" --body "$(date -u +%FT%TZ) — $B
$RUN" >/dev/null 2>&1 || true
  else gh issue create -R "$R" --label alerta --title "$T" --body "$B

Corrida: $RUN

Este issue lo abrió el workflow automáticamente. Ciérralo cuando se resuelva." >/dev/null 2>&1 || true; fi
fi
if [ -n "${NTFY_TOPIC:-}" ]; then
  curl -s -m 20 -H "Title: $T" -H "Priority: high" -d "$B $RUN" "https://ntfy.sh/$NTFY_TOPIC" >/dev/null || true
fi
exit 0
