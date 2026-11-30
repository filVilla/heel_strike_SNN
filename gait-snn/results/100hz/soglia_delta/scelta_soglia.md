# Scelta della soglia del delta encoding

SNN (delta encoding) su fold0, seed 0, una soglia per prova (in dev. std. del segnale normalizzato). Il confronto e' sulla **validation** di fold0; il test non entra nella scelta ed e' riportato solo per informazione.

| soglia | F1 validation | spike in ingresso/s (val) | spike nascosti/s (val) | F1 test (solo info) |
|---|---|---|---|---|
| 0.25 | 0.65 | 263 | 1941 | 0.75 |
| **0.5** | 0.77 | 146 | 3003 | 0.83 |
| 1 | 0.68 | 69 | 2190 | 0.72 |
| 2 | 0.48 | 26 | 2551 | 0.53 |

Regola: F1 di validation piu' alta; tra le soglie entro 0.01 dalla migliore, quella con meno spike in ingresso.
Scelta: **0.5** (F1 validation 0.77, 146 spike in ingresso/s). Va scritta in `encoding.delta_thr` di `configs/100hz.yaml`.
