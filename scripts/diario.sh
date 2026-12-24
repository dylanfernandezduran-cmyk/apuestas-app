#!/usr/bin/env bash
# Tareas diarias de la base (una vez al día, la primera corrida que no encuentre el respaldo de hoy):
#   1) respaldo completo comprimido -> release «respaldos» (nrnm-AAAA-MM-DD.db.gz), se descarga de vuelta y se verifica
#      con integrity_check completo (= prueba real de restauración) y se podan los viejos (14 diarios + 1 por mes, 12 meses);
#   2) archivo histórico -> release «archivo» (archivo-AAAA-MM.db.gz, acumulativo) y compactación de cuotas viejas de casas
#      que no son Pinnacle. La compactación sólo corre si el respaldo de hoy Y el archivo se subieron y verificaron.
# Uso: scripts/diario.sh /tmp/state/history.db   (GH_TOKEN, REPO; ALMACEN_ALLOW = archivo de bajas permitidas)
set -euo pipefail
DB="$1"; R="${REPO:-$GITHUB_REPOSITORY}"; HOY=$(date -u +%F); W=$(mktemp -d)
alerta() { scripts/alerta.sh "$1" "$2"; }
rel() {  # crea el release si no existe (prerelease: no aparece como versión de la app)
  gh release view "$1" -R "$R" >/dev/null 2>&1 || gh release create "$1" -R "$R" --prerelease --target main --title "$2" --notes "$3" >/dev/null
}
rel respaldos "Respaldos diarios de la base" "Copias completas de history.db (comprimidas). Se guardan los 14 días más recientes y el primer día de cada mes durante 12 meses. Restaurar: descargar, gunzip y copiar como history.db."
NOMBRES=$(gh release view respaldos -R "$R" --json assets --jq '.assets[].name')
if echo "$NOMBRES" | grep -qx "nrnm-$HOY.db.gz"; then echo "ya existe el respaldo de hoy"; exit 0; fi

# 1) respaldo
F="$W/nrnm-$HOY.db.gz"
python -m server.almacen respaldo "$DB" "$F"
SHA=$(sha256sum "$F" | cut -d' ' -f1)
gh release upload respaldos "$F" -R "$R" --clobber
mkdir -p "$W/v" && gh release download respaldos -R "$R" -p "nrnm-$HOY.db.gz" -D "$W/v" --clobber
[ "$(sha256sum "$W/v/nrnm-$HOY.db.gz" | cut -d' ' -f1)" = "$SHA" ] || { alerta "Respaldo dañado" "El respaldo $HOY no coincide al descargarlo"; exit 1; }
python -m server.almacen verificar "$W/v/nrnm-$HOY.db.gz" || { alerta "Respaldo dañado" "El respaldo $HOY no pasó integrity_check al restaurarlo"; exit 1; }
echo "respaldo $HOY: $(( $(stat -c %s "$F") / 1048576 )) MB, restaurado y verificado"
for n in $(python -m server.almacen podar $NOMBRES "nrnm-$HOY.db.gz"); do gh release delete-asset respaldos "$n" -R "$R" -y && echo "podado $n"; done

# 2) archivo + compactación. Sólo se bajan los mensuales (acumulativos); los «archivo-cuotas-…» son uno por corrida y no se vuelven a tocar.
rel archivo "Archivo histórico de cuotas" "Historial completo de cuotas de casas que no son Pinnacle. archivo-AAAA-MM: líneas de partidos de hace más de 30 días (la base conserva apertura y cierre). archivo-cuotas-…: props y proveedores, uno por día."
A="$W/arch"; mkdir -p "$A"
for n in $(gh release view archivo -R "$R" --json assets --jq '.assets[].name' | grep -E '^archivo-[0-9]{4}-[0-9]{2}\.db\.gz$' || true); do
  gh release download archivo -R "$R" -p "$n" -D "$A" --clobber          # si falla, set -e corta: no se compacta nada
  python -m server.almacen verificar "$A/$n" >/dev/null || { alerta "Archivo dañado" "$n no pasó la verificación; no se compacta"; exit 1; }
  gunzip -f "$A/$n"
done
python -m server.almacen archivar "$DB" --dir "$A" --dias "${ARCHIVO_DIAS:-30}"
CAMBIOS=$(python -c "import json;print(' '.join(json.load(open('$A/manifest.json'))['archivos']))")
[ -n "$CAMBIOS" ] || { echo "nada que archivar"; exit 0; }
for f in $CAMBIOS; do
  python -m server.almacen verificar "$A/$f" >/dev/null || { alerta "Archivo dañado" "$f quedó mal al escribirlo; no se compacta"; exit 1; }
  gzip -kf "$A/$f"; S=$(sha256sum "$A/$f.gz" | cut -d' ' -f1)
  gh release upload archivo "$A/$f.gz" -R "$R" --clobber
  mkdir -p "$W/va" && gh release download archivo -R "$R" -p "$f.gz" -D "$W/va" --clobber
  [ "$(sha256sum "$W/va/$f.gz" | cut -d' ' -f1)" = "$S" ] || { alerta "Archivo dañado" "$f.gz no coincide al descargarlo; no se compacta"; exit 1; }
done
python -m server.almacen compactar "$DB" --dir "$A" --out "${ALMACEN_ALLOW:-$W/allow.json}"
python -c "import sqlite3;c=sqlite3.connect('$DB');c.execute('VACUUM');c.close()"
echo "archivo y compactación listos"
