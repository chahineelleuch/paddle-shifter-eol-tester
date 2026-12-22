# 07 — Qualité industrielle

> Ce document relie le projet aux méthodes qualité de l'industrie automobile (fichier, exigence du [cahier des charges](01_cahier_des_charges.md)). **Tout est simulé** ; les tolérances sont des hypothèses de projet (doc 01 §3), pas des données d'usine.
> (P) = procédure décrite ici mais non codée dans le dépôt.
>
> Sigles : EOL test fin de ligne ; CAN bus de communication embarqué ; UDS protocole de diagnostic (ISO 14229-1) ; DTC code défaut ; ADC convertisseur analogique-numérique ; %GRR part de la tolérance consommée par la répétabilité et la reproductibilité ; σ_F écart-type de la force d'appui ; SQLite base de données dans un fichier.

## 1. Contexte : IATF 16949 et les « core tools »

L'**IATF 16949** est la norme de système de management de la qualité de l'industrie automobile (elle complète l'ISO 9001). Elle demande aux fournisseurs d'utiliser les **core tools** de l'AIAG (*Automotive Industry Action Group*), cinq méthodes communes à toute la filière.

| Outil | En deux mots | Dans le projet |
|---|---|---|
| APQP (*Advanced Product Quality Planning*) | Planification qualité d'un nouveau produit ou procédé, par phases | **Partiel** : cahier des charges et exigences (doc 01), conception du poste (doc 02), validation (docs 03, 04, 06), plan de surveillance (§6) |
| PPAP (*Production Part Approval Process*) | Dossier remis au client pour faire approuver la production en série | **Non couvert** : il n'y a ni pièce réelle, ni client, ni production. Les études MSA et le plan de surveillance seraient des pièces de ce dossier |
| PFMEA / AMDEC procédé | Liste des défaillances possibles du procédé, notées gravité × occurrence × détection, avec parades | [05 — AMDEC du poste](05_amdec_poste.md) (modes du produit et du poste, criticité avant et après parades, cotée selon ce qui est réellement codé) |
| MSA (*Measurement System Analysis*) | Prouver que le moyen de mesure est assez bon pour décider | §2, doc 04, `src/eol_twin/core/msa/` |
| SPC (*Statistical Process Control*) | Surveiller un procédé avec des cartes de contrôle pour réagir avant de produire du mauvais | §4, `core/msa/spc.py` |

## 2. MSA : le moyen de mesure est-il capable ?

| Étude | Question posée | Code | Exigence, résultat |
|---|---|---|---|
| Type 1 (Cg, Cgk) | Répétabilité et biais sur une référence connue (50 mesures) | `core/msa/type1.py` | MET-03 : Cg ≥ 82, Cgk ≥ 81 (seuil 1,33) |
| Linéarité et biais | Le biais change-t-il sur la plage de mesure ? | `core/msa/linearity.py` | MET-04 : non conforme au critère statistique, écart expliqué (doc 04, remarque 2) |
| R&R par ANOVA (*Analysis of Variance*) | Part de la variation due au moyen et aux opérateurs | `core/msa/grr_anova.py` | MET-05 : %GRR 74 % en appui manuel (refusé), 2,6 % avec actionneur (acceptable) |
| Accord par attributs | La décision bon/mauvais est-elle juste ? | `core/msa/attribute.py` | MET-09 : efficacité 98,7 %, manqués 0,09 %, fausses alarmes 1,4 % |

Le R&R par ANOVA est contrôlé contre un second outil (statsmodels) : test `test_grr_mean_squares_match_statsmodels`.

## 3. Incertitude et règle de décision

- **GUM** (*Guide to the Expression of Uncertainty in Measurement*, JCGM 100) : méthode normalisée pour calculer l'incertitude d'une mesure à partir de ses sources. Vérifiée par **Monte Carlo** (JCGM 101). Code : `experiments.py` (`gum_budget`, `monte_carlo_budget`) ; résultats : doc 03 (MET-02).
- **Règle de décision avec bande de garde** (logique de l'ISO 14253-1 et du guide ILAC-G8) : on n'accepte une pièce que si la mesure **prouve** la conformité. La limite d'acceptation est réduite de l'incertitude élargie : AL = USL − U = 150 − 3,6 = **146,4 Ω** (AL : limite d'acceptation ; USL : limite haute de tolérance). Code : `core/decision.py` ; valeur : `recipes/paddle_v1.yaml` (`guard_band_ohm: 3.6`) ; exigence EOL-04.
- **Risques de décision.** ANSI/NCSL Z540.3, norme américaine d'**étalonnage**, limite la probabilité de fausse acceptation (PFA) à 2 %. Transposée telle quelle au test de production, cette PFA inconditionnelle ne discrimine rien quand il y a peu de pièces mauvaises (l'appui manuel la respecte sur le lot nominal). Le projet retient donc la **part des pièces mauvaises acceptées** (PFA conditionnelle, cible ≤ 1 %, MET-07, doc 04 §4) : 0,09 % avec actionneur et bande de garde, contre 71 % en appui manuel sur un lot dérivé.

## 4. MSP / SPC : surveiller le moyen dans le temps

La **MSP** (maîtrise statistique des procédés, SPC en anglais) suit une grandeur sur une carte de contrôle. Ici, on suit le moyen de mesure lui-même avec une **carte I-MR** (valeurs individuelles et étendues mobiles) de la **pièce maître bonne**, mesurée 5 fois par jour (moyenne journalière), limites calculées sur les 20 premiers jours.

- Code : `core/msa/spc.py` (limites I-MR) et `experiments.py` (`spc_drift_experiment`). Exigence MET-08.
- Résultat simulé : une dérive de force de −0,5 %/jour commençant au jour 40 déclenche l'alarme au jour 46 avec la graine 2026 (force 0,95 N, soit −3 %). Sur 200 graines (`spc_robustness`) : jour 42 / 45 / 48 (P5 / médiane / P95), et 13 % des essais ont une fausse alarme avant la dérive.
- Données de production : `run_master()` enregistre les valeurs mesurées de la pièce maître bonne dans `master_check`, lues par `Storage.master_history()`. Le calcul des limites et le tracé de la carte en production restent à brancher sur ces données (P).
- **Limite :** seule la règle 1 (point hors des limites à 3 sigma) est codée. Les autres règles de Western Electric (séries, tendances) ne le sont pas.

**Cp / Cpk : non implémentés** (aucun calcul dans `src/`). Ces indices mesurent la capabilité du **procédé de fabrication** (dispersion des pièces face à la tolérance), alors que Cg/Cgk portent sur le moyen de mesure. Perspective : calculer un Cpk unilatéral, (USL − moyenne) / 3σ, à partir des valeurs R_on de la base SQLite, en tenant compte de la loi log-normale du lot.

## 5. Détrompeurs et traçabilité

Un **détrompeur** (*poka-yoke*) rend une erreur impossible ou immédiatement visible. Ceux du poste sont dans `station/sequence.py` ; la plupart sont couverts par un test (matrice du doc 06), sauf la vérification de version logicielle qui n'a pas encore de test dédié :

| Détrompeur | Effet | Exigence |
|---|---|---|
| Contrôle du jour sur pièces maîtres : une bonne trouvée PASS **et** une mauvaise trouvée FAIL par la vraie séquence (`run_master`), numéros de série enregistrés dans la recette ; le dernier contrôle fait foi, avec la recette en cours (`Storage.masters_ok_today`) | Poste bloqué sinon (verdict BLOCKED) | EOL-08 |
| Numéro de série lu sur la pièce vérifié (format) avant tout usage | FAIL si invalide ; jamais utilisé tel quel comme nom de fichier | EOL-06 |
| Trame d'état CAN récente (moins de 0,2 s) pendant les attentes | ERROR si le module se tait | EOL-03 |
| Recette vérifiée au chargement (limites, délais cohérents) | Recette refusée | EOL-05 |
| Version logicielle du module comparée à `expected_sw_version` de la recette | FAIL si différente | EOL-01 |
| Lecture des DTC (codes défaut) avant mesure | FAIL si un code est présent | DUT-06 |
| Mesure au repos R_off ≥ 100 kΩ | FAIL si fuite ou court-circuit | H-05 |
| Trame CAN : seul le bouton demandé est actif, UP et DOWN ensemble = diaphonie | FAIL | EOL-02 |
| État stable 50 ms avant de mesurer | Pas de mesure pendant le rebond | DUT-03 |
| Délais : 3 s pour l'identification, 5 s par étape | FAIL avec cause, pas de blocage | EOL-03 |
| Erreur de diagnostic en cours d'essai (réponse négative, délai UDS) | ERROR enregistré, pièce à retester | EOL-06 |
| Étiquette générée uniquement si PASS | Pas d'étiquette sur pièce mauvaise | EOL-07 |

L'empreinte SHA-256 de la recette est **enregistrée** à chaque essai (traçabilité) et comparée à celle du dernier contrôle des pièces maîtres : changer la recette oblige à refaire ce contrôle. Elle **n'est pas comparée à une liste de recettes validées**. Le contrôle des pièces maîtres peut aussi être désactivé dans la recette (`masters.required`).

**Traçabilité** (`station/storage.py`, EOL-06) : chaque essai crée une ligne `test_run` (n° de série, date et heure, poste, opérateur, version logicielle, identifiant, révision et empreinte de la recette, mode d'appui, verdict, cause de rejet, temps de cycle) et une ligne `measurement` par grandeur (code ADC brut, valeur, unité, limites USL, AL et basse, résultat). Les contrôles de pièces maîtres vont dans `master_check`, avec le `run_id` de l'essai et les valeurs mesurées. L'étiquette **DataMatrix** (`station/label.py`, EOL-07) contient n° de série, référence, date, poste et verdict.

## 6. Plan de surveillance

Le plan de surveillance (*control plan*) dit, pour chaque caractéristique : quoi contrôler, comment, à quelle fréquence, où l'enregistrer et que faire en cas d'écart.

| Caractéristique | Spécification | Moyen / méthode | Taille, fréquence | Enregistrement | Plan de réaction |
|---|---|---|---|---|---|
| R_on UP et DOWN à 0,98 N | ≤ AL 146,4 Ω (USL 150 Ω) | Poste EOL, actionneur, mesure interne lue par UDS | 100 % | `measurement` | FAIL ; pièce isolée en bac rouge (P) |
| R_off UP et DOWN | ≥ 100 kΩ | Poste EOL, au repos | 100 % | `measurement` | FAIL ; pièce isolée (P) |
| Cohérence trame CAN | Un seul bouton actif, celui demandé | Séquence | 100 % | `fail_cause` | FAIL |
| Codes défaut | Aucun DTC | UDS 0x19 | 100 % | `fail_cause` | FAIL |
| Version logicielle | = `PDL-1.0.0` (recette) | UDS 0x22 | 100 % | `test_run.sw_version` | FAIL ; alerter le responsable (P) |
| Étiquette | Seulement si PASS | Séquence | 100 % | Fichier SVG | Pas d'étiquette |
| Pièces maîtres bonne (≈ 140 Ω) et mauvaise (≈ 156 Ω) | Verdict attendu | Poste EOL, `run_master` | 1 de chaque, chaque jour (fréquence à justifier par l'historique de dérive) | `master_check` (valeurs + `run_id`) | Poste bloqué ; recherche de cause ; **re-test des pièces produites depuis le dernier contrôle maître conforme** (P) |
| Stabilité du moyen | Pièce maître dans les limites I-MR | Carte I-MR, règle 1 | 5 mesures par jour | Étude `studies/` ; en production (P) | Arrêt, contrôle de l'actionneur, requalification (P) |
| Force de l'actionneur | 0,98 N, σ_F ≤ 0,02 N (valeur de calcul de la bande de garde) | Étalonnage du capteur de force (P) | À définir (P) | Certificat (P) | Réglage, analyse d'impact sur les pièces testées (P) |
| Recette | Version validée | Revue de la révision et de l'empreinte (P) | À chaque changement | `recipe_id`, `recipe_rev`, `recipe_hash` | Retour à la version validée (P) |
| Temps de cycle | ≤ 15 s | Chronométrage par le poste | 100 % | `test_run.cycle_s` | Analyse si dépassement (P) |
| Essais ERROR et BLOCKED | Aucun | Revue de la base | Chaque équipe (P) | `test_run.verdict` | Re-test de la pièce ; analyse de la cause si répétitif (P) |

## 7. Maintenance du poste (P)

Plan à écrire et à appliquer sur un vrai poste :

| Élément | Mode de défaillance | Action préventive (P) |
|---|---|---|
| Actionneur et capteur de force | Dérive, surcharge brutale, blocage | Étalonnage périodique du capteur de force, contrôle de la consigne |
| Doigt d'appui | Déformation | Contrôle visuel |
| Connecteur et pointes de contact | Encrassement | Nettoyage |
| Base de données | Perte d'écriture | Sauvegarde, alerte si une écriture échoue |

## 8. Limites

Le projet est une **simulation** : pas de pièce, d'opérateur ni d'actionneur réels. Les tolérances (USL 150 Ω, R_off 100 kΩ, σ_F) et les modèles sont des hypothèses (doc 01 §3) ; les seuils MSA viennent de sources secondaires, à vérifier dans les manuels AIAG et VDA 5. Les procédures marquées (P) restent à écrire et à appliquer sur une vraie ligne. Les chiffres cités sont ceux de `studies/results/summary.json` (graine 2026).
