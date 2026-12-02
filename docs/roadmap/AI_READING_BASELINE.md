# AIR-001 — Inventaire initial de lecture (02/12/2026)

Base de comparaison : `4dde66084b6e2384aeed512d8c5367b309689c80`, PR #67 Draft. Risque HIGH. Mesure des textes UTF-8 récupérés depuis les blobs GitHub épinglés, caractères Unicode espaces et fins de ligne inclus. Ce n'est pas une mesure de prompt fournisseur.

| Source | Caractères | Octets |
|---|---:|---:|
| AGENTS.md | 9753 | 10023 |
| AI_ENTRYPOINT.md | 3320 | 3395 |
| ZERO_TRUST_RULES.md | 1640 | 1688 |
| CLAUDE.md | 178 | 179 |
| .github/copilot-instructions.md | 226 | 227 |
| .ai/README.md | 720 | 740 |
| .ai/task_profiles.json | 1344 | 1344 |
| ROADMAP.md | 11969 | 12311 |
| docs/roadmap/AI_READING_P0.md | 11057 | 11382 |

Tronc commun AGENTS + AI_ENTRYPOINT + ZERO_TRUST : 14 713 caractères, 15 106 octets. Avec ROADMAP historique : 26 682 caractères, 27 417 octets. Ne pas additionner CLAUDE et Copilot comme si tous deux étaient nécessairement injectés par le même fournisseur. Les deux valeurs sont des références statiques, non une observation de la transmission effective.

## Inventaire obligation → propriétaire → vérification

Les ancres ci-dessous identifient le texte initial ; elles ne certifient pas son exécution.

| Obligation et exceptions | Source initiale | Consommateur / contrôle à préserver |
|---|---|---|
| Objectif explicite, faisabilité, autorité du dépôt cible au SHA, interdiction de faux PASS | AGENTS Mission, Autorité 1–2, Analyse ; ZERO 4,8 | project_profile, project_registry, project_mission_gate, proofs ; tests test_project_profile, test_project_mission_gate, test_proofs |
| Writer unique, worktree isolé, jamais main/master, exécuteur et permissions | AGENTS Autorité 3,12–13 ; ZERO 2,5,7,9,12 | executor, git_worktree, code_worker, state_store ; tests test_executor, test_git_worktree, test_code_worker |
| Critères, dépendances, classification exhaustive, continuation indépendante | AGENTS Autorité 4–5, Extension roadmap, Profil utilisateur | roadmap_contract, roadmap_import, roadmap_replan, autonomy, engine ; tests test_roadmap_contract, test_roadmap_engine, test_autonomy |
| Graphify exact-SHA, consommateurs, tests ciblés, cause racine | AGENTS Autorité 5–7, Anti-complexité ; ZERO 8,10–11 | code_intelligence, atlas_context_index, atlas_doctor_runner, qa_scoped ; tests correspondants et architecture_guard |
| Checkpoint, pause, reprise, revalidation externe, pas de preuve transférée | AGENTS Autorité 7–8, Contre-expertise ; ZERO 11–12 | recovery, git_journal, sync_coordinator, proofs ; tests test_recovery, test_git_journal, test_sync_coordinator |
| Plugins locaux/cache/réseau, coûts, secrets, provenance, sorties non fiables, quotas | AGENTS Autorité 9–10,12, Extension et Contre-expertise ; ZERO 4–6,9 | tool_registry, mcp_policy, mcp_cache ; tests test_tool_registry, test_mcp_policy, test_mcp_cache |
| Qualité avant vitesse, alternance rôles et RAM, aucun modèle imposé | AGENTS Autorité 11, Analyse, Profil utilisateur | model_selection, resource_guard, process_agent ; tests test_model_selection, test_resource_guard |
| Autonomie sans GO, blocages ciblés, réseau illimité mais quotas financiers, pas de détection jeu | AGENTS Profil utilisateur, Analyse ; docs/USER_AUTONOMY_PROFILE.md | autonomy, mission_preflight, service ; tests test_autonomy, test_mission_preflight, test_service |
| Pas de registre, cache ou moteur parallèle, contrôle architecture exact-base | AGENTS Anti-complexité ; ZERO 3 | tools/architecture_guard.py, tests/test_architecture_guard.py |
| Contribution Holding : risque, lecture, tests IA/architecture, revue par commit et globale, Draft puis Ready, niveaux de preuve | AGENTS Contribution ; AI_ENTRYPOINT Boucle 1–8, Certification, Audit borné ; ZERO 1,7,10–12 | tools/ai_policy_check.py, tests/test_ai_policy_check.py, docs/HOLDING_CERTIFICATION.md et workflow existant |

## Chemins réels inspectés

- Contribution externe : AGENTS.md, CLAUDE.md, .github/copilot-instructions.md, AI_ENTRYPOINT.md, ZERO_TRUST_RULES.md. Le check statique exige les pointeurs fournisseurs, les profils consultatifs et le workflow ; il ne peut prouver une lecture ni une compréhension par GPT.
- .ai/task_profiles.json classe sept tâches et quatre risques à titre consultatif ; le choix de modèle reste holding/model_selection.py. holding/worker_router.py route les opérations persistées vers des adaptateurs prêts ; ce n'est pas un routeur de documents de contribution.
- holding/code_worker.py récupère critères persistés et objectif, vérifie les grants code/commit, worktree propre et base exacte, puis transmet à l'adaptateur les observations de code/PR et la mission. holding/ollama_protocol.py choisit les sources via mots-clés, jusqu'à 40 fichiers, 12 Kio par fichier, 64 Kio total ; les règles obligatoires ne bénéficient pas de priorité explicite dans ce snapshot. Ne pas assimiler cette sélection heuristique à une lecture exhaustive. Le scope runtime est distinct de la contribution externe.
- holding/mission_preflight.py inspecte l'état et les grants en lecture seule ; PRECHECK_PASSED ne constitue ni permission d'exécuter, ni preuve de lecture, ni benchmark.
- Les PR #65 et #67 doivent coordonner code_worker.py, ollama_protocol.py et leurs tests (chemins présents dans le delta de #65). Les autres PR ouvertes #9/#60/#61/#63/#69 ne présentaient pas ces chemins ni les entrées fournisseurs dans les listes inspectées. Recontrôler au HEAD avant chaque édition.

## Mesures et suites encore requises

Scénarios A/B : bug simple, changement multi-fichiers, refactor, contrat sensible, reprise, scope inconnu/multiple, Git hors Atlas, hors Git, changement de worker, offline/reconnexion. Même objectif et base, au moins trois essais indépendants par variante si accessibles ; enregistrer chars/octets réellement injectés, appels, tokens observés, délais, qualité, retries et résultats. Ne pas utiliser les valeurs de fichiers comme proxy des tokens réels.

Mesure statique des blobs : effectuée. Matrice ci-dessus : inventaire initial des responsabilités, à compléter avec ancres exhaustives et vérification des consommateurs transitifs avant déplacement d'une obligation. Mesures A/B, vrais fournisseurs, tests natifs, garde architectural et certification : NOT_RUN. Le clone direct n'était pas accessible (résolution DNS GitHub indisponible dans l'environnement de contribution) ; lecture GitHub épinglée disponible. Aucun changement de règle, moteur, permission ou gate dans ce lot.
