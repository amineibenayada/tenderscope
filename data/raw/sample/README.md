# Échantillon versionné

`boamp_sample.jsonl` est généré par `python scripts/fetch_boamp.py` : 200 avis BOAMP tirés
aléatoirement (graine fixe = reproductible), **nettoyés des données personnelles**
(clés de contact supprimées, e-mails et téléphones masqués).

Source : BOAMP, API Open Data de la DILA, Licence Ouverte (Etalab).
Le corpus brut complet (`data/raw/boamp/`) n'est pas versionné : il contient des PII.
