#!/bin/bash
# Lleva al Galaxy S5 los scripts que cambiaron en la Mac. NO toca `data/` ni `.env`
# del S5: la base del S5 la sincroniza `sync_s5.py` sola, y pisarla aquí sería
# exactamente el error que estamos tratando de evitar.
#
# El S5 no es un repo de Git (llegó por scp), así que no hay `git pull` posible allá.
# Esto es el reemplazo: copia explícita, con respaldo de lo que pisa.
#
#   bash scripts/desplegar_s5.sh            # copia y verifica
#   bash scripts/desplegar_s5.sh --probar   # solo dice qué copiaría
set -euo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LLAVE="$RAIZ/tools/s5/id_ed25519_s5"
S5_IP="${S5_IP:-192.168.1.63}"
S5_PUERTO="${S5_SSH_PORT:-8022}"
S5_USER="${S5_SSH_USER:-u0_a149}"
DESTINO="$S5_USER@$S5_IP"
SELLO="$(date +%Y%m%d-%H%M)"

# ⚠️ IMPORTANTE: `database.py`, `socio_cerebro.py` y `panel_server.py` del S5 NO son
# los de la Mac. El S5 tiene su propia versión (puente hacia la Mac, hilo escalador de
# alertas, voz nativa de Termux) y sobrescribirlos rompería su panel. Esos TRES no se
# copian: se parchean quirúrgicamente allá con `parchear_s5_nivelacion.py`.
#
# `log_socio.py` va primero porque es dependencia NUEVA de socio_cerebro y
# salud_oficina: si llegara después, el S5 queda unos segundos con ImportError.
ARCHIVOS=(
  scripts/log_socio.py
  scripts/llm_router.py
  scripts/sales_agent.py
  scripts/content_brain.py
  scripts/sync_s5.py
  scripts/presencia_mac.py
  scripts/salud_oficina.py
  scripts/doctor.py
  scripts/parchear_s5_nivelacion.py
  pyproject.toml
)

ssh_s5() { ssh -i "$LLAVE" -p "$S5_PUERTO" -o ConnectTimeout=8 \
             -o StrictHostKeyChecking=accept-new -o BatchMode=yes "$DESTINO" "$@"; }

if [[ "${1:-}" == "--probar" ]]; then
  printf 'copiaría a %s:~/el_socio/\n' "$DESTINO"
  printf '  %s\n' "${ARCHIVOS[@]}"
  exit 0
fi

echo "→ comprobando que el S5 responde..."
ssh_s5 'echo "   S5 vivo: $(uname -o) $(python3 --version 2>&1)"'

echo "→ respaldando en el S5 lo que se va a pisar (respaldos/$SELLO)..."
ssh_s5 "mkdir -p ~/el_socio/respaldos/$SELLO/scripts && cd ~/el_socio && \
        for f in ${ARCHIVOS[*]}; do [ -f \"\$f\" ] && cp \"\$f\" respaldos/$SELLO/\"\$f\" || true; done"

echo "→ copiando ${#ARCHIVOS[@]} archivos..."
for f in "${ARCHIVOS[@]}"; do
  scp -q -i "$LLAVE" -P "$S5_PUERTO" -o ConnectTimeout=8 \
      -o StrictHostKeyChecking=accept-new -o BatchMode=yes \
      "$RAIZ/$f" "$DESTINO:el_socio/$f"
  echo "   ✓ $f"
done

echo "→ parcheando los 3 archivos bifurcados del S5 (sin pisarlos)..."
ssh_s5 'cd ~/el_socio && python3 scripts/parchear_s5_nivelacion.py --aplicar'

echo "→ limpiando pycache viejo (imports cacheados mienten)..."
ssh_s5 'rm -rf ~/el_socio/scripts/__pycache__'

echo "→ verificando allá mismo..."
ssh_s5 'cd ~/el_socio && python3 -c "
import sys; sys.path.insert(0, \"scripts\")
import database, log_socio, presencia_mac, socio_cerebro, salud_oficina, sync_s5
print(\"   imports OK\")
with database.conectar() as c:
    print(\"   journal_mode =\", c.execute(\"PRAGMA journal_mode\").fetchone()[0])
    print(\"   quick_check  =\", c.execute(\"PRAGMA quick_check\").fetchone()[0])
    print(\"   leads        =\", c.execute(\"SELECT COUNT(*) FROM leads\").fetchone()[0])
"'
echo "→ doctor en el S5:"
ssh_s5 'cd ~/el_socio && python3 scripts/doctor.py 2>&1 | tail -6' || true
echo "Listo. Respaldo de lo pisado: ~/el_socio/respaldos/$SELLO"
