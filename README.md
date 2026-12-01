# FOOT V6 — Application corrigée et aérée

## Ce qui a été mis à jour
1. **Rendu conservé et aéré** : garde la structure *FOOT V6 • MATCHS DE LA SEMAINE* tout en intégrant les éléments utiles de V6.0 (*Moteur rigoureux • Données contrôlées • Aucune recommandation sans validation* et *État du moteur*) avec davantage d'espacement (`padding` et `spacing`).
2. **Configuration au premier lancement** : fenêtre dédiée pour saisir `API TOKEN`, `API FOOT` et `ODDS`, plus les clés optionnelles (`Météo`, `Actualités / Blessures`, `Secours`).
3. **Correction d'inversion des clés** : bouton **Permuter** (choix de la paire à inverser) et **Corriger auto** pour détecter et remettre les clés dans le bon champ.
4. **Cache local (`foot_v6_cache.json`)** : évite de re-télécharger inutilement les données à chaque changement d'onglet ou de filtre.

## Lancement
```bash
python main.py
```
