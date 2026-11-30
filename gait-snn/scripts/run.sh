#!/usr/bin/env bash
# Lancia tutta la pipeline per una frequenza di registrazione.
# Percorsi e parametri sono in configs/<frequenza>.yaml.
#
#   scripts/run.sh 100hz inventario
#       poi compilare a mano velocita, tenere, escludi_intervalli in data/100hz/inventario.csv
#       e guardare i grafici in results/100hz/inventario/
#   scripts/run.sh 100hz analisi
#       ground truth, soglia, giroscopio, CNN (anche per canali), SNN delta e rate,
#       test su velocità e montaggio, tabelle, grafici degli errori
#   scripts/run.sh 100hz analisi --rapido
#       1 seed e 3 epoche, solo per controllare che tutto giri
#
# Prima dell'analisi bisogna scegliere encoding.delta_thr con
#   scripts/08_soglia_delta.py --config configs/<frequenza>.yaml
# e scriverla nella config.
# I CSV vengono letti da paths.raw nella config (../registgrazioni/<frequenza>/).
# Lo script si puo' lanciare da qualunque cartella.
set -euo pipefail
cd "$(dirname "$0")/.."

USO="uso: scripts/run.sh 50hz|100hz inventario | analisi [--rapido]"

freq=${1:-}
fase=${2:-}
CFG=configs/$freq.yaml
if [[ -z "$freq" || ! -f "$CFG" ]]; then
    echo "$USO"
    exit 1
fi

EXTRA=()
if [[ "${3:-}" == "--rapido" ]]; then
    EXTRA=(--seeds 0 --epochs 3)
fi

# legge un valore dalla config yaml, es: leggi "['paths']['raw']"
leggi() {
    python3 -c "import yaml,sys; c=yaml.safe_load(open('$CFG')); print(c$1)"
}

RAW=$(leggi "['paths']['raw']")
RES=$(leggi "['paths']['results']")
INV=$(leggi "['inventory']")

if ! ls "$RAW"/*.csv >/dev/null 2>&1; then
    echo "nessun CSV in $RAW: registrare prima con pc/cavigliera_logger.py"
    exit 1
fi

case "$fase" in
inventario)
    python3 scripts/00_inventario.py --config "$CFG"
    echo "compilare $INV, poi: scripts/run.sh $freq analisi"
    ;;

analisi)
    if [[ ! -f "$INV" ]]; then
        echo "manca $INV: lanciare prima 'scripts/run.sh $freq inventario'"
        exit 1
    fi

    python3 scripts/01_groundtruth.py --config "$CFG"

    # il protocollo "montaggio" si fa solo se in config c'e' una prova con montaggio diverso
    PROTO=(kfold speed)
    MONT=$(leggi "['splits'].get('montaggio') or ''")
    if [[ -n "$MONT" ]]; then
        PROTO+=(montaggio)
    fi

    for p in "${PROTO[@]}"; do
        python3 scripts/02_baselines.py --config "$CFG" --protocol "$p" "${EXTRA[@]}"
        for schema in delta rate; do
            python3 scripts/03_snn.py --config "$CFG" --protocol "$p" --scheme "$schema" "${EXTRA[@]}"
        done
    done

    # CNN con solo accelerometro e solo giroscopio
    for canali in acc gyr; do
        python3 scripts/02_baselines.py --config "$CFG" --protocol kfold --methods cnn --canali "$canali" "${EXTRA[@]}"
    done

    python3 scripts/05_tabella_f1.py --config "$CFG"
    python3 scripts/06_delta_spike.py --config "$CFG"
    python3 scripts/04_report.py --results "$RES"
    for p in "${PROTO[@]}"; do
        python3 scripts/07_errori.py --config "$CFG" --protocollo "$p"
    done

    echo "fatto: $RES/tabella/tabella_f1.md, $RES/summary.md, $RES/errori/"
    ;;

*)
    echo "$USO"
    exit 1
    ;;
esac
