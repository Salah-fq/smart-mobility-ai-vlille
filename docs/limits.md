# Limites connues

- L'API OGC contient des durées aberrantes ; le seuil de 24 h est une décision de qualité à réviser.
- La dernière observation testée ne garantit pas que toutes les lignes aient été publiées dans
  l'ordre ou sans retard.
- Le remplissage des zéros suppose une extraction contiguë et retire les heures de bord.
- Les emprunts sont publiés avec environ six semaines de retard. Le modèle enrichi, qui utilise
  l'heure précédente, ne peut donc pas servir en direct avec cette seule source.
- Les dix stations sont celles choisies sur avril 2025, parmi les plus actives. Le résultat ne vaut
  pas pour tout le réseau.
- Sept jours sont quasi absents de la source et exclus : 21/04, 02/05, 21/07, 15/08, 29/08 et
  30/08/2025, puis 20/10/2026. Deux pannes de quelques heures le sont aussi, le 11/07/2025 et le
  15/09/2026. La cause est inconnue. Une panne limitée à une station n'est pas détectée.
- Les résultats issus d'une petite tranche ne doivent pas être présentés comme définitifs.
- La disponibilité GBFS n'a pas encore d'historique local suffisant pour un modèle à +1 h.
- Aucun modèle ne connaît les événements ni les pannes planifiées. Seul celui de toutes les stations
  connaît les vacances scolaires et les jours fériés ([détails](network.md)).
- Le chargement Joblib est réservé aux artefacts locaux du dossier `models/` car ce format peut
  exécuter du code lors du chargement.
- Le prototype ne fournit aucune garantie de service ou de précision et n'est pas affilié aux
  exploitants.

