# REGISTRAZIONE DEI DATI (firmware a 100 Hz)
# Cosa fa: legge dalla USB le righe mandate dal firmware e le salva in dati/100hz/<stile>_<data>_<ora>.csv
#          (cartella dati/ alla radice del progetto, da qualunque cartella si lanci),
#          aggiungendo la colonna "stile"; si ferma da solo dopo la durata scelta (default 10 min).
#          Il firmware manda il tempo in microsecondi: qui diventa tempo_ms con 3 decimali, cosi' gli
#          script di analisi leggono la stessa colonna dei CSV vecchi (50 Hz, tempo_ms intero).
#          micros() riparte da zero ogni ~71,6 minuti di accensione: il salto viene corretto.

# Uso: python3 cavigliera_logger.py normale [--minuti 1] [--porta /dev/ttyACM0]

import argparse
import os
import time
from datetime import datetime

import serial

STILI = ["lenta", "normale", "veloce"]
# dati/100hz/ alla radice del progetto, una cartella sopra pc/
CARTELLA_DATI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dati", "100hz")

# Valori mandati dalla scheda, nello stesso ordine
DALLA_SCHEDA = ["tempo_us", "acc_x", "acc_y", "acc_z", "gyr_x", "gyr_y", "gyr_z", "forza_V"]
# Colonne del CSV salvato
COLONNE = ["tempo_ms", "acc_x", "acc_y", "acc_z", "gyr_x", "gyr_y", "gyr_z", "forza_V", "stile"]
GIRO_MICROS = 2 ** 32
RIGHE_AL_SECONDO = 100

parser = argparse.ArgumentParser(description="Registra una prova della cavigliera in CSV")
parser.add_argument("stile", choices=STILI, help="tipo di camminata")
parser.add_argument("--minuti", type=float, default=10, help="durata della prova (default 10)")
parser.add_argument("--porta", default="/dev/ttyACM0")
args = parser.parse_args()

os.makedirs(CARTELLA_DATI, exist_ok=True)
adesso = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
nome_file = os.path.join(CARTELLA_DATI, f"{args.stile}_{adesso}.csv")

porta = serial.Serial(args.porta, 115200, timeout=1)
time.sleep(0.5)
porta.reset_input_buffer()

file = open(nome_file, "w")
file.write(",".join(COLONNE) + "\n")

durata_us = args.minuti * 60 * 1e6
print(f"Stile: {args.stile} | durata: {args.minuti} min | file: {nome_file}")
print("Registrazione iniziata (Ctrl+C per fermare prima)")

n = 0
inizio = None
precedente = None
giri = 0
try:
    while True:
        riga = porta.readline().decode(errors="ignore").strip()

        if not riga:
            continue

        # Messaggi della scheda (avvio, errori, cicli in ritardo)
        if riga.startswith("#"):
            print(riga)
            continue

        valori = riga.split(",")

        if len(valori) != len(DALLA_SCHEDA):
            print("riga ignorata:", repr(riga))
            continue

        try:
            numeri = [float(v) for v in valori]
        except ValueError:
            print("riga ignorata:", repr(riga))
            continue

        # BNO055 non ancora pronto: acc e gyr tutti a zero
        if inizio is None and all(v == 0 for v in numeri[1:7]):
            continue

        t_us = numeri[0]
        if precedente is not None and t_us < precedente - GIRO_MICROS / 2:
            giri += 1   # micros() e' ripartito da zero
        precedente = t_us
        t_us += giri * GIRO_MICROS

        if inizio is None:
            inizio = t_us
        trascorso = t_us - inizio

        if trascorso >= durata_us:
            print("Tempo scaduto.")
            break

        file.write(f"{t_us / 1000:.3f},{','.join(valori[1:])},{args.stile}\n")
        n += 1

        # Ogni ~5 s
        if n % (5 * RIGHE_AL_SECONDO) == 0:
            mancano = (durata_us - trascorso) / 1e6
            print(f"{n} righe | mancano {mancano // 60:.0f} min {mancano % 60:.0f} s | forza {valori[7]} V")
            file.flush()

except KeyboardInterrupt:
    print("Interrotto a mano.")

print(n, "righe salvate in", nome_file)
file.close()
porta.close()
