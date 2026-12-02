# Holding Opti V3 — audit exhaustif et cahier des charges exécutable

> **Statut : SPEC_ONLY / NOT_RUN.** Ce document versionné appartient à la PR Draft issue de [l'issue #62](https://github.com/r9327/Atlas-Holding/issues/62). Il ne correspond à **aucune optimisation implémentée** ni aucun benchmark réalisé. Base étudiée : `main@7813063b416ebaf945c0ededbfb8fdd448909a29`.

## Position dans l'ordre actif des PR — 02/12/2026

La [séquence canonique de #65](https://github.com/r9327/Atlas-Holding/blob/feat/holding-universal-hub-64/ROADMAP.md#ordre-de-réalisation) gouverne le développement : capacités et intelligence avant présentation. Étape 5 : optimisation du moteur, de l'intelligence, des services et des ressources avant le transport et l'UI complète. Baselines et garde-fous dès l'étape 1, mesures A/B après chaque changement pertinent ; les mesures web/mobile et de recette sont complétées lorsque ces surfaces existent. Aucun blocage artificiel ni gain inventé. L'ordre interne et toutes les exigences de cette PR restent conservés ; l'ordre de fusion suit les dépendances réelles et les certifications exact-SHA.

## Périmètre

Optimiser le runtime Windows local **Python, PySide6, SQLite, Ollama, MCP, Git, QA et agents** ; augmenter les missions réellement terminées tout en diminuant temps, tokens, contexte, mémoire, CPU, IO et erreurs. Toutes les bonnes pratiques pertinentes doivent être imposées **aussi au futur code** à travers les propriétaires canoniques existants et des tests ciblés. Les règles web hors objet ne justifient aucune dépendance serveur.

**Objectif polyvalent et coût complet :** Holding doit terminer davantage de missions correctement, avec moins de temps d'attente, de tokens de contexte et de réponse, d'appels modèle/MCP, de RAM/VRAM/CPU/I/O, de stockage, de temps de maintenance, de travail humain et de minutes CI. Évaluer ensemble **qualité finale, robustesse, simplicité d'architecture, facilité de développement et coût total**, jamais une économie de tokens qui crée des échecs, des réessais ou de la dette technique. Le projet peut être développé par des humains et **plusieurs IA (ChatGPT, Codex et autres), depuis un poste local ou directement sur GitHub** : mêmes contrats vérifiables, contexte de tâche court et versionné, reprise et handoff possibles sans dépendre d'un fournisseur d'agents. L'orchestration de modèles dans Holding demeure **local-first avec Ollama**, aucune API cloud payante ni télémétrie externe activée par défaut ; l'interface multi-fournisseurs reste extensible pour une utilisation future explicitement choisie. Publier les comparaisons avant/après à qualité et sécurité constantes (missions réussies, latence, consommation, interventions, tests/CI, coût estimé des opérations payantes uniquement si elles existent), sans économie chiffrée inventée.

**Méthode par lot — mêmes garanties qu'Atlas, adaptées à Holding :** préflight au SHA exact et lecture des propriétaires, demandes/risques et PR concurrentes ; choisir les contrôles existants `tools.ai_policy_check`, `tools.architecture_guard` et, pour un dépôt cible Atlas, Doctor/Graphify selon impact. Établir une baseline pertinente, appliquer des changements limités, effectuer tests ciblés et A/B, auditer diff/commit, puis conserver la preuve et le prochain handoff. Réserver certification complète, tests Ollama et Windows nécessaires au HEAD final ; aucun `NOT_RUN` n'est un `PASS` et aucun FULL systématique à chaque lot.


À relire avant développement : `AGENTS.md`, `AI_ENTRYPOINT.md`, `ZERO_TRUST_RULES.md`, `docs/HOLDING_CERTIFICATION.md`, `docs/TOOLCHAIN.md`, `docs/LOCAL_MCP.md`, `docs/ARCHITECTURE_REGRESSION_GATE.md`, `docs/QUALITY_RELEASE_GATES.md`, `docs/WINDOWS_LIVE_ACCEPTANCE.md`. Appliquer `tools.ai_policy_check` pour IA/plugin et `tools.architecture_guard` pour refactor Holding ; appliquer Graphify/Doctor exact-SHA dans les dépôts cibles concernés. Distinction absolue entre code, tests, CI, vrais essais Windows et release.

## Extension de périmètre — architecture universelle (#64, 02/12/2026)

La classification APPLIED/PARTIAL/ABSENT/N/A ci-dessous décrit le runtime Windows audité en novembre ; elle reste historique, pas un verdict sur la future interface web. Les 47 IDs HOPT-001…047 et leurs exigences ne sont ni remplacés ni diminués. Le serveur, la PWA et le worker distant doivent bénéficier des mêmes garde-fous, selon leur impact réel. #64 possède le protocole, les contrats d'identité/autorité et les services ; #63 possède l'optimisation, les mesures et la prévention des régressions. Appliquer les protections utiles dès HUB-01/02 ; terminer les comparaisons A/B après stabilisation des nouveaux parcours. Ne pas bloquer le premier MVP par des optimisations hypothétiques.

## Audit des 31 règles

Les statuts sont **issus d'un contrôle statique de sources**, pas d'un test natif. Chaque ligne HOPT-001…031 devra disposer d'un état confirmé, de fichiers, tests, coût utilisateur, benchmark avant/après ou `NOT_APPLICABLE` motivé.

| ID | Règle | Statut initial | Code/propriétaire à examiner | Adaptation ou absence d'objet |
| --- | --- | --- | --- | --- |

| HOPT-001 | Skeletons et progression visible | PARTIAL | `holding/project_chat_ui.py` | États de génération et premier résultat, sans faux pourcentage |
| HOPT-002 | Images adaptées WebP/AVIF | N/A | Qt images | Décoder à la taille/UX uniquement si futur écran images |
| HOPT-003 | Éviter doublons appels API | PARTIAL | `holding/mcp_cache.py`, `holding/document_cache.py` | Dédupliquer appels identiques sécurisés avec SHA et TTL |
| HOPT-004 | Debounce des filtres et recherches | N/A | `holding/control_center_ui.py` | Debounce seulement pour filtres réellement lourds |
| HOPT-005 | Pagination des listes et réponses | PARTIAL | `holding/control_center_projection.py` | Pagination stable des missions, historique, journal |
| HOPT-006 | CDN assets statiques | N/A | Windows offline | Écarter tout CDN obligatoire |
| HOPT-007 | Tâches lourdes hors UI | APPLIED | `holding/project_chat_ui.py`, `holding/bounded_process.py` | Qt libre ; queue/worker bornés, contrôle STOP/cancel |
| HOPT-008 | Élimination requêtes N+1 | PARTIAL | `holding/control_center_projection.py` | Regrouper SQL pour preuves UI mesurées, compte de requêtes |
| HOPT-009 | Compression HTTP | N/A | IPC/MCP | Comparer compression de cache/IPC seulement si utile |
| HOPT-010 | Redis partagé | N/A | `holding/state_store.py` | Écarter Redis ; SQLite locale owner |
| HOPT-011 | Dépendances JavaScript inutiles | N/A | imports Python | Lazy imports et dépendances Python facultatives |
| HOPT-012 | Timeouts externes | PARTIAL | `holding/ollama_protocol.py`, `holding/mcp_policy.py` | Délai global, retries et erreurs structurées par service |
| HOPT-013 | Streaming IA | ABSENT | `holding/ollama_protocol.py` | Streaming LLM progressif facultatif ; aucun JSON partiel appliqué |
| HOPT-014 | UI optimiste | N/A | commits/permissions | Mutation seulement après preuve/rollback |
| HOPT-015 | Images hors écran différées | N/A | Qt images | Lazy assets Qt conditionnel |
| HOPT-016 | Parallélisme indépendant | PARTIAL | `holding/process_agent.py`, `holding/service.py` | Lectures concurrentes seulement si ressources et permissions le permettent |
| HOPT-017 | Index SQLite mesurés | PARTIAL | `holding/schema.py`, `holding/state_store.py` | EXPLAIN + index ciblés, pas de sur-indexation |
| HOPT-018 | Tracing corrélé OpenTelemetry | ABSENT | `holding/learning.py`, preuves | Tracing local mission→tool→modèle→Doctor→GitHub, exporter seulement si autorisé |
| HOPT-019 | Proximité serveur/base | N/A | SQLite | SQLite locale |
| HOPT-020 | SSR/SSG | N/A | Qt/PySide6 | Écarter SSR |
| HOPT-021 | Scripts tiers différés | N/A | importations Python | Retarder plugins facultatifs, pas de script JS |
| HOPT-022 | Découpage JavaScript | PARTIAL | imports Python | Équivalent : lazy Python Qt et loaders de modules |
| HOPT-023 | Virtualisation listes Qt | PARTIAL | `holding/control_center_ui.py` | Tester QTableWidget sur gros historiques, éventuellement QAbstractItemModel |
| HOPT-024 | Réduction SELECT * | PARTIAL | `holding/state_store.py` | Audit SELECT * et parité des décodeurs |
| HOPT-025 | Pool DB côté serveur | N/A | SQLite WAL | Pas de pool serveur ; mesurer locks/transactions |
| HOPT-026 | Rendus UI ciblés | APPLIED | `holding/control_center_ui.py` | Réutiliser cellules Qt, éviter repaint complet |
| HOPT-027 | Cache-Control et cache local versionné | PARTIAL | `holding/mcp_cache.py`, `holding/document_cache.py` | Cache local vérifié, borné, versionné et invalidation exacte |
| HOPT-028 | Équilibrage de charge | N/A | `holding/engine.py` | Conserver un writer Git, pas répartir les mutations |
| HOPT-029 | Optimisation WOFF2 fonts | N/A | polices Qt | Polices natives ; aucune exigence WOFF2 |
| HOPT-030 | Monitoring/perf réelle | PARTIAL | `holding/ollama_observation.py` | RAM processus et LLM distinctes, tokens et latence p95/p99 locaux, PostHog opt-in |
| HOPT-031 | Scénarios PC/réseau contraints | PARTIAL | `holding/resource_guard.py`, `docs/WINDOWS_LIVE_ACCEPTANCE.md` | Windows bas débit/low spec, téléchargement/reprise, charge modèle réelle |

### Bilan statique

- **2 règles déjà appliquées** au niveau mécanisme : #7 workers hors UI, #26 cellules Qt mises à jour de manière ciblée.
- **13 partiellement appliquées** : ne pas les déclarer terminées.
- **2 absentes** : #13 streaming IA et #18 tracing distribué/OTel. Une alternative locale peut être préférable à OTel ou PostHog.
- **14 sans objet au sens web** ; examiner uniquement leurs équivalents natifs.
- Le code vérifié utilise `stream:false` pour `/api/chat` avec patch JSON complet. Le streaming ne doit pas provoquer d'écriture de patch incomplet.
- `StateStore.__init__` exécute `PRAGMA integrity_check` à l'ouverture ; `claim_next` et le snapshot UI balaient des missions/preuves : **hypothèses de profilage**, pas bugs confirmés.

## Requalification des 31 règles par environnement

- HOPT-001/004/005/014/023/026 : interface mobile réactive, pagination/cursors stables, état serveur faisant autorité ; statut optimiste seulement provisoire et réconcilié, jamais DONE avant preuve. HOPT-002/015/029 : images/polices adaptées seulement si présentes, pas de ressource tierce obligatoire.
- HOPT-003/009/012/013/027 : éviter requêtes répétées, ETag/cache scoped sans fuite inter-projet, compression mesurée, timeouts et reconnexion, flux d'événements borné ; envoi d'ordre idempotent et reprise du suivi. Le flux partiel n'applique ni patch ni résultat non validé.
- HOPT-006/010/019/020/025/028 : réévaluer CDN, cache partagé, placement données, rendu initial, pool DB, répartition de charge selon la topologie VPS/PC réelle. SQLite et un seul serveur restent des choix possibles ; aucun Redis/CDN/SSR/microservice/cluster imposé sans mesure. Pas de second écrivain ni de scheduler métier concurrent.
- HOPT-007/008/011/016/017/018/021/022/024/030/031 : mesurer aussi serveur et worker séparément, nombre de requêtes/latence, contention, dépendances web, chargement différé, lecture parallèle bornée, tracing et mobiles/réseaux lents. Conserver les preuves Windows locales existantes et requalifier chaque N/A avec justification par surface.

## Optimisations supplémentaires — HOPT-032 à HOPT-047 (issues #62)


- **HOPT-032** — Contexte LLM borné, sélection sémantique du code et suppression des doublons de tokens, sans perte de prérequis ni d'identité de tâche.
- **HOPT-033** — Benchmark de modèles local indépendant : qualité, tool calling, sécurité, latence, contexte utilisable, RAM/VRAM et critères comparables exact-SHA ; llmfit seulement consultatif.
- **HOPT-034** — Streaming facultatif et interruptible pour interface et génération, sans appliquer de JSON/patch incomplet et sans déranger le propriétaire actuel de la persistance.
- **HOPT-035** — Profilage des traitements et des requêtes SQLite, index planifiés selon EXPLAIN, contention, integrity_check à l'ouverture, récupération ciblée des missions et audit de N+1 dashboard.
- **HOPT-036** — Backpressure par modèle, mission, worker, MCP et réseau : limites de files, nombre de jobs, réessais exponentiels avec jitter et budgets, déduplication/idempotence, annulation sûre.
- **HOPT-037** — RAM arbre complet Holding et CPU/IO/VRAM mesurés : repos <=250 Mio, normal 250–350 Mio, plafond <=400 Mio hors inférence IA ; audit lourd et Ollama séparés.
- **HOPT-038** — Pilotage stable multi-heure avec freeze UI, arrêt/reprise, fuite de workers/timers/signaux, absence de doublons Git et respect strict Pause/STOP.
- **HOPT-039** — Observabilité locale sensible : corrélation mission→agent→modèle→outil→Doctor→GitHub, erreurs, tokens, temps avant résultat, p50/p95/p99, coût et overhead ; aucun secret ni export automatique.
- **HOPT-040** — Règles permanentes applicables aux nouvelles PR et nouveaux modules dans les propriétaires canoniques AI_ENTRYPOINT/AGENTS, architecture_guard et QA existants, avec fixtures de régression conditionnelles et sans nouvelle CI lourde par commit.
- **HOPT-041** — Tests natifs Windows offline/instable/disque lent, installation/reprise, Ollama réel et 1/plusieurs projets ; différencier tests unitaires, CI, natif et release, preuves sur SHA exact.
- **HOPT-042** — Évaluation ciblée Ponytail, Addy Osmani agent-skills, OmniRoute, Perplexity, PostHog, Playwright, agent harness et Harness.io, avec statut réellement installé/actif/planifié et décision de réutilisation ou rejet.
- **HOPT-043** — Architecture fournisseurs LLM extensible local-first : utiliser Ollama maintenant ; prévoir providers cloud seulement comme interface et capacités, sans frais, secrets ou API activée implicitement ; comparer routage existant avant OmniRoute.
- **HOPT-044** — Réemploi caches locaux MCP/documentaires, cache de sources/version et mesures cold/warm, invalidation atomique, SHA et provenance ; ne jamais annoncer un résultat périmé comme frais.
- **HOPT-045** — Protection des données et droits : aucune télémétrie PostHog sans opt-in, aucun paiement Perplexity/LLM sans consentement, moindre privilège MCP, isolation exécuteur, pas de nouveau moteur équivalent.
- **HOPT-046** — Compatibilité des chantiers existants : PR #9 setup/release, #60 OSS, #61 llmfit ; ne pas modifier leur périmètre sans coordination des owners et audit des diffs.
- **HOPT-047** — Preuves de fin par lot : baseline + A/B comparable, tests ciblés, revue de chaque commit + audit global, architecture_guard/ai_policy_check selon risque, CI Holding exacte et vrais essais Windows séparés.

## Outils externes et Harness

| Outil | État dans Holding observé | Décision V3 |
| --- | --- | --- |

| **Ponytail** | Non démontré comme plugin installé ; équivalent interne `tools/architecture_guard.py` | Adapter principes anti-complexité sans nouveau propriétaire ; benchmark de faux positifs |
| **Addy Osmani agent-skills (24 + méta-skill)** | Trois skills locaux spécifiques déjà présents ; pas de pack installé prouvé | Reprendre uniquement pratiques utiles de performance, contexte, code review, sources, debugging |
| **OmniRoute** | Absent du registre canonique vérifié | Évaluer pour interface providers future ; aucun service cloud payant, ni gateway systématique maintenant |
| **Perplexity** | Non intégré | Éventuelle capacité de recherche Web publique, facultative, consentement réseau/coût/provenance ; offline sinon |
| **PostHog** | Non intégré | Pas de télémétrie silencieuse ; traces locales d'abord, export/opt-in plus tard uniquement si validé |
| **Playwright** | Déclaré comme option browser.e2e dans `docs/TOOLCHAIN.md`, pas de preuve d'exécution | Utilisable pour pages web, ne remplace pas pytest-qt/pywinauto ou UI Qt native |
| **Agent harness** | Existant partiel : `holding/engine.py`, `service.py`, `state_store.py`, `process_agent.py`, QA | Améliorer reprise, délégation, limites et preuves existantes ; pas d'orchestrateur parallèle |
| **Harness.io** | Non intégré | Pas de seconde CI/CD tant que GitHub Actions couvre le besoin ; ne pas confondre avec agent harness |
| **llmfit** | PR #61 Draft SPEC_ONLY | Conseiller local optionnel, propriétaire du choix final `model_selection.py` et mesures réelles |
| **Open source 21 projets** | PR #60 Draft, catalogue documentaire | Réutiliser étude de #60, comparer coût/efficacité, ne pas installer 21 outils par défaut |
| **Installateur Windows** | PR #9 Draft | Tests/mesures et absence de régression V3, propriétaire du setup reste #9 |


Ces projets ne sont **pas** implicitement autorisés à installer, modifier une machine, consommer des tokens payants, collecter des données ou contacter Internet. Les capacités réseau optionnelles et fournisseurs de modèles doivent rester désactivés par défaut. Ollama est prioritaire, avec abstraction minimale des fournisseurs cloud pour une éventuelle activation future **sans refonte, mais pas d'API payante maintenant**.

## Budgets et preuves

**Holding hors processus d'inférence IA** : repos ≤250 Mio, fonctionnement normal 250–350 Mio, pic ordinaire ≤400 Mio selon `docs/QUALITY_RELEASE_GATES.md`. Les campagnes Doctor/Graphify lourdes et l'inférence Ollama sont mesurées séparément, sans dissimuler leurs processus. Mesurer RAM RSS/process-tree, CPU, IO, VRAM réellement observée, temps au premier résultat, latence complète, p50/p95/p99, prompt/response tokens, consommation et réussite sans régression.

**Scénarios déterminants :** 1 / 100 / 1 000 missions selon capacité réelle ; migrations, corruption et contention SQLite ; 10/20/50 cycles UI, une longue session, surcharge du modèle, arrêt au milieu d'un appel, crash/restart, offline/reconnexion, quota épuisé, 1 seul writer, tests sûrs de retry et de checkpoint. Utiliser exactement le même modèle, digest, corpus, `num_ctx`, source et conditions matérielles avant/après. Les modèles seuls ne peuvent pas se donner un PASS.

## Garde-fous obligatoires sur tout futur code

- **Nouvelle IA/modèle** : évaluer qualité et tool calling avant adoption, preuve SHA/version/context, num_ctx et RAM/VRAM bornés, pas deux modèles lourds.
- **Nouvelle requête SQLite** : chemin chaud profilé, index EXPLAIN, colonnes strictement utiles, transactions courtes, migration/idempotence.
- **Nouvelle vue Qt** : thread UI libre, limitation des tâches, pas de listes reconstruites sans nécessité, fermeture et invalidation ciblées.
- **Nouveau cache** : limite octets/objets, source SHA+version, TTL/fraîcheur et invalidation atomique, secret interdit.
- **Nouveau MCP** : priorité local vérifié, permission minimale, quotas/timeouts/réponse bornés, provenance, tests d'injection, offline sain.
- **Nouvelle mission/workflow** : backpressure, arrêt/reprise sûre, pas de mutation parallèle Git, pas de preuve auto-attribuée.
- **Nouveau fournisseur externe** : interface locale extensible, aucun coût ni telemetry ni secret activé par simple présence.
- Tester par **fixtures de régression injectées** que le contrôle remonte le vrai défaut et ne bloque pas des règles `NOT_APPLICABLE`. Pas de second moteur ni de FULL sur chaque commit.

## Une PR, lots de réalisation

**A — baseline / ownership** : audit à SHA exact, métriques et comparateurs, cartographie 31 règles/16 compléments, lecture des PR actives.  
**B — LLM / contexte / MCP** : suppression doublons vérifiés, tokens et prompt context, outils, gestion charge, streaming facultatif si utile.  
**C — SQLite / runtime / Qt** : requêtes et index après profilage, cycle workers, lifecycle UI et pression mémoire.  
**D — Observabilité et qualification** : traçabilité locale per-mission/agent/tool/model, benchmark vrai matériel sans exports secrets.  
**E — Avenir** : contrats canoniques, tests de garde conditionnels, règles performance anti-régression utiles à **toutes futures PR**.  
**F — fin** : tests ciblés pendant Draft, diff + revue logique commit par commit puis globale, `Holding Certification / Required` exact SHA une fois Ready ; essai natif Windows distinct.

## Compléments de réception des lots A–F — serveur, mobile et longues missions

| Lot | Critères ajoutés aux IDs existants |
|---|---|
| A | Inventaire par surface PC/VPS/PWA et service, baseline reproductible : latence d'acceptation d'ordre, temps avant première action utile, temps de setup/dev/tests/attente, succès et interventions. Aucun score auto-déclaré. |
| B | HOPT-032/033/034/036/043/044 : contexte par projet borné, checkpoints compacts avec sources et prochaine action, résultats d'outils paginés, cache isolé et invalidé selon preuve, appels regroupés. Test de saturation réelle, changement de modèle sûr et poursuite de lots sans GO. |
| C | HOPT-035/036/037/038 : contention et files bornées, concurrence multi-projet, quotas CPU/RAM/VRAM/disque, un writer par cible, GPU local et redémarrage. Vérifier les leases/fencing/idempotence implémentés par #64 sans recréer de logique métier. Mesurer aussi mémoire et charge VPS séparément ; définir budgets web/VPS après baseline, conserver 250/350/400 Mio Windows hors inférence. |
| D | HOPT-039/041/042/045 : traces corrélées projet/mission/worker/attempt, secrets expurgés, p50/p95/p99 et coût complet. Tests de plusieurs heures, téléphone verrouillé, crash worker, réseau intermittent, reprise et lots indépendants ; comparer productivité vérifiée sur plusieurs services et un dépôt hors Atlas. |
| E | HOPT-040/045/046 : appliquer les contrôles conditionnels aux nouveaux modules web/serveur/worker, isolation des projets, cache et permissions, aucun export externe implicite ; utiliser le guard existant et tester ses consommateurs avant de le modifier. |
| F | HOPT-047 : preuves A/B à qualité/sécurité égales sur les scénarios réels concernés, tests ciblés puis certification exacte finale, recette serveur/worker/mobile et Windows distincte. Un objectif multi-heure n'est pas une garantie ; arrêt motivé et checkpoint si limite réelle. |

Mesurer les répétitions d'analyses, relances manuelles, contexte injecté, appels modèles/outils, tokens, tâches utiles terminées et temps actif ; ne pas optimiser le nombre de tokens au détriment de la qualité. #60 apporte les outils d'évaluation justifiés, #61 les observations matériel ; #9 distribue le worker, #64 possède les services et le transport. Le contrat source #62 doit référencer cette requalification ; aucun ID supplémentaire HOPT n'est créé.

## Frontières de PR

- **#9 Release/Windows** : ne pas coder la distribution en doublon.
- **#60 OSS** : 21 projets recensés uniquement ; intégrer les bons candidats dans leurs owners à l'issue d'une vérification.
- **#61 llmfit** : advisor optionnel SPEC_ONLY ; sélection finale = `holding/model_selection.py`, benchmark réel et consentement utilisateur.
- **Atlas #367** : optimiser Atlas dans son dépôt, pas le déplacer dans Holding ; réutiliser son protocole Doctor sans le dupliquer.

## Implémentation partielle — HOPT-027/044, cache documentaire

Le propriétaire `holding/document_cache.py` conserve les mêmes clés,
formats et vérifications SHA-256. Un replay identique ne réécrit plus
le pointeur (fichier temporaire, fsync, rename évités), un miss en lecture
ne crée plus de répertoire, et les lectures de pointeur/blob sont
bornées à la limite + 1. Le comptage du quota s'arrête dès la limite,
sans matérialiser tous les noms. Test A/B déterministe : 2 écritures
au premier store ; 10 replays identiques faisaient 10 écritures de
pointeur par la logique précédente, la nouvelle assertion exige 0
tout en rejetant le blob corrompu. Ce comptage n'est pas une mesure
native de latence/RAM/IO ni une preuve de quota disque global :
collecte d'objets orphelins et concurrence interprocessus restent à
traiter séparément. Tests ajoutés, statut PARTIAL, aucun gain temporel
chiffré sans exécution.

## Implémentation partielle — HOPT-012/036/040, processus bornés

Le superviseur `holding/bounded_process.py` possède désormais la capture
des deux pipes avec budget d'octets strict, réveil sur débordement,
arrêt des descendants avant livraison du résultat. Suppression des deux
fichiers temporaires de capture par invocation ; le chemin
`probe_process.run_probe` devient un adaptateur texte de ce propriétaire,
sans seconde implémentation Win32 Job. Exceptions timeout/IO et sortie
texte de l'inventaire préservées. Les processus sont des outils de confiance :
le groupe POSIX/Job Windows n'est pas une isolation réseau ou filesystem.
Tests de processus réels (sorties exactes, débordements, descendants,
aucun fichier temporaire de capture) dans la suite inventaire existante ;
aucune mesure native globale RAM/CPU/latence annoncée. PARTIAL.

## Simplification maximale — axe permanent d'Opti V3, validé le 02/12/2026

**Objectif utilisateur : simplifier au maximum Holding, réduire sa complexité accidentelle et son coût de maintenance, sans sacrifier les fonctionnalités utiles, l'autonomie, la sécurité ni les preuves.** Ce complément précise les 47 exigences existantes, ne crée pas une deuxième roadmap ni de nouveaux IDs HOPT. Priorité à la cause racine, à la suppression justifiée plutôt qu'à l'ajout de couches. Ne pas chercher une réduction arbitraire de LOC ou une note artificielle.

### Répartition et critères de réception

| Lot / exigences existantes | Travail concret et preuve attendue |
|---|---|
| A — HOPT-040/046/047 | Cartographier responsabilités, dépendances, imports, points d'entrée, états, transactions, règles, caches, exécuteurs et tests sur la base réelle. Reprendre l'inventaire du moteur #65 et de Doctor #69, ne pas les refaire. Identifier doublons, chemins inutilisés, wrappers sans valeur, abstractions prématurées et hot paths ; confirmer par consommateurs statiques/dynamiques et tests. Pour chaque candidat : KEEP / MERGE / SIMPLIFY / REMOVE / DEFER, owner, raison, risque et preuve. |
| B — HOPT-003/012/032/034/036/043/044 | Un seul mécanisme canonique par responsabilité ; mutualiser requêtes, cache, supervision de processus, timeouts, retries et normalisation des résultats lorsque les contrats concordent. Préférer API simple et fonctions directes ; chargement paresseux des outils facultatifs. #67 possède la lecture compacte et les règles de routage ; réutiliser ses résultats, ne pas refaire un routeur. |
| C — HOPT-016/017/024/035/036/038 | Mesurer `StateStore.claim_next` / `choose_next` : lecture de toutes missions et grants sous transaction, revalidation du DAG et tri des READY. Corpus 100/1000/10000 missions, temps de verrou, latence, mémoire, contention, requêtes ; optimiser seulement si coût confirmé, via sélection ciblée et version/invalidation transactionnelle, sans deuxième scheduler. Examiner également les scans de maintenance répétés. |
| C — HOPT-036/038/040 | Réparation QA équitable : `qa_repair.py::requeue_one` choisit un candidat par LIMIT 1, potentiellement épuisé ou non réparable, et le résultat est ignoré par `service.py::_maintain_queue`. Reproduire avec deux missions indépendantes ; corriger sous #65 (HUB-02c/d), ne pas réécrire ce code en parallèle dans #63. #63 mesure coût de maintenance, progression utile et absence de boucle. Tester également concurrence QA (réservation, SHA/attempt, expiration, STOP, clôture tardive) sous #65/#69. |
| C/E — HOPT-040/045/046 | `StateStore` et `HoldingService` : simplifier frontières et responsabilités, limiter couplage, effets implicites, duplication de transitions et accès DB dispersés ; conserver atomicité, ACL, fencing et compatibilité. Pas de découpage cosmétique, de microservices locaux ou de nouvelle couche de repository par principe. Le changement fonctionnel ou de contrat du moteur appartient à #65 ; #63 porte les optimisations compatibles après coordination des chemins. |
| D — HOPT-018/030/037/039/041 | Consolider les métriques et journaux existants, un événement source par opération, projections compactes et diagnostics exploitables ; évaluer durée utile, étapes répétées, tests réutilisés, latence, ressources, frais et interventions. #60 reste propriétaire des adaptateurs d'outils, #69 des verdicts/mesures qualité, #63 de la comparaison transversale. Pas de second collecteur ni télémétrie obligatoire. |
| E — HOPT-040/042/045 | Étendre seulement les lacunes prouvées d'architecture_guard et ai_policy_check : cycles, duplication sémantique significative, frontière UI/serveur/worker, imports coûteux et contrôles de simplicité ; réutiliser Ponytail et le futur Doctor #69 selon leur owner, sans nouveau gate parallèle. Tests positifs et négatifs ; éviter faux positifs systématiques. Évaluer un outil externe seulement si gain concret supérieur à solution native. |
| F — HOPT-047 | Preuves avant/après par lot : même workload/OS/configuration, comportement, tests obligatoires et scénarios de panne, nombre de responsabilités/chemins supprimés et dépendances réellement éliminées, latence, RAM/CPU/IO et temps de maintenance mesurables si pertinents. Documenter toute hausse justifiée. Revue commit et diff intégré, tests ciblés, certification finale exacte-SHA ; aucun PASS réutilisé hors contrat. |

### Règle de décision permanente

1. Identifier besoin et propriétaire ; conserver ce qui fonctionne et apporte une valeur.
2. Privilégier supprimer le travail inutile, mutualiser, puis optimiser l'existant ; ajouter un composant seulement si lacune démontrée. Une seule autorité par état, décision, politique, outil et preuve ; une façade de compatibilité transitoire doit avoir un motif et condition de retrait.
3. Ne jamais supprimer sur un simple graphe, un compteur de références ou une couverture faible. Examiner consommateurs dynamiques, contrats externes, données historiques, migrations, workflows et tests différés ; rollback et parité obligatoires.
4. Refuser toute simplification qui affaiblit droits, séparation codeur/auditeur, signatures, lease, reprise, durabilité, intégrité des données, critères métier ou gates. Ne pas supprimer de test obligatoire ; éviter les répétitions uniquement par preuve compatible et vérifiée.
5. Prioriser le moteur local utilisable sur de vrais lots (dont un bloqué, un indépendant et une reprise) avant extension UI/VPS. Préparer les travaux indépendants tôt sans bloquer sur un plugin optionnel. Mesurer le bénéfice utilisateur et la facilité de modification, pas la quantité de code produite.

### Dispatch et responsabilité

A et corpus de mesures dès maintenant ; B/C/D/E parallélisables uniquement sur propriétaires/fichiers disjoints et contrats stabilisés. Préserver le P0 #67 indépendant. #65 corrige la logique métier (équité QA, concurrence, état et ordonnancement), #69 refond le noyau de qualité et ses contrôles, #60 qualifie les plugins, #61 l'advisor, #9 distribue ; #63 porte les optimisations transversales, preuves A/B et règles permanentes. Utiliser le dispatch et les constats statiques de la [roadmap #65](https://github.com/r9327/Atlas-Holding/blob/feat/holding-universal-hub-64/ROADMAP.md) plutôt que dupliquer les plans. Les interfaces partagées et `tests/test_inventory.py` restent soumises à validation combinée. Une divergence future exige réconciliation explicite, jamais écrasement de branche ou fusion d'une spec seule.

**État de ce complément : SPEC_ONLY.** Les risques constatés restent à reproduire ; aucun changement d'architecture, gain de performance, test ou certification supplémentaire n'est affirmé. Les preuves historiques d'autres lots restent valables exclusivement pour leur périmètre et leur SHA. Aucun nouveau budget, abonnement, outil installé ni changement de permissions.

## Suivi

Chaque HOPT-001…047 doit passer à `VERIFIED`, `IMPLEMENTED`, `BLOCKED` ou `NOT_APPLICABLE` avec propriétaire, test, preuve, SHA, éventuel A/B, et statut Windows. Aucune ligne fermée avec seulement une promesse. **Aucun code/runtime/benchmark n'a été modifié ou exécuté lors de l'écriture de ce dossier.**
