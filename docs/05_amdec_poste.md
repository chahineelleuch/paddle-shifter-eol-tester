# 05 — AMDEC du poste EOL

> Sigles : EOL test fin de ligne ; G gravité, O occurrence, D non-détection, C criticité ; SPC maîtrise statistique des procédés ; I-MR carte des valeurs individuelles et des étendues mobiles ; R_PU résistance de rappel ; ADC convertisseur analogique-numérique ; DID identifiant de donnée UDS (protocole de diagnostic, ISO 14229-1) ; DTC code défaut ; CAN bus de communication embarqué ; σ_F écart-type de la force d'appui.
>
> AMDEC : analyse des modes de défaillance, de leurs effets et de leur criticité. Criticité C = G × O × D, chacune notée de 1 à 4 avec la grille ci-dessous. Les notes sont mes estimations sur un poste hypothétique, pas des données de terrain. Le manuel AIAG-VDA (2019) utilise plutôt des échelles de 1 à 10 et une priorité d'action (AP) au lieu du produit G × O × D (à vérifier dans le manuel) ; l'échelle simplifiée 1–4 est un choix de ce projet.
>
> **Règle de cotation « après » :** une parade ne fait baisser D que si elle est **codée et testée** dans ce dépôt. Une parade décrite mais non codée, marquée (P), ne compte pas. Une parade qui atténue l'effet sans rien détecter (la bande de garde) fait baisser O, pas D.

## 1. Grille de cotation

| Note | Gravité G (effet le plus grave) | Occurrence O (de la cause) | Non-détection D (avant expédition) |
|---|---|---|---|
| 1 | Aucun effet | Cause supprimée ou rendue impossible | Détectée à coup sûr, à chaque pièce, par un contrôle codé et testé |
| 2 | Gêne interne : re-test, faux rejet, rebut | Rare | Détectée par un contrôle périodique codé (pièces maîtres du jour) |
| 3 | Pièce non tracée, ou mauvaise pièce bloquée tard | Occasionnelle | Détection possible mais non systématique, ou procédure non codée (P) |
| 4 | **Pièce défectueuse livrée au client** (bouton sans effet, passage de vitesse intempestif ou manqué) | Fréquente, ou à chaque pièce | Aucun moyen de détection |

**Seuil d'action :** C ≥ 16, ou G = 4 avec D ≥ 3. Statut : **Fermé** (parade codée et testée, C sous le seuil), **Ouvert** (action à mener), **Accepté** (risque résiduel assumé et expliqué).

## 2. Modes de défaillance liés au produit et à la mesure

| # | Mode de défaillance | Cause | Effet | G | O | D | **C avant** | Parade : prévention / détection (exigence) | Codé ? | G × O × D après | **C après** | Statut | Responsable |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Force d'appui non maîtrisée | Appui manuel | Une pièce mauvaise est lue bonne : biais vers le bas (doc 04 §4) | 4 | 4 | 4 | **64** | Prévention : actionneur à force contrôlée, σ_F ≤ 0,02 N (EOL-09, MET-06). Détection : pièces maîtres du jour proches des limites (EOL-08) | Actionneur : simulé. Pièces maîtres : codé, testé | 4 × 1 × 3 | **12** | Accepté (en simulation) : G = 4 et D = 3 atteignent le seuil d'action, mais l'actionneur supprime la cause (O = 1) ; les pièces maîtres ne voient pas un écart entre +5 % et +14 % de force (doc 04 §5) | Méthodes test |
| 2 | Dérive lente de la force de l'actionneur | Pression d'air, ressort, capteur de force déréglé | Faux rejets si la force baisse, fausses acceptations si elle augmente | 4 | 2 | 4 | **32** | Détection : pièces maîtres du jour (basculent vers −9 % et +14 % de force, alors que la bande de garde est consommée dès +5 %, doc 04 §5) ; carte I-MR sur la pièce maître bonne (décalage minimal détectable ≈ 2,7 %, doc 04 §5) | Pièces maîtres : codé. Données I-MR : enregistrées. Carte en production : (P) | 4 × 2 × 3 | **24** | Ouvert : brancher la carte I-MR sur `master_history()` | Qualité |
| 3 | Limite mal saisie ou recette périmée | Modification manuelle | Toute la production est mal jugée | 4 | 2 | 3 | **24** | Prévention : recette validée au chargement (valeurs absurdes refusées) ; révision et empreinte enregistrées à chaque essai. Détection d'une valeur plausible mais fausse : comparaison de l'empreinte à une liste de recettes validées (P) | Validation : codé, testé. Comparaison : (P) | 4 × 2 × 3 | **24** | Ouvert : coder la liste d'empreintes validées | Méthodes test |
| 4 | Biais propre au module (R_PU, ADC) | Tolérances des composants du module | Lecture fausse de ±2 Ω environ, invisible en étude R&R | 4 | 4 | 4 | **64** | Atténuation : bande de garde de 3,6 Ω = U_MP (MET-02, EOL-04), qui rend rare l'acceptation d'une pièce mauvaise à cause du biais. Rien ne détecte le biais d'un module donné. Option : R_PU à ±0,1 % | Codé, testé (cohérence recette ↔ étude) | 4 × 2 × 4 | **32** | Accepté : risque couvert statistiquement (0,09 % de pièces mauvaises acceptées sur lot dérivé, doc 04) ; option R_PU ±0,1 % à chiffrer | Conception module |
| 5 | Mesure prise pendant le rebond | Contact qui rebondit à la fermeture | Valeur aberrante : rejet ou acceptation au hasard | 4 | 3 | 3 | **36** | Prévention : anti-rebond dans le module et état stable ≥ 50 ms avant la mesure (DUT-03, EOL-01) | Codé, testé | 4 × 1 × 3 | **12** | Accepté : G = 4 et D = 3 atteignent le seuil d'action, mais la cause est supprimée (O = 1) par l'anti-rebond et l'état stable de 50 ms, codés et testés | Logiciel poste |
| 6 | Piste polluée (fuite) non vue | Flux de soudure, humidité | Bouton « appuyé en permanence » chez le client | 4 | 2 | 3 | **24** | Détection : contrôle au repos R_off ≥ 100 kΩ. Limite : pas de bande de garde ; une fuite de 100 kΩ se lit entre 79 et 136 kΩ selon le module (calcul avec les tolérances du doc 03 §2) | Codé, testé (fuite franche) | 4 × 2 × 2 | **16** | Ouvert : mesure dédiée au repos (R_PU commuté) ou seuil relevé | Conception module |
| 7 | Codage de la valeur trop court | DID sur 16 bits, plafonné à 6,5 kΩ | Une fuite de 20 kΩ est lue « ouvert » et la pièce passe | 4 | 3 | 4 | **48** | Cause supprimée : DID sur 32 bits. Défaut trouvé par le test `test_polluted_track_fails_at_rest` | Codé, testé | 4 × 1 × 1 | **4** | Fermé | Logiciel poste |
| 8 | Diaphonie UP/DOWN | Court-circuit entre pistes | Mauvais rapport engagé | 4 | 2 | 3 | **24** | Détection : cohérence de la trame CAN, un seul bouton actif (EOL-02) ; piste court-circuitée détectée au repos | Codé, testé | 4 × 2 × 1 | **8** | Fermé | Logiciel poste |
| 9 | Bouton collé à la mise sous tension | Mécanique | Commande permanente | 4 | 2 | 2 | **16** | Détection : DTC lu en début de séquence (DUT-06) | Codé, testé | 4 × 2 × 1 | **8** | Fermé | Logiciel poste |

## 3. Modes de défaillance liés au poste

| # | Mode de défaillance | Cause | Effet | G | O | D | **C avant** | Parade : prévention / détection (exigence) | Codé ? | G × O × D après | **C après** | Statut | Responsable |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 10 | Contrôle des pièces maîtres sauté ou falsifié | Oubli, pression de cadence, saisie à la main | Une dérive n'est pas détectée | 4 | 3 | 3 | **36** | Détrompeur : poste bloqué (BLOCKED) sans contrôle du jour réussi avec la recette en cours, le dernier contrôle faisant foi ; les pièces maîtres passent la vraie séquence (`run_master`) et doivent être enregistrées dans la recette. Résiduel : `masters.required` peut être désactivé dans la recette | Codé, testé | 4 × 1 × 2 | **8** | Fermé ; désactivation à tracer par la revue de recette (ligne 3) | Qualité |
| 11 | Étiquette sur une pièce mauvaise | Erreur logicielle | Pièce mauvaise identifiée comme bonne | 4 | 1 | 4 | **16** | Étiquette générée uniquement si PASS, avant l'enregistrement ; test automatique (EOL-07) | Codé, testé | 4 × 1 × 1 | **4** | Fermé | Logiciel poste |
| 12 | Perte de communication pendant l'essai | Connecteur mal branché, module mort, coupure CAN | Essai arrêté sans verdict ni enregistrement | 3 | 3 | 3 | **27** | Détection : délai UDS, réponse négative et perte des trames d'état interceptés → verdict ERROR enregistré, pièce à retester (EOL-03, EOL-06) | Codé, testé | 2 × 3 × 1 | **6** | Fermé | Logiciel poste |
| 13 | Surcharge brutale de l'actionneur | Consigne faussée, capteur de force défaillant | Lecture trop basse → fausses acceptations jusqu'au prochain contrôle maître | 4 | 2 | 3 | **24** | Détection : pièce maître mauvaise à ≈ 156 Ω (bascule vers +14 % de force, doc 04 §5). Mieux : force mesurée et vérifiée à chaque appui (P) | Pièces maîtres : codé. Force par appui : (P) | 4 × 2 × 3 | **24** | Ouvert : contrôle de la force à chaque appui sur un vrai poste | Maintenance |
| 14 | Écriture en base perdue | Disque plein, fichier verrouillé | Pièce sans trace | 3 | 1 | 3 | **9** | Écriture transactionnelle ; une erreur d'écriture arrête le poste avec une exception visible. Résiduel : l'étiquette d'un PASS est écrite juste avant l'enregistrement | Codé | 3 × 1 × 2 | **6** | Fermé | Logiciel poste |

## 4. Risques résiduels prioritaires

- **n° 4, biais propre du module (C = 32) :** accepté, car couvert statistiquement par la bande de garde ; il passerait à C = 16 avec R_PU à ±0,1 %.
- **n° 3, recette plausible mais fausse (C = 24) :** comparer l'empreinte à une liste de recettes validées.
- **n° 2, dérive lente de l'actionneur (C = 24) :** D = 3, car le contrôle bon/mauvais des pièces maîtres ne voit pas une dérive entre +5 % et +14 % de force (doc 04 §5). Brancher la carte I-MR sur les données de `run_master()`.
- **n° 13, surcharge de l'actionneur (C = 24) :** D = 3 pour la même raison. Sur un vrai poste, vérifier la force à chaque appui.
- **n° 6, fuites de forte valeur (C = 16) :** une mesure dédiée au repos serait nécessaire.

Les parades de cette AMDEC sont reprises dans le plan de surveillance et rattachées aux notions qualité de l'industrie automobile dans [07 — Qualité industrielle](07_qualite_industrielle.md).
