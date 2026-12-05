# Dejar el S5 solo (viaje sin internet)

Qué hacer antes de salir y qué esperar mientras no estás. Nada de esto necesita que
te acuerdes de comandos: son tres.

## 1. Revisar que las dos máquinas estén bien
```bash
python3 scripts/doctor.py --con-s5
```
Debe decir **0 fallo(s)**. Los avisos que SÍ importan antes de un viaje:
- *Token Instagram caduca en N días* → renovarlo ahora, no allá.
- *SQLite WAL: journal_mode distinto de wal* → la base fue reemplazada con `mv` por
  algún script viejo. Ver la regla 1 de abajo.

En el S5, `bin node` y `CLI agy` salen en aviso **a propósito**: no hacen falta allá.

## 2. Llevar al S5 los cambios de la Mac
```bash
bash scripts/desplegar_s5.sh
```
El S5 **no es un repo de Git** (el código llegó por scp), así que no hay `git pull`
posible allá. Este script es el reemplazo.

Importante, y la razón de que el script exista en vez de un `scp -r`: **el S5 tiene su
propia versión de `database.py`, `socio_cerebro.py` y `panel_server.py`** — con el
puente hacia la Mac, el hilo escalador de alertas y la voz nativa de Termux, cosas que
la Mac no tiene. Copiarlos encima rompe su panel. Esos tres se parchean quirúrgicamente
con `scripts/parchear_s5_nivelacion.py`, que es idempotente y respalda lo que toca en
`~/el_socio/respaldos/<fecha>/`.

## 3. Reiniciar el panel del S5 si cambió `panel_server.py`
El panel corre en un `tmux` de una sola orden, **sin bucle de reinicio**: el código
nuevo no entra hasta que se reinicia a mano.
```bash
ssh -i tools/s5/id_ed25519_s5 -p 8022 u0_a149@192.168.1.63 \
  'cd ~/el_socio && tmux kill-session -t panel; sleep 2; \
   tmux new-session -d -s panel "python3 scripts/panel_server.py --host 0.0.0.0 --port 8787 >> data/panelserver.log 2>> data/panelserver.err.log"; \
   sleep 5; curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8787/oficina.html'
```
Tiene que imprimir `200`. El cerebro (`bucle_oficina.sh`) sí relee el código solo cada
15 minutos: ese no hay que reiniciarlo.

## Qué pasa mientras estás fuera
- El S5 late cada 15 min. Cuando la Mac vuelva a aparecer en la red de casa, la Mac
  **adopta** la base del S5 antes de hacer nada (`adoptar_lo_mas_reciente`), así que
  nada de lo que hizo el S5 solo se pierde ni se repite.
- Un microcorte de WiFi ya no dispara el relevo: `presencia_mac` reintenta 3 veces.
- Los logs tienen techo: `el_socio_eventos.log` rota a 2 MB x 3, y a `cerebro.log` y
  `panelserver.err.log` se les corta la cola si pasan de 5 MB. El S5 no se queda sin
  disco por logs.
- Si algo falla, el stack trace queda en `data/el_socio_eventos.log` (una línea JSON
  por evento). Para ver la historia completa de un latido:
  ```bash
  grep '"latido_id":"103945-8936"' data/el_socio_eventos.log
  ```

## Si al volver la base se ve raro
Nunca restaures con `mv` ni `cp` encima de `el_socio.db`. Usa lo que ya está:
```bash
python3 -c "import sys;sys.path.insert(0,'scripts');import sync_s5,database;\
print(sync_s5.adoptar_lo_mas_reciente(database.DB_PATH))"
```
Valida con `quick_check` antes de tocar nada y aborta si la copia llegó rota.
