# 03 — Modèle de mesure et budget d'incertitude

> Sigles : ADC convertisseur analogique-numérique ; AL limite d'acceptation ; GUM guide pour l'expression de l'incertitude de mesure (JCGM 100) ; INL non-linéarité intégrale ; LSB plus petit pas de l'ADC ; MC Monte Carlo (JCGM 101) ; MS système de mesure ; MP processus de mesure ; R_PU résistance de rappel ; USL limite haute de tolérance ; VDA 5 guide allemand d'aptitude des processus de mesure.
>
> Exigences couvertes : DUT-01, DUT-02, MET-01, MET-02, EOL-04. Chiffres produits par `studies/run_all.py` (graine 2026) et enregistrés dans `studies/results/summary.json`.
> **Tous les résultats sont simulés.** Les valeurs d'entrée de l'ADC et de la résistance de rappel sont **illustratives** : si on passe au matériel, il faut les remplacer par celles de la datasheet du microcontrôleur et de la résistance choisis.

## 1. Modèle

| Bloc | Équation | Code |
|---|---|---|
| Pastille | R(F) = R₀·(F/0,98 N)^(−n) + R_s, et R = ∞ si F < F_make | `core/contact.py` |
| Pont ratiométrique | x = R / (R + R_PU) | `core/chain.py` |
| ADC 12 bits | N = 4096·x·(1+g) + offset + INL·sin(πx) + bruit, puis arrondi et écrêtage | `core/adc.py` |
| Conversion firmware | R̂ = R_PU,nom · N̄ / (4096 − N̄), avec N̄ la moyenne de 16 conversions | `core/chain.py` |

La tension d'alimentation VDD **n'apparaît pas** : la mesure est ratiométrique, car l'ADC est référencé sur la même tension que le pont. C'était un défaut de mon montage de stage, où le calcul dépendait directement de la tension d'alimentation.

Résolution (MET-01). dR/dN = (R + R_PU)² / (R_PU · 4096) = **0,32 Ω par pas (LSB) à 150 Ω**. L'exigence est ≤ 7,5 Ω (5 % de T) : **conforme**, vérifié par le test `test_resolution_meets_met01`.

Mesure au repos (H-05). À 100 kΩ, la résolution n'est plus que d'environ 2,5 kΩ par pas, et une pastille ouverte peut se lire « très grande » plutôt qu'« infinie », selon l'erreur de gain. Le seuil R_off ≥ 100 kΩ est donc proche de la limite de ce que le montage peut mesurer. Il permet de détecter une fuite franche (de l'ordre de 20 kΩ, test `test_polluted_track_fails_at_rest`), pas une fuite de 200 kΩ. C'est une limite à connaître : pour aller plus loin, il faudrait une mesure dédiée avec un R_PU plus grand.

## 2. Grandeurs d'entrée

Le calcul GUM, le calcul Monte Carlo et la simulation de risque utilisent tous `experiments.UncertaintyInputs`, où les erreurs de l'ADC sont **tirées au hasard** dans leur intervalle. Attention : la simulation du poste (module simulé, études Type 1, linéarité, R&R et MSP) utilise `AdcParams` et `DividerParams` (`core/adc.py`, `core/chain.py`), avec les mêmes bornes mais des erreurs d'ADC **fixées au bord de l'intervalle** (offset +2 pas, gain +0,2 %, INL +2 pas) : c'est un module « pire cas ADC », avec un biais fixe d'environ +1,25 Ω à 150 Ω. Seule la tolérance de R_PU est tirée au hasard pour chaque module. Les biais des études Type 1 et linéarité décrivent donc ce module pire cas, pas un module typique.

| Grandeur | Loi | Demi-étendue ou écart-type | Nature |
|---|---|---|---|
| Tolérance de R_PU | uniforme | ±1 % | Fixe pour un module donné, variable d'un module à l'autre |
| Température (coefficient de R_PU 100 ppm/°C) | uniforme | ±10 °C | Conditions d'atelier |
| Gain de l'ADC | uniforme | ±0,2 % | Propre à chaque module |
| Offset de l'ADC | uniforme | ±2 LSB | Propre à chaque module |
| INL (non-linéarité intégrale) de l'ADC, amplitude | uniforme | ±2 LSB | Propre à chaque module |
| Bruit de l'ADC | normale | 0,7 LSB eff. par conversion, ÷ √16 | Aléatoire |
| Quantification | uniforme | ±0,5 LSB, ÷ √16 | Approximation : le bruit sert de *dither* |

## 3. Résultats (MET-02)

| R                  | U GUM (k = 2) | ½ intervalle à 95 % par Monte Carlo (4·10⁵ tirages) | Contribution dominante       |
| ------------------ | ------------- | --------------------------------------------------- | ---------------------------- |
| 33 Ω               | 0,73 Ω        | 0,68 Ω                                              | Offset de l'ADC (68 %)       |
| 100 Ω              | 1,39 Ω        | 1,29 Ω                                              | Tolérance de R_PU (69 %)     |
| **150 Ω (limite)** | **1,96 Ω**    | **1,79 Ω**                                          | **Tolérance de R_PU (78 %)** |

![Budget d'incertitude](img/02_uncertainty_budget.png)

Lecture des résultats.
- GUM et Monte Carlo concordent à 10 % près. Le GUM est légèrement pessimiste, parce que les contributions dominantes suivent des lois uniformes et que k = 2 surestime alors l'intervalle à 95 %. On retient la valeur GUM, la plus prudente.
- **Q_MS = 2·u_MS / T = 1,3 %** (VDA 5 : ≤ 15 %). Si VDA 5 définit Q avec l'incertitude élargie U (k = 2) plutôt qu'avec u, il faut doubler : 2,6 % (à vérifier dans VDA 5 ; sans effet sur la conclusion). Le système de mesure seul est largement capable.
- Levier d'amélioration : passer R_PU à ±0,1 % diviserait la contribution dominante par 10. C'est un choix de conception du module, chiffrable.

## 4. Du système de mesure au processus de mesure : la bande de garde (EOL-04)

Le processus de mesure ajoute la **force d'appui**. Avec l'actionneur (consigne 0,98 N, écart-type **exigé** σ_F ≤ 0,02 N, constante `SIGMA_F_REQ_N` dans `actuation.py`) :

$$u_F = \frac{\partial R}{\partial F}\,\sigma_F = \frac{n\,(R - R_s)}{F_0}\,\sigma_F = \frac{0{,}5 \times 148}{0{,}98}\times 0{,}02 = 1{,}51\ \Omega$$

$$u_{MP} = \sqrt{u_{MS}^2 + u_F^2} = \sqrt{0{,}98^2 + 1{,}51^2} = 1{,}80\ \Omega \quad\Rightarrow\quad U_{MP} = 3{,}6\ \Omega,\quad Q_{MP} = 2{,}4\ \%$$

**Limite d'acceptation retenue : AL = 150 − 3,6 = 146,4 Ω.** Elle est inscrite dans le fichier recette [`recipes/paddle_v1.yaml`](../recipes/paddle_v1.yaml) (`guard_band_ohm: 3.6`). Le test `test_recipe_guard_band_matches_uncertainty_study` (`tests/test_station.py`) vérifie que la valeur de la recette correspond bien à U_MP calculé par l'étude d'incertitude, et le test `test_guard_band_is_computed_with_the_required_actuator_repeatability` (`tests/test_robustness.py`) vérifie que ce calcul utilise bien l'exigence sur l'actionneur.

La bande de garde et l'exigence sur l'actionneur vont ensemble. u_F est proportionnel à σ_F et représente 70 % de u_MP². Avec σ_F = 0,05 N, on aurait u_F = 3,78 Ω, U_MP = 7,8 Ω et AL = 142,2 Ω. L'étude R&R (docs/04, MET-06) montre que le %GRR resterait ≤ 10 % jusqu'à 0,05 N, mais ce critère ne suffit pas : c'est la bande de garde qui fixe l'exigence, donc **σ_F ≤ 0,02 N**. Un actionneur moins répétable reste possible, à condition d'élargir la bande de garde en conséquence.

Limites de cette évaluation :
- L'exposant n = 0,5 est une hypothèse (H-06). Avec n = 1, u_F double et U_MP passerait à 6,35 Ω : il faut identifier n sur des pastilles réelles avant de figer la recette.
- Termes non modélisés, à évaluer sur un banc réel : fluage et hystérésis de la pastille, effet de la température sur le carbone, temps de stabilisation après l'appui. U_MP = 3,6 Ω est donc une borne basse.
- La justesse de la consigne de force de l'actionneur n'est pas incluse. Il faudra l'ajouter dès qu'un actionneur réel sera choisi (certificat d'étalonnage du capteur de force).

## 5. Pourquoi une étude R&R ne suffit pas ici

Le module **se mesure lui-même**, avec son propre R_PU et son propre ADC. Dans une étude R&R, chaque pièce apporte donc son propre biais. Ce biais est **confondu avec la variation entre pièces** et devient invisible. Seul le budget d'incertitude ci-dessus le couvre, ce qui justifie de construire la bande de garde à partir de U_MP plutôt qu'à partir du seul résultat R&R.
