# 06 — Plan de tests et matrice de traçabilité

> Sigles : CAN bus de communication embarqué ; CI intégration continue ; DUT pièce testée (module simulé) ; EOL test fin de ligne ; UDS protocole de diagnostic (ISO 14229-1) ; DTC code défaut ; MSA analyse du système de mesure ; GUM guide pour l'expression de l'incertitude de mesure ; PFA / PFR probabilité de fausse acceptation / de faux rejet ; I-MR carte des valeurs individuelles et des étendues mobiles ; SQLite base de données dans un fichier.

| Phase | Statut |
|---|---|
| 1. Tests unitaires `core/` (modèles, statistiques MSA) | réalisé |
| 2. Tests du module simulé (logique, UDS hors bus) | réalisé |
| 3. Intégration sur bus CAN virtuel (séquence complète, défauts injectés) | réalisé |
| 4. Campagne métrologique simulée (`studies/run_all.py`) | réalisé |
| 5. Chemins d'erreur (réponse négative, module muet, n° de série invalide) et pièces maîtres | réalisé (`tests/test_robustness.py`) |
| 6. Intégration continue : Ubuntu et Windows, Python 3.10 et 3.13 | configurée (`.github/workflows/ci.yml`), lancée à chaque envoi sur GitHub |
| 7. Banc matériel (microcontrôleur avec contrôleur CAN intégré + transceiver CAN, pastille réelle sur circuit imprimé, capteur de force) | hors périmètre (LOG-07) |

Lancer : `python -m pytest -q` (81 tests), puis `python studies/run_all.py` (toutes les études) et `python studies/demo_station.py` (démonstration : un cycle bon, un cycle défaillant).

## Matrice exigence → preuve

| Exigence | Preuve |
|---|---|
| DUT-01 modèle de la pastille | `test_contact_*`, `test_holm_exponent_half_*`, `test_lot_median_close_to_target` |
| DUT-02 chaîne interne | `test_ideal_chain_inverts_within_half_lsb`, `test_ratiometric_pullup_error_gives_proportional_bias`, `test_noise_is_reduced_by_averaging` |
| DUT-03 seuil, hystérésis, anti-rebond | `test_press_is_reported_after_debounce_only`, `test_bounce_is_filtered`, `test_hysteresis_keeps_the_state_between_the_two_thresholds` |
| DUT-04 trame d'état | `test_status_frame_checksum`, `test_station_reads_module_over_virtual_can` |
| DUT-05 services UDS | `test_uds_*`, `test_resistance_encoding_roundtrip`, `test_station_reads_module_over_virtual_can` |
| DUT-06 DTC bouton collé | `test_stuck_key_raises_dtc_at_power_on`, `test_stuck_key_fails_on_dtc` |
| DUT-07 injection de défauts | `test_fault_models`, `test_silent_module_times_out`, `test_shorted_track_fails_at_rest` |
| EOL-01 séquence | `test_good_part_passes_and_gets_label`, `test_demo_good_part_passes_and_faulty_part_fails` (`tests/test_demo.py`) |
| EOL-02 cohérence UP/DOWN | `test_crosstalk_between_keys_fails` |
| EOL-03 délais et abandon propre | `test_operator_who_never_presses_times_out`, `test_silent_module_fails_identification`, `test_negative_response_mid_test_is_recorded_as_error`, `test_module_silent_after_identification_is_recorded_as_error`, `test_non_ascii_serial_does_not_kill_the_module_node` |
| EOL-04 bande de garde | `test_guard_band_moves_acceptance_limit`, `test_guard_band_larger_than_tolerance_rejected`, `test_recipe_guard_band_matches_uncertainty_study` (recette à 3,6 Ω, AL = 146,4 Ω), `test_guard_band_is_computed_with_the_required_actuator_repeatability`, doc 03 §4 |
| EOL-05 recette versionnée | `test_recipe_loads_and_hashes`, `test_recipe_validation_rejects_meaningless_values` |
| EOL-06 traçabilité SQLite | `test_good_part_passes_and_gets_label` (lignes `test_run` et `measurement`), `test_negative_response_mid_test_is_recorded_as_error`, `test_blocked_station_has_its_own_verdict`, `test_foreign_keys_are_enforced`, `test_hostile_serial_is_rejected_and_never_used_as_a_file_name` |
| EOL-07 étiquette seulement si PASS | `test_good_part_passes_and_gets_label`, `test_high_resistance_part_fails_without_label`, `test_demo_good_part_passes_and_faulty_part_fails`, `test_label_text_is_escaped` |
| EOL-08 détrompeur pièces maîtres | `test_masters_gate_needs_good_and_bad_master`, `test_station_blocked_without_master_check`, `test_master_parts_open_the_gate_with_measured_values`, `test_bad_master_that_passes_keeps_the_station_blocked`, `test_unregistered_master_is_refused`, `test_latest_master_check_decides_during_the_day`, `test_recipe_change_requires_a_new_master_check` |
| EOL-09 mode d'appui | `SimulatedHands` (manuel / actionneur), doc 04 §3 |
| EOL-10 temps de cycle ≤ 15 s | `test_cycle_time_with_real_reaction_times` |
| MET-01 résolution | `test_resolution_meets_met01`, doc 03 §1 |
| MET-02 budget GUM + Monte Carlo | `test_gum_and_monte_carlo_agree_within_15_percent`, doc 03 §3 |
| MET-03 Type 1 | `test_type1_formulas`, `test_type1_detects_bias`, doc 04 §2 |
| MET-04 linéarité | `test_linearity_flags_gain_error`, doc 04 §2 (**non conforme au critère statistique, justifié**) |
| MET-05 R&R | `test_grr_mean_squares_match_statsmodels` (référence croisée), `test_grr_*`, `test_manual_press_fails_grr_and_actuator_passes`, doc 04 §3 |
| MET-06 force exigée | doc 04 §3 (balayage), `test_guard_band_is_computed_with_the_required_actuator_repeatability` |
| MET-07 PFA / PFR | `test_guard_band_cuts_false_accepts_with_actuator`, `test_manual_press_misses_most_bad_parts`, doc 04 §4 |
| MET-08 carte I-MR | `test_imr_limits_and_detection`, `test_spc_detects_actuator_drift_after_it_starts` (alarme strictement après le début de la dérive), `spc_robustness` sur 200 graines dans `studies/run_all.py`, doc 04 §5 |
| MET-09 attributs | `test_attribute_rates`, doc 04 §2 |
| LOG-01 à LOG-04 | CI GitHub Actions (lint, tests, `studies/run_all.py --quick`, `studies/demo_station.py`) ; `requirements-lock.txt` pour les versions de référence |
| LOG-05 reproductibilité | `test_same_seed_same_result`, graine 2026 dans `studies/run_all.py` |
| LOG-06 aucun secret ni donnée interne | `.gitignore`, revue manuelle |
| LOG-07 matériel ultérieur | `protocol.py` partagé (le poste n'importe pas `dut/`) ; changent `transport/bus.py`, le `Prompter` et les définitions de `protocol.py` |
