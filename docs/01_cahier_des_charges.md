# 01 — Cahier des charges

> Projet : poste de test fin de ligne (EOL) simulé pour un module de palettes au volant. Les valeurs marquées **(H-xx)** sont des hypothèses de projet, et non des données Valeo. Elles sont regroupées au §3 ; les limites et les délais sont dans la recette, les paramètres des modèles dans le code.

## 1. Contexte

**Origine.** Projet personnel qui fait suite à mon stage de 2026 chez Valeo (Tunisie), sur une ligne de commandes au volant. Sur cette ligne, chaque palette au volant passe sur un poste de test fin de ligne (EOL, *End-of-Line*) :

1. l'opérateur branche la palette sur le poste ;
2. il appuie sur la palette « haut », puis sur la palette « bas » ;
3. l'écran du PC affiche bon ou mauvais ;
4. si la pièce est bonne, une imprimante sort une étiquette code-barres que l'opérateur colle sur la pièce.

**Ce que j'ai fait pendant le stage.** Le test reposait sur un appui manuel. J'ai lu la résistance de la palette appuyée avec un montage simple : pont diviseur avec R = 220 Ω, ADC (*Analog-to-Digital Converter*, convertisseur analogique-numérique) 12 bits d'un microcontrôleur, et correction sur 2 points par rapport à un multimètre portable. C'était mon montage, pas celui du poste : le critère réel du poste de l'usine ne m'est pas connu. En relisant ce montage après le stage, j'y ai trouvé quatre limites :

- le multimètre servant d'étalon était trop peu précis pour la précision que je visais alors ;
- je n'avais fait aucune étude MSA (*Measurement System Analysis*, analyse du système de mesure) ;
- il n'y avait ni règle de décision bon/mauvais, ni traçabilité ;
- je n'avais pas vu que la mesure dépend de la force d'appui.

**Ce que l'on sait de la pièce** (souvenirs du stage et sources publiques) :

| Élément | Information | Statut |
|---|---|---|
| Interface électrique | La palette contient un module électronique relié en **CAN** (*Controller Area Network*, bus série de la voiture) | Souvenir du stage, non vérifié : hypothèse de travail H-01. La méthode métrologique ne dépend pas du bus |
| Technologie des boutons | Contact par **pastille carbone/graphite sur piste de circuit imprimé** (comme une télécommande). Résistance infinie au repos, qui chute à l'appui | Souvenir du stage |
| Ordre de grandeur | Pastille carbone : **< 150 Ω sous une charge de 100 g**. Carbone imprimé : < 800 Ω sous 300 g | [Diamond HMI, *Rubber keypad design guide*, 2025](https://www.diamondhmi.co.uk/wp-content/uploads/2025/10/Rubber-keypad-design-guide-2025.pdf) |
| Tolérance, temps de cycle, contenu de l'étiquette | Inconnus | H-04 à H-09 |

**Problème.** La grandeur étudiée ici, la résistance de contact de la pastille appuyée, **dépend de la force d'appui**. Pour un contact, la théorie de Holm donne une résistance de constriction R ∝ F^(−1/2) en déformation plastique et R ∝ F^(−1/3) en déformation élastique (R. Holm, *Electric Contacts*, 4e éd., 1967). Avec un appui manuel, la force n'est pas maîtrisée. La mesure risque donc de mesurer l'opérateur plutôt que la pièce.

**Finalité.** Concevoir et simuler un poste EOL qui :

- mesure la résistance de contact de chaque palette ;
- décide bon/mauvais avec une règle de décision maîtrisée (bande de garde) ;
- vérifie par une étude MSA simulée si la mesure est capable ;
- dimensionne les moyens nécessaires : appui manuel ou actionneur à force contrôlée.

## 2. Principe retenu

```
 Opérateur simulé ──force F(t)──►┌───────── Module palettes simulé (DUT) ─────────┐
 ou actionneur simulé            │ pastille carbone R(F) ─► rappel R_PU ─► ADC 12 b │
                                 │ anti-rebond, seuils, DTC, serveur UDS           │
                                 └───────────────┬────────────────────────────────┘
                                                 │ CAN virtuel (python-can)
                                 ┌───────────────┴────────────────────────────────┐
                                 │ Poste EOL : séquence de test, client UDS,       │
                                 │ décision à bande de garde, SQLite, étiquette    │
                                 └───────────────┬────────────────────────────────┘
                                                 │ mêmes modèles
                                 ┌───────────────┴────────────────────────────────┐
                                 │ Études : budget d'incertitude (GUM + Monte      │
                                 │ Carlo), Type 1, linéarité, R&R, PFA/PFR, SPC   │
                                 └────────────────────────────────────────────────┘
```

Le poste ne met **pas de pointes de mesure sur les pistes**. Comme sur un vrai module CAN, c'est le microcontrôleur du module qui mesure la pastille, à travers une résistance de rappel et son ADC (*Analog-to-Digital Converter*, convertisseur analogique-numérique). Le poste lit le résultat par **UDS** (*Unified Diagnostic Services*, ISO 14229-1, protocole de diagnostic automobile) et vérifie les trames fonctionnelles des boutons. La chaîne de mesure étudiée va donc de la pastille jusqu'à la valeur lue par le poste.

## 3. Hypothèses de projet

| ID | Hypothèse | Valeur par défaut | Justification ou source |
|---|---|---|---|
| H-01 | Le module communique en CAN classique | 500 kbit/s, identifiants fictifs | Débit courant dans l'habitacle. Valeur paramétrable |
| H-02 | Deux boutons (UP, DOWN), chacun avec une pastille carbone sur sa piste | — | Souvenir du stage |
| H-03 | Mesure interne au module | Pont ratiométrique R_PU = 1 kΩ vers VDD, ADC 12 bits référencé sur VDD | Hypothèse de conception (voir 02_architecture). Ratiométrique, donc VDD s'annule |
| H-04 | Limite haute de la résistance appuyée | **USL = 150 Ω à F_test = 0,98 N (100 g)** | Ordre de grandeur du guide fabricant. Limite **unilatérale** : seule une résistance trop élevée est un défaut |
| H-05 | Limite basse de la résistance au repos | R_off ≥ 100 kΩ | Hypothèse. Détecte une piste polluée ou un court-circuit |
| H-06 | Modèle de la pastille | R(F) = R₀·(F/F₀)^(−n) + R_s, avec n ∈ [0,3 ; 1] | Forme inspirée de Holm. Paramètres à identifier, aucune valeur de fabricant connue |
| H-07 | Dispersion entre pièces | Lot simulé log-normal | Hypothèse, paramètres dans `core/contact.py` (`LotParams`) |
| H-08 | Appui manuel | Force aléatoire log-normale ; trois opérateurs de force moyenne 1,0 / 2,0 / 3,5 N, dispersion 35 % | Hypothèse, c'est le facteur étudié |
| H-09 | Temps de cycle cible | ≤ 15 s du branchement à l'étiquette | Ordre de grandeur d'un poste manuel |
| H-10 | Étiquette | DataMatrix : n° de série, référence, date et heure, n° de poste, verdict | Contenu générique, format OEM inconnu |

Si une hypothèse change, il faut relancer les études (`python studies/run_all.py`).

## 4. Exigences

Méthodes de vérification : **T** test automatique, **S** simulation ou étude statistique, **A** analyse ou calcul, **I** inspection ou revue.

### 4.1 Module simulé (DUT, *Device Under Test*)

| ID | Exigence | Vérif. |
|---|---|---|
| DUT-01 | Modéliser R(F) de chaque pastille (H-06), avec dispersion entre pièces (H-07) | T |
| DUT-02 | Modéliser la chaîne de mesure interne : R_PU (tolérance, coefficient de température), erreurs de l'ADC (offset, gain, non-linéarité, bruit, quantification) | T |
| DUT-03 | Détecter l'appui par seuil avec hystérésis et anti-rebond (temps de stabilité paramétrable) | T |
| DUT-04 | Émettre une trame CAN d'état des boutons, périodique et à chaque changement d'état | T |
| DUT-05 | Répondre en UDS : session de diagnostic (0x10), lecture par identifiant (0x22) du n° de série, de la version logicielle et de la résistance mesurée de chaque bouton, lecture des défauts (0x19), présence du testeur (0x3E). Identifiants de données (DID) standard ou spécifiques fournisseur : plages à vérifier dans ISO 14229-1 | T |
| DUT-06 | Lever un code défaut (DTC, *Diagnostic Trouble Code*) si un bouton est vu appuyé à la mise sous tension (bouton collé) | T |
| DUT-07 | Permettre l'injection de défauts : contact à résistance trop élevée, piste polluée, court-circuit, bouton collé, perte de communication CAN | T |

### 4.2 Poste EOL

| ID | Exigence | Vérif. |
|---|---|---|
| EOL-01 | Enchaîner la séquence : lecture du n° de série → vérification de la version logicielle et des DTC → mesure au repos → invite UP → mesure UP → invite DOWN → mesure DOWN → relâché → verdict | T |
| EOL-02 | Vérifier la **cohérence fonctionnelle** : pendant l'appui UP, la trame CAN indique UP et seulement UP, et inversement pour DOWN | T |
| EOL-03 | Délai maximal par étape (5 s par défaut) et abandon propre, cause enregistrée. Verdicts : PASS, FAIL (pièce mauvaise), ERROR (essai non concluant : erreur de diagnostic, trames d'état perdues ; pièce à retester), BLOCKED (poste bloqué par le détrompeur) | T |
| EOL-04 | Décision avec **bande de garde** : bon si R_on ≤ AL, où AL = USL − U (U : incertitude élargie du processus de mesure, k = 2), et R_off ≥ 100 kΩ | T, A |
| EOL-05 | Limites lues dans un **fichier recette versionné** (YAML), dont l'empreinte (hash) est enregistrée avec chaque essai | T |
| EOL-06 | Enregistrer **chaque** essai dans SQLite, y compris en cas d'erreur en cours d'essai : n° de série, date et heure, poste, opérateur, versions (logiciel, recette), valeurs brutes et converties, verdict, cause de rejet | T |
| EOL-07 | Générer l'étiquette DataMatrix **uniquement si la pièce est bonne**, avec aperçu en image (sans imprimante) | T |
| EOL-08 | **Détrompeur** (*poka-yoke*) : le poste refuse de tester si la vérification quotidienne sur pièces maîtres (une bonne, une mauvaise, enregistrées par numéro de série dans la recette) est absente ou en échec. Le **dernier** contrôle du jour fait foi, et il doit avoir été fait avec la recette en cours. Les pièces maîtres passent la **vraie séquence** (`run_master`) et leurs valeurs sont enregistrées | T |
| EOL-09 | Mode d'appui sélectionnable : manuel simulé (H-08) ou actionneur à force contrôlée simulé | T |
| EOL-10 | Temps de cycle simulé ≤ 15 s (H-09) en fonctionnement normal. Les délais par étape ne bornent pas le pire cas (un PASS très lent peut atteindre environ 28 s) : à traiter par une limite de cycle globale sur un vrai poste | S |

### 4.3 Métrologie

Les seuils viennent de l'AIAG MSA 4e éd. (2010), de VDA 5 (2021) et de la brochure Bosch n° 10, lus dans des sources secondaires, donc à vérifier dans les manuels. Les formules pour une limite unilatérale (H-04) sont **à vérifier dans VDA 5**. Par défaut, on prend T = USL − 0 = 150 Ω, puisque la borne basse naturelle d'une résistance est 0 Ω.

| ID | Exigence | Cible | Vérif. |
|---|---|---|---|
| MET-01 | Résolution de la valeur lue par le poste | ≤ 5 % de T, soit ≤ 7,5 Ω | A |
| MET-02 | Budget d'incertitude de la chaîne interne au module, par la méthode GUM (JCGM 100) et par Monte Carlo (JCGM 101, ≥ 10⁵ tirages), avec comparaison des deux | Écart GUM/MC documenté | A, S |
| MET-03 | Étude **Type 1** sur résistances de référence simulées (50 répétitions) | Cg ≥ 1,33 et Cgk ≥ 1,33 | S |
| MET-04 | Étude de **linéarité et biais** sur 5 points (≈ 30 à 170 Ω) | Pente et biais non significatifs (p > 0,05). Voir docs/04, remarque 2 | S |
| MET-05 | Étude **R&R** (répétabilité et reproductibilité) par ANOVA : 10 pièces × 3 opérateurs × 3 répétitions, **en appui manuel puis avec actionneur** | %GRR (rapporté à la tolérance) ≤ 10 % acceptable, 10 à 30 % conditionnel, > 30 % refusé. ndc ≥ 5 | S |
| MET-06 | Quantifier la part de la **force d'appui** dans la variance totale. Donner la répétabilité de force que doit tenir un actionneur, **cohérente avec la bande de garde** (EOL-04) | Valeur chiffrée et justifiée : σ_F ≤ 0,02 N (`SIGMA_F_REQ_N`) | S, A |
| MET-07 | Simuler les risques de décision : fausse acceptation (PFA) et faux rejet (PFR), avec et sans bande de garde | **Part des pièces mauvaises acceptées ≤ 1 %** (PFA conditionnelle, cible de projet). La PFA inconditionnelle (critère de 2 % d'ANSI/NCSL Z540.3, norme d'étalonnage) est rapportée mais ne discrimine rien quand il y a peu de pièces mauvaises. PFR rapporté | S |
| MET-08 | Carte de contrôle I-MR des pièces maîtres sur une campagne simulée (dérive de la force de l'actionneur) | Détection de la dérive avant qu'une pièce mauvaise soit acceptée | S |
| MET-09 | Étude d'accord par attributs sur la décision bon/mauvais (pièces bonnes, mauvaises et limites) | Efficacité ≥ 90 %, taux de manqués ≤ 2 %, fausses alarmes ≤ 5 % | S |

### 4.4 Logiciel et dépôt

| ID | Exigence | Vérif. |
|---|---|---|
| LOG-01 | Python ≥ 3.10, exécutable sous Windows et Linux, dépendances bornées et testées (`pyproject.toml`) et versions de référence figées (`requirements-lock.txt`) | T (CI) |
| LOG-02 | Le cœur de calcul (modèles, conversions, statistiques) est indépendant du bus CAN et de l'interface : testable seul | I |
| LOG-03 | Tests automatiques (pytest), dont des tests de référence des statistiques MSA contre des valeurs publiées ou contre un autre logiciel | T |
| LOG-04 | Intégration continue GitHub Actions : lint, tests, exécution d'une campagne courte | T |
| LOG-05 | Graine aléatoire fixée et enregistrée : toute figure de la documentation est reproductible à l'identique | T |
| LOG-06 | Aucun secret ni fichier `.env` dans le dépôt. Aucun document, photo ou valeur interne Valeo | I |
| LOG-07 | Architecture prête pour un matériel réel ultérieur (microcontrôleur avec contrôleur CAN intégré + transceiver CAN, pastille réelle sur circuit imprimé, capteur de force) : changent la couche de transport (`transport/bus.py`), l'implémentation du `Prompter` (écran ou actionneur) et les définitions réelles de `protocol.py`. Le poste n'importe pas le simulateur | I |

## 5. Hors périmètre

- Réalisation matérielle (l'architecture la permet, LOG-07).
- Mesure de la courbe effort-course et du ressenti tactile.
- LIN, CAN FD, sécurité fonctionnelle (ISO 26262), flashage du module.
- Toute donnée réelle Valeo : valeurs, plans, format d'étiquette, interface MES (*Manufacturing Execution System*).

## 6. Glossaire

| Sigle | Signification |
|---|---|
| ADC | *Analog-to-Digital Converter*, convertisseur analogique-numérique |
| AL | *Acceptance Limit*, limite d'acceptation (tolérance réduite de la bande de garde) |
| AMDEC | Analyse des modes de défaillance, de leurs effets et de leur criticité (FMEA en anglais) |
| ANOVA | *Analysis of Variance*, analyse de la variance |
| CAN | *Controller Area Network*, bus de communication embarqué |
| Cg / Cgk | Indices de capabilité d'un moyen de mesure (étude Type 1) |
| CI | *Continuous Integration*, intégration continue |
| DID | *Data Identifier*, identifiant d'une donnée lisible en UDS |
| DTC | *Diagnostic Trouble Code*, code défaut |
| DUT | *Device Under Test*, pièce testée |
| EOL | *End-of-Line*, test fin de ligne |
| GRR | *Gauge Repeatability and Reproducibility*, répétabilité et reproductibilité |
| GUM | *Guide to the Expression of Uncertainty in Measurement* (JCGM 100) |
| I-MR | Carte de contrôle des valeurs individuelles et des étendues mobiles |
| MSA | *Measurement System Analysis*, analyse du système de mesure |
| ndc | *Number of Distinct Categories*, nombre de catégories distinctes |
| PFA / PFR | Probabilité de fausse acceptation / de faux rejet |
| SPC | *Statistical Process Control*, maîtrise statistique des procédés |
| TUR | *Test Uncertainty Ratio*, rapport entre la tolérance et l'incertitude de l'étalon |
| UDS | *Unified Diagnostic Services*, ISO 14229-1 |
| USL | *Upper Specification Limit*, limite haute de tolérance |
