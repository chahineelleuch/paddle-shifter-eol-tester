# 04 — Plan de validation MSA et résultats

> Sigles : MSA analyse du système de mesure ; R&R / GRR répétabilité et reproductibilité ; ANOVA analyse de la variance ; ndc nombre de catégories distinctes ; T tolérance ; USL limite haute de tolérance ; PFA / PFR probabilité de fausse acceptation / de faux rejet ; SPC maîtrise statistique des procédés ; I-MR carte des valeurs individuelles et des étendues mobiles ; Cg / Cgk indices de capabilité d'un moyen de mesure ; U_MP incertitude élargie du processus de mesure ; σ_F écart-type de la force d'appui.
>
> Exigences couvertes : MET-03 à MET-09. Source des chiffres : `studies/run_all.py` (graine 2026), [summary.json](../studies/results/summary.json). **Résultats simulés.**
> Seuils : AIAG MSA 4e éd. (2010), VDA 5 (2021), brochure Bosch n° 10 et ANSI/NCSL Z540.3, lus dans des sources secondaires, donc à vérifier dans les manuels. Convention pour une limite unilatérale : T = USL − 0 = 150 Ω (**à vérifier dans VDA 5**).

## 1. Le problème en une figure

![R(F)](img/01_resistance_vs_force.png)

À force double, la résistance d'une pastille baisse d'environ 30 % (n = 0,5). Un opérateur qui appuie à 3 N au lieu de 0,98 N lit une valeur environ 40 % plus basse que la valeur à la force de spécification.

## 2. Synthèse

| ID | Étude | Plan | Résultat | Critère | Statut |
|---|---|---|---|---|---|
| MET-03 | Type 1 | 50 répétitions sur des résistances de référence de 33, 100 et 150 Ω | Cg ≥ 82, Cgk ≥ 81. s ≈ 0,06 Ω. Biais de −0,22 à +0,31 Ω | ≥ 1,33 | Conforme (voir la remarque 1) |
| MET-04 | Linéarité et biais | 5 références × 10 | Pente 0,29 % (p ≈ 2·10⁻²²), ordonnée 0,46 Ω. Biais max 0,98 Ω | p > 0,05 | **Non conforme au critère statistique** (voir la remarque 2) |
| MET-05 | R&R par ANOVA, appui manuel | 10 pièces × 3 opérateurs × 3 essais | **%GRR = 74 %** de T. ndc = 1 | ≤ 10 % / > 30 % refusé | **Refusé** |
| MET-05 | R&R par ANOVA, actionneur | 10 pièces × 3 postes × 3 essais | **%GRR = 2,6 %** de T. ndc = 36 | ≤ 10 % | **Acceptable** |
| MET-06 | Répétabilité de force exigée | Balayage de l'écart-type de force (10 graines par point) + bande de garde (doc 03 §4) | %GRR ≤ 10 % jusqu'à σ_F = 0,05 N (médiane 7,8 %, pire cas 9,4 %). Mais la bande de garde de 3,6 Ω n'est valable que pour σ_F ≤ 0,02 N (à 0,05 N il faudrait 7,8 Ω) | Cohérence avec EOL-04 | Exigence actionneur : **σ_F ≤ 0,02 N** |
| MET-07 | Risques de décision | 4·10⁵ pièces par cas, 2 lots | Voir §4. Actionneur + bande de garde : 0,09 % de pièces mauvaises acceptées (lot dérivé), 0,4 % (lot nominal) | Pièces mauvaises acceptées ≤ 1 % | Conforme avec actionneur et bande de garde ; refusé en appui manuel (69 à 75 %) |
| MET-08 | Carte I-MR sur la pièce maître | 90 jours. La force de l'actionneur dérive de −0,5 %/jour à partir du jour 40. Répété sur 200 graines | Graine 2026 : alarme au **jour 46** (force −3 %), sans fausse alarme. Sur 200 graines : 1re alarme au jour 42 / 45 / 48 (P5 / médiane / P95) ; **13 %** des essais ont au moins une fausse alarme avant la dérive | Détection avant impact | Conforme pour cette vitesse de dérive (voir §5) |
| MET-09 | Accord par attributs | Dérivé de la simulation de risque | Actionneur avec bande de garde : efficacité 98,7 %, manqués 0,09 %, fausses alarmes 1,4 % | ≥ 90 % / ≤ 2 % / ≤ 5 % | Conforme |

Remarque 1 : Cg très élevé. Avec une limite unilatérale, on a pris T = 150 Ω, ce qui rend la tolérance très large par rapport à la répétabilité (0,06 Ω). L'étude Type 1 est donc peu discriminante ici. L'information utile est le **biais**, et l'incertitude est évaluée dans le doc 03. Les résistances de référence sont supposées parfaites : sur un vrai poste, il faudrait un « module étalon » (un module dont la pastille est remplacée par des résistances de précision commutables), avec l'incertitude et l'intervalle d'étalonnage de ces résistances, donc un TUR à justifier. Les biais affichés sont ceux du module simulé « pire cas ADC » (doc 03 §2).

Remarque 2 : linéarité. Le biais vient surtout des erreurs fixes de l'ADC simulé (offset, gain, INL au pire cas) ; la tolérance de R_PU s'y ajoute ou s'en retranche selon le module. Comme la répétabilité est excellente, même un biais de moins de 1 Ω devient statistiquement significatif. Le critère p > 0,05, pris seul, est inadapté quand la répétabilité est très bonne. Le biais est couvert par U_MP et par la bande de garde. Pour le réduire, il faudrait étalonner l'ADC de chaque module et choisir une R_PU plus précise.

## 3. R&R : appui manuel contre actionneur

![GRR](img/03_grr_manual_vs_actuator.png)

| Composante (écart-type)               | Manuel                  | Actionneur    |
| ------------------------------------- | ----------------------- | ------------- |
| Répétabilité                          | 11,3 Ω                  | 0,64 Ω        |
| Reproductibilité (opérateur ou poste) | 14,6 Ω                  | 0,04 Ω        |
| Interaction                           | 0 (regroupée, p > 0,25) | 0 (regroupée) |
| Pièces                                | 13,2 Ω                  | 16,3 Ω        |

En appui manuel, la mesure varie davantage d'un opérateur à l'autre (14,6 Ω) que d'une pièce à l'autre (13,2 Ω). L'opérateur pèse donc plus que la pièce dans le résultat.

Ce que ces chiffres doivent aux hypothèses. Les 74 % viennent directement des forces habituelles choisies pour les trois opérateurs simulés (1,0 / 2,0 / 3,5 N, H-08), qui ne sont pas mesurées. Côté actionneur, les trois postes sont identiques par construction (même consigne, aucun biais), d'où une reproductibilité quasi nulle. Avec un biais de force de −2 %, 0 et +2 % entre les postes, le %GRR simulé monte à environ 4 % : la conclusion tient, mais le chiffre de 2,6 % est un minimum.

![Balayage force](img/04_force_sd_sweep.png)

## 4. Risques de décision (MET-07)

Deux lots simulés : **nominal** (médiane R₀ = 70 Ω, 0,14 % de pièces mauvaises) et **dérivé** (médiane 100 Ω, 5,8 % de pièces mauvaises, par exemple après un changement de fournisseur de pastilles). Ces lots ne sont pas calés sur des mesures : une vraie dispersion peut être plus grande.

Quel indicateur ? La PFA inconditionnelle (pièces mauvaises acceptées parmi toutes les pièces) est bornée par la part de pièces mauvaises : sur le lot nominal, l'appui manuel passe le critère de 2 % emprunté à ANSI/NCSL Z540.3 (0,11 %) tout en acceptant 75 % des pièces mauvaises. Ce critère ne discrimine donc rien ici. Le critère retenu (MET-07) est la **part des pièces mauvaises acceptées** (PFA conditionnelle), cible ≤ 1 %, une hypothèse de projet.

| Lot | Appui | Bande de garde | PFA (inconditionnelle) | PFR | Mauvaises pièces acceptées |
|---|---|---|---|---|---|
| Nominal | Manuel | 0 | 0,11 % | 0,25 % | 75 % |
| Nominal | Actionneur | 3,6 Ω | 0,0005 % | 0,05 % | 0,4 % |
| Dérivé | Manuel | 0 | **4,1 %** | 2,2 % | **71 %** |
| Dérivé | Manuel | 3,6 Ω | 4,0 % | 2,7 % | 69 % |
| Dérivé | Actionneur | 0 | 0,22 % | 0,25 % | 3,8 % |
| Dérivé | **Actionneur** | **3,6 Ω** | **0,005 %** | **1,3 %** | **0,09 %** |

![Décision](img/05_decision_scatter.png)

Lecture des résultats :
- La bande de garde ne suffit pas en appui manuel. L'erreur manuelle est surtout un **biais vers le bas** (on appuie plus fort que 0,98 N), pas une simple dispersion.
- Avec l'actionneur, la bande de garde réduit les fausses acceptations. Elle échange une PFA de 0,22 % contre 0,005 %, au prix d'environ 1 % de faux rejets supplémentaires sur un lot dérivé. Ce compromis est explicite et se règle dans la recette.

## 5. Surveillance en production (MET-08)

![SPC](img/06_spc_master.png)

- Pièce maître « bonne » : mesurée 5 fois par jour.
- Limites calculées sur les 20 premiers jours.
- Avec la graine 2026, la dérive de force est détectée 6 jours après son début, quand la force a baissé de 3 %.
- Le résultat varie d'une graine à l'autre. Sur 200 graines, la 1re alarme tombe entre les jours 42 et 48 (P5 à P95), et 13 % des essais ont au moins une fausse alarme avant la dérive (limites estimées sur 20 points seulement). Le délai dépend surtout de la vitesse de dérive supposée (−0,5 %/jour) : une dérive plus lente est vue plus tard. L'indicateur robuste est le **décalage minimal détectable** : environ 2,7 % de force (3σ de la moyenne journalière ≈ 1,25 Ω).
- Impact sur la décision : une dérive de force de +2,7 % (on appuie plus fort) abaisse la lecture d'environ 2,0 Ω près de la limite, soit à peu près la moitié de la bande de garde, du côté de la fausse acceptation. La carte détecte donc la dérive avant qu'elle n'ait consommé toute la bande de garde.
- En production, les valeurs de la pièce maître bonne viennent de `run_master()` et sont lues par `Storage.master_history()` ; les pièces maîtres de la recette sont proches de la limite (environ 140 Ω pour la bonne, 156 Ω pour la mauvaise).
- Ce que voit le contrôle bon/mauvais quotidien. Calcul nominal (module idéal, n = 0,5, R_s = 2 Ω) : la force qui amène la lecture à AL = 146,4 Ω est 0,98 N × ((R − 2) / 144,4)².
  - Pièce maître bonne (140 Ω) : rejetée si la force baisse d'environ **9 %**.
  - Pièce maître mauvaise (156 Ω) : acceptée si la force augmente d'environ **14 %**. Un biais du module de ± 1,96 Ω déplace ce seuil entre environ 11 et 17 %.
  - Pièce à 150 Ω (USL) : acceptée dès **+5 %** de force. À ce niveau, la bande de garde est entièrement consommée.
- Zone non couverte : entre environ +5 % et +14 % de force, des pièces mauvaises proches de la limite peuvent être acceptées sans que le contrôle bon/mauvais réagisse. Seule la carte I-MR devrait voir cette dérive (simulée ici seulement pour une force qui baisse), et elle n'est pas encore branchée sur les données du poste (doc 05, ligne 2).

## 6. Conclusion

En simulation, ce poste décide bon ou mauvais de façon fiable à trois conditions :
1. l'appui est fait par un actionneur à force contrôlée (σ_F ≤ 0,02 N, cohérent avec la bande de garde) ;
2. la limite d'acceptation est réduite d'une bande de garde de 3,6 Ω ;
3. des pièces maîtres (une bonne, une mauvaise) passent chaque jour la séquence, et la bonne est suivie sur carte I-MR.

Avec un appui manuel, aucune règle de décision ne permet de qualifier la mesure.
