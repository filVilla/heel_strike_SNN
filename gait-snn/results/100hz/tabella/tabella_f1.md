# Tabella F1 sugli heel strike

Tolleranza ±30 ms. Soglia e giroscopio tarati sul train di ogni split; CNN con 5 seed. Aggregato = TP, FP, FN sommati su tutti gli split (e i seed).
Timing = istante predetto − istante vero (ms, positivo = in ritardo), media ± dev. std.

## k-fold per prova

| metodo | precision | recall | F1 | F1 per split (media ± dev. std.) | timing [ms] | F1 fold0 | F1 fold1 | F1 fold2 |
|---|---|---|---|---|---|---|---|---|
| soglia (acc) | 0.63 | 0.79 | **0.70** | 0.70 ± 0.04 | +3.6 ± 10.9 | 0.72 | 0.65 | 0.75 |
| baseline giroscopio | 0.98 | 0.98 | **0.98** | 0.98 ± 0.00 | -0.8 ± 13.4 | 0.97 | 0.97 | 0.98 |
| CNN | 0.95 | 0.95 | **0.95** | 0.95 ± 0.02 | -2.3 ± 15.0 | 0.94 | 0.94 | 0.97 |

## addestrata su una velocità, testata sull'altra

| metodo | precision | recall | F1 | F1 per split (media ± dev. std.) | timing [ms] | F1 holdout_lenta | F1 holdout_normale | F1 holdout_veloce |
|---|---|---|---|---|---|---|---|---|
| soglia (acc) | 0.54 | 0.77 | **0.63** | 0.62 ± 0.05 | +3.9 ± 10.8 | 0.56 | 0.68 | 0.62 |
| baseline giroscopio | 0.97 | 0.98 | **0.97** | 0.97 ± 0.02 | +0.2 ± 13.3 | 0.95 | 0.98 | 0.99 |
| CNN | 0.95 | 0.95 | **0.95** | 0.95 ± 0.03 | -2.2 ± 15.2 | 0.91 | 0.97 | 0.96 |

## Confronto tra canali della CNN (k-fold per prova)

| ingressi | precision | recall | F1 | timing [ms] |
|---|---|---|---|---|
| CNN, tutti e sei i canali | 0.95 | 0.95 | **0.95** | -2.3 ± 15.0 |
| CNN, solo accelerometro | 0.93 | 0.91 | **0.92** | -0.4 ± 15.6 |
| CNN, solo giroscopio | 0.89 | 0.89 | **0.89** | -1.7 ± 16.2 |
