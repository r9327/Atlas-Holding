# Doctor universel — migration et convergence Holding

Statut : SPEC_ONLY / Draft. Risque HIGH (validation, preuves, permissions). Cette PR est le chantier dédié d'universalisation de Doctor, demandé le 02/12/2026. Elle complète #65 HUB-06/07 sans redévelopper ses profils, son moteur, ni sa certification générique. Aucun gain ni transfert livré à l'ouverture.

## 1. Architecture cible et limites

- Holding orchestre les missions, l'exécution locale/distant autorisée, les outils et les preuves. Doctor devient sa fonction universelle de qualité : planification des vérifications, analyse de risque et d'impact, sélection d'outils/tests, analyse d'architecture, audit, CI intelligente, consolidation et qualification des preuves. Un seul propriétaire canonique par fonction.
- Le noyau doit fonctionner sans présence du dépôt Dof-Atlas, sans DOFUS ni Qt. Les adaptateurs et profils existants définissent les langages, projets, services, commandes, règles métier, seuils et preuves. Aucun nouveau framework de plugins, orchestrateur, registre, routeur de contexte ou moteur CI concurrent.
- Dof-Atlas-App demeure le dépôt applicatif : code, ressources, données canoniques et tests métier nécessaires, contrats de projet versionnés. Ne pas déplacer les tests métier vers un noyau universel. Le dépôt Dof-Atlas reste utilisé pendant Opti et la migration. Sa mise hors service n'est possible qu'après parité démontrée, migration des fonctions et données nécessaires, CI/release reproductibles et rollback ; aucune suppression/archivage automatique.
- Local d'abord, sans dépendance obligatoire à une IA payante, au VPS, au GPU pour les checks déterministes, ni à un service réseau pour le fonctionnement local. La CI indépendante et les essais natifs restent distincts des preuves locales. Les exécutions et intégrations externes restent soumises aux autorisations existantes.

## 2. Point de départ vérifié et responsabilités

Dans Holding main : `holding/atlas_doctor_runner.py` exécute la CLI Atlas avec scope explicite, SHA, contrôle du checkout et processus borné ; `holding/atlas_doctor_evidence.py` consomme atlas-doctor-agent/v1, valide statut/exit code et identité, sans certifier une release. `tools/architecture_guard.py` et `tools/ai_policy_check.py` ont leurs rôles propres. Dans Dof-Atlas : `tools/atlas_doctor.py`, `tools/atlas_doctor_lib/`, `tools/ai_context.py` et les propriétaires de certification, tests et Graphify à inventorier au SHA exact.

#65 (HEAD observé 9d76761f3640f0ab50bb9bd8c5691a20b23baae0) possède déjà profils multi-projets, contrats de service, orchestration, contrat Git v3 épinglé et provenance run/job/check ; aucun duplicata. #60 possède catalogue et intégration des OSS, #63 les optimisations et budgets, #67 le P0 lecture IA, #9 la distribution native. #60/#63 et les règles main préservent actuellement Doctor dans Atlas : ce contrat reste applicable jusqu'au remplacement validé, puis aligner les documents et consommateurs sans réécrire l'historique. Une lecture partielle ne vaut pas audit exhaustif du code.

## 3. Lots et critères stables

| ID | Travail | Sortie mesurable |
|---|---|---|
| DOCU-001 | Inventaire et analyse de dépendances | Matrice exhaustive fonctions/commandes, consommateurs, contrats, tests, dépendances, propriétaire actuel/cible, générique ou spécifique, preuves ; baseline exact-SHA et Graphify pertinent avant refactor Atlas. |
| DOCU-002 | Contrat minimal universel | Réutiliser les profils et preuves #65 ; contrat versionné d'actions plan/check/validate, capacités, risque, scope, outils, tests, limites, résultats et provenance. Compatibilité v1 Atlas, aucun faux PASS. |
| DOCU-003 | Migration du noyau | Extraire ou adapter uniquement les responsabilités génériques nécessaires : plan d'impact, routage des règles/outils/tests, exécution bornée, agrégation, audit, budgets, sécurité et rapports. Réutiliser les owners Holding ; pas de portage aveugle du CLI entier. |
| DOCU-004 | Adaptateurs et profils | Atlas spécialisé (règles identité/persistance/Guide/Qt/Windows, Phase Certification, Delivery Guard), Python générique, second langage ou projet réel justifié, service hors Git. Les profils ne sont pas des droits ; règles et commandes autorisées, identité/version vérifiée. |
| DOCU-005 | Outils et architecture | Réutiliser Graphify, AI Context P0, registre et sélecteurs existants, OSS utiles selon capacités et risques ; graphe à jour et confirmation code/tests ; pas de scan global systématique ni d'installation arbitraire. |
| DOCU-006 | CI intelligente et indépendance | Choisir checks minimaux applicables sans en retirer d'obligatoires, dédupliquer par contrat et entrée, intégrer preuves locales et distantes épinglées du moteur #65, audit par commit et global, verdict de qualité distinct de certification. |
| DOCU-007 | Parité et non-régression | Comparer ancien Doctor et parcours universel sur mêmes scénarios, mêmes entrées et versions ; couverture de chaque exigence, faux PASS zéro dans la matrice, aucune perte de garde-fou ; coûts temps/RAM/IO mesurés avec #63. |
| DOCU-008 | Migration applicative préparée | Inventorier fonctions du dépôt dev nécessaires au futur App, publication, données, tests, release, historiques et secrets/config hors Git ; plan de transfert réversible et critères de bascule, dépendances Opti et #65. Aucun changement destructif dans Atlas. |
| DOCU-009 | Qualification et bascule | Essais sandbox puis projet non Atlas et service hors Git ; essais natifs Windows et preuves indépendantes requises ; migration progressive, comparaison et retour arrière testé ; arrêt de l'ancien parcours seulement après parité, autorisations et vérification du remplacement. |

Ordre : 001 → 002 → 003/004/005/006 selon interfaces et propriétaires → 007 → 008/009 (préparation indépendante possible dès 001). #67 fournit le contexte compact, #65 les contrats de profils/services et provenance ; études et extractions indépendantes anticipables, pas d'attente VPS/UI. Ne pas fusionner sur une base dont les interfaces dépendantes sont absentes. Réconcilier les branches au SHA réel, sans force-push ni doublon.

## 4. Exécution et preuve

Le cycle est planifier → vérifier scope/permissions/version → sélectionner et exécuter les contrôles nécessaires → preuves brutes bornées → revue indépendante → verdict → certification finale séparée. Le modèle propose, il ne valide jamais sa propre sortie. Ne pas créer de nouvelle autorité de droits ni modifier secrets ou rulesets. Une preuve lie projet, version/SHA, base, empreinte du worktree, scope, contrat, outil/version, commande autorisée, exécuteur, résultat et provenance. Pour hors Git, utiliser identité, versions de contrats et empreintes des entrées/sorties, pas de SHA Git fictif. Cache réutilisable seulement si identité et inputs inchangés et preuve encore applicable. Temps, taille, concurrence et ressources bornés ; absence, timeout, conflit ou changement de version donnent un état explicite et un blocage ciblé, pas un PASS.

CI : plan ciblé et tests locaux pendant Draft, exécutions distantes ciblées selon les routes autorisées, certification finale unique au candidat complet selon `docs/HOLDING_CERTIFICATION.md`. Pas de changement de gates GitHub par simple profil ; un contrôle skipped n'est pas une réussite. Revue de chaque commit puis intégration, diff check, ai_policy_check et garde architectural si applicables. La future migration de Dof-Atlas-App nécessite ses propres PR autorisées ; celle-ci livre le noyau et prépare/qualifie la transition, pas la fermeture du dépôt Dev.

## 5. Recette minimale et acceptation

- Tests de contrat : compatibilité atlas-doctor-agent/v1, statuts/exit codes, commandes et scopes autorisés, chemins invalides, changement de SHA/worktree pendant contrôle, preuve périmée ou d'un autre projet, rapport falsifié, absence de tool, timeout/OOM, conflit de règles, tentative d'injection et dépassement budget.
- Tests fonctionnels : bug localisé, multi-fichiers, structure avec graphe réel, tests métier Atlas, régression persistante, test Python non Atlas, second projet distinct et hors Git avec critères propres, annulation/reprise offline et revalidation, échec CI distant et rollback. Utiliser le sandbox autorisé pour les mutations d'essai ; pas de faux comptes DOFUS ni de preuves simulées présentées comme natives.
- Matrice de parité par exigence, et benchmark A/B au même environnement, version, scope et workload : temps, RAM, IO, appels, tests requis effectivement exécutés, résultats, faux négatifs/positifs observés ; aucun objectif chiffré inventé. Toute régression critique bloque la bascule ; aucune omission dans l'inventaire.
- Prouver un parcours sur machine sans checkout Dof-Atlas pour un projet non Atlas, puis parcours Dof-Atlas-App qualifié sans ancien dépôt dev, y compris build/release et tests spécifiques applicables. Jusqu'à ces preuves, conserver le chemin Atlas actuel. Rendre les décisions de bascule et rollback traçables.

## 6. Prochain travail

DOCU-001 : audit des deux arbres exacts, profils et preuves de #65, règles, consommateurs et licences ; relever ce qui existe déjà et les fonctions réellement à transférer. Déterminer le plus petit noyau cohérent. Aucun test, migration, exécution locale ou certification effectué pour ce cadrage. Ne pas déclarer Doctor universel opérationnel.

## 7. Refonte structurelle : cartographier, simplifier, repositionner

Le travail n'est pas une copie du dossier Doctor. L'inventaire initial (lecture de sources main, non exécution) a identifié 43 commandes CLI, la matrice de 18 capacités G01–U18, 9 Guardians, 34 candidats ATOSS/AT-SUP et 10 intégrations du registre Holding. La liste de 21 projets de #60 est un catalogue distinct, avec recouvrements ; ne pas additionner ces nombres comme autant d'outils disponibles. Les fichiers et branches évoluent : régénérer l'inventaire au SHA réel.

### DOCU-001 — Inventaire profond, reproductible et anti-oubli

- Entrées directes et transitives : tools/atlas_doctor.py, tous modules atlas_doctor_lib, tools/agent.py, ai_context, atlas_integrity et sa politique JSON, guide_integrity, tool_catalog et TOOL_SPEC, tool_audit, doctor_certification et tous ses sous-moteurs, graphify, work_spec, profils/skills, hooks, scripts Windows, workflows et registres CI, dépendances Python/natives et artefacts de preuve. Suivre imports, appels subprocess, modules invoqués par nom, callbacks, manifests et routes déclaratives. Utiliser Graphify exact-SHA si structurel, puis confirmer dans sources/tests ; inclure les branches actives qui modifient ces responsabilités, sans assimiler un patch Draft à main.
- Recenser les tests directs **et indirects** : découverte complète, tests ciblés par diff, golden flows, inventaire critique, intégrité des données, tests de contrat, mutation/fault injection si présents, suites spécialisées, UI/Qt, RAM/preload, runtime, distribution et essais Windows réels. Inclure les tests reportés à FULL, tests conditionnels, routes manuelles/on-demand, tests différés par issue, contrôles déclenchés après fusion et preuves réutilisées. Retrouver les vrais IDs/commandes, conditions, exclusions, statuts, propriétaires, preuves et suites appelantes, sans inventer d'exécution.
- Sources à couvrir explicitement : tools/atlas_doctor_lib/capability_matrix.py (18 capacités et témoins positifs/négatifs), guardian_packs.py (9 lenses), oss_router.py, oss_intelligence.py, ci_orchestrator.py, ci_routes.json, full_scope.py, evidence_hub.py, certification_* ; tools/atlas_full_suite_proof.py, ci_guide_full_evidence, Delivery Guard, Phase Certification, tools/benchmark_phase8_memory.py, benchmark_phase8_preload.py, Perf Lab et Complete Benchmark. Vérifier les 43 sous-commandes, y compris Ponytail, local-ai, capture, graph-live, clean/all et leurs effets réels.
- Examiner les mécanismes de certification adaptative, cumulative et shadow, passeports, preuves de coûts, requalification exact-SHA, intégrité et exception baseline historique. Une dérogation Atlas reste spécifique et ne devient pas une règle universelle. Ne pas substituer une preuve de récupération à une preuve de test ; les états différés restent distincts.
- Générer depuis les autorités existantes un livrable d'inventaire borné : identifiant d'origine, source/symbole, consommateurs, dépendances, invocation, effet, scope, test/contrat, propriétaire cible, décision (KEEP/MOVE/ADAPT/MERGE/RETIRE/DEFER), preuve et statut de migration. Aucun nouveau registre normatif. Vérifier l'absence d'entrées orphelines et de critères oubliés. L'inventaire historique reste consultable ; l'entrée agent reste compacte via #67.

### DOCU-002/003/004 — Architecture cible par responsabilités

Le découpage est une carte logique à confirmer par le code, pas une obligation de créer un répertoire ou une classe pour chaque ligne. Préférer les propriétaires existants et les frontières simples.

| Responsabilité | Cible |
|---|---|
| Identité, accès, missions, orchestration et ressources | Holding / owners #65 existants |
| Décision qualité, risque, impact, plan et critères | Noyau Doctor universel |
| Contexte, graphe, recherche de symboles | AI Context #67, Graphify et propriétaires de code intelligence existants, interfaces consommées par Doctor |
| Exécution et plugins | Exécuteur borné, registre et politiques MCP de Holding ; sélection par Doctor, aucun second runner global |
| Tests, checks et coût | Sélection/agrégation universelles ; commandes et assertions métier dans le profil/dépôt ; un seul batch nécessaire, preuves réutilisables strictement |
| Observabilité, performance, rapports | Owners de mesure et preuves existants ; noyau de synthèse ; instrumentation spécifique opt-in |
| Certification | Doctor coordonne et consolide, autorités indépendantes CI/natives/release restent distinctes |
| Règles et adaptateurs spécialisés | Profil/version du projet : Atlas App, web/API, autres langages, données/R&D, documents, etc. |

Pour chaque fonction : partir du test de comportement, séparer les données/règles métier de la logique générique, déplacer seulement ce qui le nécessite, préserver interfaces et résultats, mettre à jour les consommateurs, requalifier. Pas de façade supplémentaire permanente, cycles, singletons globaux, copies de politiques, moteur parallèle ou import massif au démarrage. Mesurer avant/après la surface de code, les dépendances, temps de démarrage, RAM au repos, coût des checks et nombre de lectures ; ne jamais supprimer un test pour atteindre un objectif de réduction. L'ancien chemin reste actif pour les fonctions non migrées, avec un seul propriétaire de décision par projet à chaque étape ; retirer les ponts transitoires seulement après parité et recette.

### DOCU-005 — Analyse des capacités manquantes et sélection de nouveaux outils

Faire une étude par **besoin prouvé**, non par nombre de plugins. Repartir des 34 décisions Atlas, des 21 candidats #60 et compléments (Semgrep, pip-audit, Playwright, llmfit #61), du registre réel et des routes de qualification. Distinguer rejet pour spécificité Atlas d'un rejet universel. Ruff/zizmor sont les deux scanners tiers autorisés en automatique côté Atlas sous conditions ; py-spy/psutil et routes natifs existent ; les essais Hypothesis, parseurs/compression, ImageHash/fontTools ne valent pas adoption globale. Les outils réellement installés sur PC/worker restent à sonder. Réutiliser le catalogue #60, ne pas créer une deuxième liste de vérité.

Couverture à examiner : code multi-langages (AST, symboles, dépendances, build/test/format natifs), sécurité/secrets/SBOM et dépendances, CI YAML/scripts, web et accessibilité, API et contrats, bases de données/migrations, données/R&D (schémas, unités, reproductibilité), documents (structure, contenu, rendu), performance/charge, validation native/mobile, qualité des agents et tests de leurs outils. Le profil déclare les besoins ; Doctor sélectionne le minimum pertinent, jamais toutes les familles systématiquement.

Premières pistes supplémentaires à comparer, **non adoptées et non présumées absentes** : Tree-sitter pour langages non couverts par Graphify/Serena/AST existant (https://github.com/tree-sitter/tree-sitter) ; axe-core via Playwright pour accessibilité web (https://playwright.dev/docs/accessibility-testing) ; Syft pour inventaire logiciel SBOM si la chaîne existante ne le produit pas (https://github.com/anchore/syft). Les autres besoins ne reçoivent un candidat qu'après preuve de lacune et étude des outils déjà présents. Évaluer les outils natifs du langage avant tout plugin.

Décision pour chaque besoin : lacune reproductible, propriétaire, alternative existante, gain de détection/parité, faux positifs/négatifs, coût RAM/CPU/IO/contexte/latence, version/licence/provenance, OS/langages, offline et permissions, installation opt-in et dépendances, intégration minimale au registre #60, témoins positifs/négatifs et rollback. États explicites DISCOVERED/SELECTED/AVAILABLE/INVOKED/VALIDATED ou NOT_RUN/BLOCKED/REJECTED selon contrats existants ; aucun outil déclaré prêt sur simple référence. Si aucun gain, conserver l'existant. #69 définit les besoins de qualité et leur recette, #60 reste propriétaire de l'intégration outillage générique ; coordonner sans rouvrir de chantier concurrent.

### Critères de sortie renforcés DOCU-006/007/009

- Aucun test obligatoire supprimé, perdu, neutralisé, ou transféré sans propriétaire ; toutes les 43 commandes initiales, 18 capacités et 9 Guardians ont une disposition justifiée, plus leurs dépendances et contrôles indirects découverts. Parité des fonctionnalités nécessaires, pas obligation de conserver les anciennes façades devenues inutiles.
- Les tests différés/conditionnels disposent de déclencheurs explicites, d'un état traçable et d'un propriétaire ; une preuve manquante ne devient jamais PASS. Réutiliser un résultat seulement avec identité complète, version/entrées et conditions admissibles ; préserver les tests à exécution directe obligatoire et gates indépendantes.
- Recette démontrant que l'installation d'un outil propre à Atlas n'est pas requise sur une mission web/API ou hors Git ; le noyau se charge sans Qt/DOFUS et sans checkout Dev. Ajout d'un projet ou d'une capacité par les interfaces existantes, sans changer le cycle central ni autoriser de commandes arbitraires. Démontrer le routage minimal et la poursuite de missions indépendantes si un outil est indisponible.
- Rapport d'audit exact-SHA : matrice de couverture complète, décision de chaque outil, diff de responsabilité et régressions, tests effectivement exécutés, limites natives, coûts comparables et plan de rollback. Ne pas imposer une nouvelle architecture de dossier avant DOCU-001 ni déclarer le transfert terminé à partir de cet inventaire initial.
