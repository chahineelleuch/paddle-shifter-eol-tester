# Poste de test fin de ligne pour palettes au volant

[![CI](https://github.com/chahineelleuch/paddle-shifter-eol-tester/actions/workflows/ci.yml/badge.svg)](https://github.com/chahineelleuch/paddle-shifter-eol-tester/actions/workflows/ci.yml)
[![Licence MIT](https://img.shields.io/badge/license-MIT-lightgrey.svg)](LICENSE)

[English version](README.md)

Un poste de test simulé pour les palettes de vitesse au volant. Il appuie sur chaque palette, mesure la
résistance du contact et décide PASS (bon) ou FAIL (mauvais). Le projet étudie une question : **peut-on faire
confiance à cette décision ?**

> **Tout est simulé.** Aucun matériel n'a été fabriqué. La palette, l'opérateur, l'appui et le bus de
> communication (CAN) sont des modèles en Python, et les limites sont des hypothèses de projet, pas des données Valeo.

## 1. Le problème

Avant de quitter l'usine, un module de palettes passe un dernier contrôle, le test fin de ligne (EOL,
*End-of-Line*). Un opérateur le branche, appuie sur UP, puis sur DOWN, et un écran affiche PASS ou FAIL.

Sous chaque palette, une pastille de carbone ferme un contact sur un circuit imprimé, comme dans une télécommande.
Un bon contact a une résistance faible. Mais cette résistance dépend aussi de **la force d'appui** :

![Résistance de contact selon la force d'appui](docs/img/01_resistance_vs_force.png)

Chaque courbe est une pièce. USL est la limite haute, 150 Ω.

Une mauvaise pièce sur laquelle on appuie fort peut donc passer pour bonne. À la main, personne ne maîtrise la
force : le poste mesure l'opérateur autant que la pièce.

L'idée vient de mon stage de 2026 chez **Valeo** (Tunisie), où j'ai vu des palettes testées par appui manuel en fin
de ligne. Je ne connais pas le critère utilisé par le vrai poste. La résistance de contact est celui que j'ai choisi
d'étudier ici.

## 2. La solution

```mermaid
flowchart LR
    A["Appuyer<br/>force contrôlée"] --> B["Mesurer<br/>résistance de contact"]
    B --> C["Décider<br/>limite avec une marge"]
    C --> D["Enregistrer<br/>base de données + étiquette"]
    E["Contrôle du jour<br/>pièces connues, bonne et mauvaise"] --> A
```

1. **Contrôler la force.** Un actionneur simulé (une petite machine qui appuie à la place de la main) appuie à
   0,98 N, le poids de 100 g, avec un écart-type de 0,02 N seulement.
2. **Garder une marge.** La limite est de 150 Ω, mais le poste n'accepte que jusqu'à 146,4 Ω. La marge de 3,6 Ω
   (bande de garde) tient compte de l'incertitude de mesure.
3. **Vérifier le poste chaque jour.** Il doit accepter une pièce connue comme bonne et refuser une pièce connue comme
   mauvaise, sinon il refuse de tester.

## 3. Résultats

Lot simulé de mauvaise qualité, avec 5,8 % de mauvaises pièces :

| | Appui manuel, sans marge | Actionneur + marge |
|---|:---:|:---:|
| Mauvaises pièces acceptées | 71 % | **0,09 %** |
| Bonnes pièces refusées | 2,4 % | **1,4 %** |

Dans une étude séparée (10 pièces, 3 opérateurs, 3 essais chacun), la dispersion de la mesure occupe 74 % de la
tolérance en appui manuel et **2,6 %** avec l'actionneur. L'objectif habituel est moins de 10 %. Cette étude
s'appelle R&R (répétabilité et reproductibilité).

![Résistance mesurée et résistance vraie, appui manuel et actionneur](docs/img/05_decision_scatter.png)

Chaque point est une pièce. À gauche (appui manuel), la valeur mesurée est loin de la valeur vraie. À droite
(actionneur), elle la suit.
Les deux graphiques utilisent la marge. Les points à droite du trait en tirets sont de mauvaises pièces ; ceux sous
le trait en pointillés sont acceptés.

La marge seule ne suffit pas : avec un appui manuel et la même marge, 69 % des mauvaises pièces passent encore. Il
faut d'abord contrôler la force.

## 4. Fonctionnement

```mermaid
flowchart LR
    H["Opérateur ou actionneur<br/>(simulé)"] -->|force| P["Module de palettes<br/>(simulé)"]
    P <-->|"bus CAN virtuel"| S["Poste de test"]
    S --> DB[("Base SQLite")]
    S --> L["Étiquette DataMatrix<br/>si PASS"]
```

Un DataMatrix est un petit code-barres carré. SQLite est une base de données dans un seul fichier.

Le module de palettes mesure son propre contact et envoie la valeur sur le CAN, le bus de communication des voitures.
Le poste la lit avec UDS, le protocole de diagnostic standard.

| Dossier | Contenu |
|---|---|
| [`src/eol_twin/core/`](src/eol_twin/core/) | Modèle du contact, erreurs de mesure, règle PASS/FAIL, statistiques |
| [`src/eol_twin/dut/`](src/eol_twin/dut/) | Module de palettes simulé (DUT, *device under test* : pièce testée) |
| [`src/eol_twin/station/`](src/eol_twin/station/) | Séquence de test, base de données, étiquette |
| [`recipes/`](recipes/) | Limites et délais du test |
| [`studies/`](studies/) | Démonstration et script qui produit les figures et les résultats |
| [`tests/`](tests/) | 81 tests automatiques |
| [`docs/`](docs/) | Documentation détaillée |

## 5. Lancer le projet

Il faut Python 3.10 ou plus récent, et Git.

```powershell
git clone https://github.com/chahineelleuch/paddle-shifter-eol-tester.git
cd paddle-shifter-eol-tester
python -m venv .venv
.venv\Scripts\Activate.ps1          # Linux / macOS : source .venv/bin/activate
pip install -e ".[dev]"

python studies/demo_station.py      # teste une bonne et une mauvaise pièce
python studies/run_all.py           # recalcule les figures et les résultats
python -m pytest -q                 # lance les tests
```

## 6. Limites

- Les chiffres dépendent de valeurs supposées : la limite de 150 Ω, la force des opérateurs et la réaction de la
  pastille à la force. Ils montrent que la méthode fonctionne, pas les performances d'un vrai poste.
- Un contrôle échoue : l'erreur de mesure devrait être la même pour les petites et les grandes résistances, et ce
  n'est pas le cas. Elle reste sous 1 Ω sur le module simulé, donc sous la marge.
- Si l'actionneur se met peu à peu à appuyer 5 à 14 % trop fort, le contrôle du jour ne le voit pas. Suivre la bonne
  pièce connue jour après jour sur un graphique devrait le montrer. Ce suivi n'a été simulé que pour une force qui
  baisse, et il n'est pas encore branché sur le poste.
- Suite prévue : mesurer de vraies pastilles sur un petit banc de force, puis relancer les études.

## Documentation

[Cahier des charges](docs/01_cahier_des_charges.md) ·
[Architecture](docs/02_architecture.md) ·
[Incertitude de mesure](docs/03_modele_mesure_incertitude.md) ·
[Analyse du système de mesure](docs/04_validation_msa.md) ·
[Analyse des défaillances (AMDEC)](docs/05_amdec_poste.md) ·
[Tests](docs/06_tests_tracabilite.md) ·
[Qualité industrielle](docs/07_qualite_industrielle.md)

## Auteur

**Chahine Elleuch**, étudiant en Instrumentation et Maintenance Industrielle à l'INSAT
(Institut National des Sciences Appliquées et de Technologie, Tunis).
Projet personnel. Licence : [MIT](LICENSE).
