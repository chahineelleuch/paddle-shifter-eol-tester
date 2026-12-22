# 02 — Architecture

> Référence des exigences : [01_cahier_des_charges.md](01_cahier_des_charges.md).

## 1. Vue d'ensemble

Trois sous-systèmes logiciels tournent dans le même processus Python. Ils communiquent comme sur une vraie ligne : par un **bus CAN virtuel** (interface `virtual` de python-can, qui fonctionne en mémoire, sous Windows comme sous Linux).

```mermaid
flowchart LR
  subgraph ACT[Appui]
    OP[Opérateur simulé<br/>force aléatoire]
    AC[Actionneur simulé<br/>force contrôlée]
  end
  subgraph DUT[Module palettes simulé]
    P["Pastille carbone R(F)"] --> M["Pont R_PU + ADC 12 b"]
    M --> FW[Logique module<br/>seuils, anti-rebond, DTC]
    FW --> SRV[Serveur UDS + trames CAN]
  end
  subgraph EOL[Poste EOL]
    SEQ[Séquenceur] --> CLI[Client UDS]
    SEQ --> DEC[Décision à bande de garde]
    DEC --> DB[(SQLite)]
    DEC --> LBL[Étiquette DataMatrix]
  end
  OP -- F(t) --> P
  AC -- F(t) --> P
  SRV <-- CAN virtuel --> CLI
```

**Règle de dépendance (LOG-02).** `core/` ne dépend de rien d'autre que numpy et scipy. `protocol.py` (contrat d'interface : trame d'état, DID, codage de la résistance) ne dépend de rien. `dut/` utilise `core/` et `protocol.py` ; `station/` utilise `core/` et `protocol.py`, **jamais `dut/`**. `transport/`, `dut/node.py` et `station/` utilisent python-can. Pour passer au matériel réel (LOG-07), il faut remplacer l'interface `virtual` par un adaptateur USB-CAN (`transport/bus.py`), écrire un vrai `Prompter` (écran opérateur ou commande de l'actionneur) et mettre dans `protocol.py` les vraies trames et les vrais DID du module.

## 2. Arborescence du dépôt

```
paddle-shifter-eol-tester/
├── README.md / README.fr.md  # présentation (anglais / français)
├── pyproject.toml            # dépendances, outils (ruff, pytest)
├── recipes/
│   └── paddle_v1.yaml        # limites, paramètres de séquence (EOL-05)
├── src/eol_twin/
│   ├── core/                 # pur calcul, testable seul
│   │   ├── contact.py        # modèle pastille R(F) (DUT-01)
│   │   ├── adc.py            # ADC : offset, gain, INL, bruit, quantification (DUT-02)
│   │   ├── chain.py          # pont ratiométrique, conversion code → Ω
│   │   ├── decision.py       # bande de garde, verdict (EOL-04)
│   │   └── msa/              # type1.py, linearity.py, grr_anova.py, attribute.py, spc.py
│   ├── protocol.py           # contrat module ↔ poste : trame PADDLE_STATUS, DID, codage uint32
│   ├── dut/
│   │   ├── module.py         # logique module : seuils, hystérésis, anti-rebond, DTC, défauts injectés (DUT-07)
│   │   ├── node.py           # nœud CAN : trame d'état périodique, service UDS sur ISO-TP
│   │   └── uds_server.py     # services 0x10, 0x22, 0x19, 0x14, 0x3E (DUT-05)
│   ├── transport/
│   │   └── bus.py            # fabrique de bus python-can (virtuel ou réel)
│   ├── station/
│   │   ├── sequence.py       # séquence de test, détrompeurs (EOL-01..03, EOL-08)
│   │   ├── uds_client.py     # udsoncan + can-isotp
│   │   ├── recipe.py         # lecture YAML + empreinte SHA-256 (EOL-05)
│   │   ├── storage.py        # SQLite, contrôle pièces maîtres du jour (EOL-06, EOL-08)
│   │   └── label.py          # DataMatrix + aperçu SVG (EOL-07)
│   ├── actuation.py          # opérateur simulé, actionneur simulé (EOL-09)
│   ├── simulation.py         # assemblage d'une ligne virtuelle (module + poste + appui)
│   └── experiments.py        # études MET-02..09, budget d'incertitude (GUM, Monte Carlo)
├── studies/
│   ├── run_all.py            # toutes les études MET, figures et summary.json
│   └── demo_station.py       # démonstration : un cycle bon, un cycle défaillant
├── tests/                    # pytest : unitaires, intégration, référence MSA, démo
├── docs/                     # 01..07 + img/
└── .github/workflows/ci.yml
```

## 3. Modèle de la chaîne de mesure

### 3.1 Pastille (H-06, H-07)

$$R_{on}(F) = R_0\left(\frac{F}{F_0}\right)^{-n} + R_s,\qquad F_0 = 0{,}98\ \text{N}$$

- R₀ : résistance à la force de référence, tirée par pièce selon une loi log-normale (dispersion du lot).
- n : exposant de force. La théorie de Holm donne 1/2 (plastique) et 1/3 (élastique). Le modèle prend n = 0,5 en moyenne (écart-type 0,05 entre pièces).
- R_s : résistance série des pistes, sans dépendance à la force.
- Sous un seuil de force F_min, le contact est ouvert (R = ∞), avec un rebond simulé à la fermeture.

Aucune valeur de fabricant n'existe pour ces paramètres. Ce sont des hypothèses, définies dans `core/contact.py`. L'effet de n = 1 sur la bande de garde est calculé dans docs/03 §4.

### 3.2 Mesure interne au module (H-03)

Montage ratiométrique : R_PU entre VDD et l'entrée de l'ADC, pastille entre l'entrée et la masse. L'ADC est référencé sur VDD.

$$N = \operatorname{round}\!\left(2^{12}\,\frac{R}{R + R_{PU}}\,(1+\varepsilon_g) + N_{off} + \mathrm{INL}(N) + \text{bruit}\right)
\qquad\Rightarrow\qquad
\hat R = R_{PU,nom}\,\frac{N}{2^{12} - N}$$

La convention exacte du pleine-échelle (2¹² ou 2¹² − 1) dépend du microcontrôleur : à vérifier dans la datasheet si on passe au matériel. VDD s'annule. Il reste la tolérance et la dérive de R_PU, et les erreurs de l'ADC.

**Ordre de grandeur de la résolution** (calcul, H-03) :

$$\frac{dR}{dN} = \frac{(R+R_{PU})^2}{R_{PU}\,2^{12}} \approx 0{,}32\ \Omega/\text{LSB à } 150\ \Omega$$

Cela respecte MET-01 (≤ 7,5 Ω) avec une large marge. Le budget complet est traité dans 03.

**Pourquoi R_PU = 1 kΩ :** à 150 Ω, cette valeur garde une bonne sensibilité tout en limitant le courant dans la pastille à environ 3 mA sous 3,3 V (calcul). Le courant admissible par la pastille est inconnu : la valeur reste un paramètre. Compromis chiffré : avec R_PU = 1 kΩ, la résolution vaut 0,32 Ω/pas à 150 Ω et 2,5 kΩ/pas à 100 kΩ ; avec R_PU = 150 Ω, on gagnerait en résolution à 150 Ω (0,15 Ω/pas) mais on perdrait presque toute sensibilité au repos (une fuite de 100 kΩ serait à quelques pas de la pleine échelle) et le courant serait presque multiplié par 4 (environ 11 mA).

## 4. Interfaces

### 4.1 Matrice CAN (fictive, H-01)

| Trame | ID | Période | Contenu |
|---|---|---|---|
| `PADDLE_STATUS` | 0x3A0 | 20 ms et à chaque changement | octet 0 : bit0 UP, bit1 DOWN ; octet 1 : compteur ; octet 7 : somme de contrôle |
| Requête UDS (physique) | 0x7E0 | — | ISO-TP (ISO 15765-2) |
| Réponse UDS | 0x7E8 | — | ISO-TP |

### 4.2 Identifiants UDS (DUT-05)

| DID | Donnée | Format | Remarque |
|---|---|---|---|
| 0xF18C | N° de série du module | ASCII, 10 car. | DID standard ISO 14229-1 (à vérifier) |
| 0xF195 | Version logicielle fournisseur | ASCII | DID standard ISO 14229-1 (à vérifier) |
| 0xFD01 | Résistance mesurée UP | uint32, 0,1 Ω/bit, 0xFFFFFFFF = ouvert | Plage spécifique fournisseur (à vérifier). uint32 et non uint16 : il faut lire jusqu'à ≥ 100 kΩ pour le contrôle au repos (H-05) ; un test a montré qu'en uint16 une fuite de 20 kΩ était lue « ouvert » et la pièce passait |
| 0xFD02 | Résistance mesurée DOWN | idem | idem |
| 0xFD11 / 0xFD12 | Code ADC brut UP / DOWN | uint16 | pour les études de biais et de linéarité |

### 4.3 Recette (EOL-05)

Les limites et les délais sont dans [`recipes/paddle_v1.yaml`](../recipes/paddle_v1.yaml). La limite d'acceptation se calcule à la lecture : AL = `r_on_usl_ohm` − `guard_band_ohm` = 146,4 Ω (`core/decision.py`). L'empreinte SHA-256 du fichier est calculée par `station/recipe.py` et enregistrée avec chaque essai.

**Remarque :** le mode d'appui (manuel ou actionneur) **ne figure pas dans la recette**. En simulation, il est choisi par l'objet `SimulatedHands` (`simulation.py`), selon qu'on lui passe un `ManualOperator` ou un `ForceActuator` (`actuation.py`, consigne 0,98 N, écart-type 0,02 N). Le mode utilisé est enregistré dans la colonne `test_run.mode`.

### 4.4 Base de données (EOL-06)

```
part(serial PK, part_number, first_seen)
test_run(id PK, serial, ts, station, operator, sw_version, recipe_id, recipe_rev, recipe_hash,
         mode, verdict, fail_cause, cycle_s)
measurement(id PK, run_id FK → test_run.id, name, raw_code, value, unit, usl, al, lsl, pass)
master_check(id PK, ts, day_local, station, master_serial, expected, result,
             run_id FK → test_run.id, r_up, r_down)
```

Schéma défini dans `station/storage.py`, avec contrôle des clés étrangères activé (`PRAGMA foreign_keys = ON`). Les dates sont en ISO 8601 (UTC, à la milliseconde) ; le jour du contrôle des pièces maîtres est le jour **local** de l'usine (`day_local`). Une ligne `measurement` par grandeur : `R_off_UP`, `R_off_DOWN` (limite basse `lsl`), `R_on_UP`, `R_on_DOWN` (limites `usl` et `al`). Le détrompeur EOL-08 lit `master_check` : il faut, le jour même et sur ce poste, une pièce maître bonne trouvée PASS **et** une pièce maître mauvaise trouvée FAIL (`Storage.masters_ok_today`). Le **dernier** contrôle de chaque type compte, et son essai (`run_id` → `test_run.recipe_hash`) doit porter l'empreinte de la recette en cours. Ces lignes sont écrites par `EolStation.run_master()`, qui fait passer la pièce maître dans la vraie séquence, vérifie que son numéro de série est enregistré dans la recette et stocke les valeurs mesurées et le `run_id`. `Storage.master_history()` fournit les valeurs de la pièce maître bonne pour la carte I-MR.

Verdicts de `test_run` : `PASS`, `FAIL` (pièce mauvaise), `ERROR` (essai non concluant : erreur de diagnostic, trames d'état perdues, étiquette non écrite ; la pièce doit être retestée) et `BLOCKED` (poste bloqué par le détrompeur ; numéro de série vide, car la pièce n'a pas été lue).

## 5. Séquence de test (EOL-01..03)

```mermaid
stateDiagram-v2
  [*] --> CheckMasters
  CheckMasters --> Record: BLOCKED (contrôle maître du jour absent, KO ou autre recette)
  CheckMasters --> Identify: OK (ou essai d'une pièce maître)
  Identify --> CheckSW: n° de série lu et valide
  Identify --> Record: FAIL (pas de réponse, n° de série invalide)
  CheckSW --> CheckDTC: version = recette
  CheckSW --> Record: FAIL (mauvaise version)
  CheckDTC --> MeasureRest: aucun DTC, session étendue
  CheckDTC --> Record: FAIL (DTC présent)
  MeasureRest --> PressUp: R_off ≥ min, aucun bouton actif
  MeasureRest --> Record: FAIL (R_off trop bas, état repos non atteint)
  PressUp --> PressDown: trame UP seule stable ≥ 50 ms, R_on ≤ AL, relâché
  PressUp --> Record: FAIL (délai, UP et DOWN ensemble, R_on > AL)
  PressDown --> Verdict: trame DOWN seule stable ≥ 50 ms, R_on ≤ AL, relâché
  PressDown --> Record: FAIL (délai, UP et DOWN ensemble, R_on > AL)
  Verdict --> Label: PASS
  Label --> Record: étiquette écrite (ERROR si l'écriture échoue)
  Record --> [*]: retour en session par défaut, une ligne test_run
```

À toute étape après l'identification, une erreur de diagnostic (réponse négative UDS, délai UDS, réponse mal formée, erreur CAN) ou la perte des trames `PADDLE_STATUS` pendant plus de `status_timeout_s` mène à `Record` avec le verdict `ERROR`. Une erreur interne inattendue est elle aussi enregistrée (`ERROR`) avant d'être relancée. Pendant les attentes, le poste envoie *TesterPresent* (0x3E) toutes les 2 s pour garder la session étendue (temporisation S3 d'un vrai calculateur, à vérifier dans ISO 14229-2).

## 6. Pile logicielle

| Rôle | Choix | Version vérifiée | Raison |
|---|---|---|---|
| Langage | Python | ≥ 3.10 (testé en 3.13) | Bibliothèques CAN, UDS et statistiques disponibles |
| Bus CAN | python-can (LGPL-3.0) | 4.7.0 (≥ 4.4.2 exigé : 4.4.0 casse la suite) | Interface `virtual`, et adaptateurs réels plus tard |
| Transport UDS | can-isotp | 2.0.7 (≥ 2.0.4 exigé : 2.0.0 à 2.0.3 bloquent à l'arrêt) | ISO 15765-2 en pur Python |
| Client UDS | udsoncan | 1.26.1 (licence MIT) | Client UDS mature |
| Calcul | numpy, scipy | voir `requirements-lock.txt` | Modèles, Monte Carlo, ANOVA |
| Vérification des tests | pandas, statsmodels (dépendances de développement) | idem | Contrôle croisé de l'ANOVA |
| Figures | matplotlib | — | Figures de la documentation |
| Étiquette | ppf.datamatrix (pur Python, MIT) | 0.2 | Pas de DLL à installer sous Windows |
| Tests et qualité | pytest, ruff | — | CI GitHub Actions |

## 7. Stratégie de test

| Niveau | Exemple | Exigence |
|---|---|---|
| Unitaire `core/` | Inversion code → Ω exacte sans erreur d'ADC ; bande de garde ; Cg/Cgk sur un jeu connu | DUT-01/02, EOL-04 |
| Référence MSA | Les carrés moyens de l'ANOVA sont comparés à ceux de statsmodels | LOG-03 |
| Intégration | Séquence complète sur bus virtuel : pièce bonne → PASS et étiquette ; contact à résistance trop élevée → FAIL, cause « R_on > AL » ; bouton collé → FAIL sur le DTC ; piste court-circuitée → FAIL au repos | EOL-01..08 |
| Chemins d'erreur | Réponse négative ou module muet en cours d'essai → ERROR enregistré ; n° de série hostile → FAIL sans fichier écrit ; pièces maîtres réelles (`tests/test_robustness.py`) | EOL-03, EOL-06, EOL-08 |
| Campagne courte en CI | `python studies/run_all.py --quick` (toutes les études en version courte, graine fixe) puis `python studies/demo_station.py` (un cycle bon, un cycle défaillant) | LOG-04/05 |

## 8. Évolution vers le matériel (LOG-07, hors périmètre actuel)

Microcontrôleur avec contrôleur CAN intégré + transceiver CAN, pastille réelle sur circuit imprimé, capteur de force. Le firmware du module reprend la logique de `dut/module.py`. Côté poste : adaptateur USB-CAN au lieu de `virtual` (`transport/bus.py`), un vrai `Prompter` (écran opérateur ou commande de l'actionneur) et les vraies définitions de `protocol.py`. Références des composants à choisir et à vérifier dans la datasheet le moment venu.

**Périmètre sécurité.** La logique du poste n'est **pas** une fonction de sécurité et ne doit pas en tenir lieu. Un actionneur réel (vérin ou moteur qui appuie sur la pièce, près des mains de l'opérateur) exigerait sa propre analyse de sécurité machine, par exemple selon ISO 13849-1 et IEC 60204-1 (à vérifier dans les normes) : protecteurs, arrêt d'urgence, commande bimanuelle ou barrière immatérielle.
