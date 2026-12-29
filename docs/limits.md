# Limites connues

- L'API OGC contient des durées aberrantes ; le seuil de 24 h est une décision de qualité à réviser.
- La dernière observation testée ne garantit pas que toutes les lignes aient été publiées dans
  l'ordre ou sans retard.
- Le remplissage des zéros suppose une extraction contiguë et retire les heures de bord.
- Le 21/04/2025 (lundi de Pâques) est quasi absent de la source : l'API annonçait 19 emprunts le
  29/12/2026, contre 8 175 le lundi précédent. La cause est inconnue ; le jour est exclu. Le seuil
  de 10 % ne détecte ni une panne de quelques heures, ni une panne limitée à une station.
- Les résultats issus d'une petite tranche ne doivent pas être présentés comme définitifs.
- La disponibilité GBFS n'a pas encore d'historique local suffisant pour un modèle à +1 h.
- Les modèles ne connaissent ni événements, ni vacances scolaires, ni pannes planifiées.
- Le chargement Joblib est réservé aux artefacts locaux du dossier `models/` car ce format peut
  exécuter du code lors du chargement.
- Le prototype ne fournit aucune garantie de service ou de précision et n'est pas affilié aux
  exploitants.

