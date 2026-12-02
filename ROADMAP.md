# Atlas Holding — ROADMAP CANONIQUE

## Direction active — plateforme universelle multi-projets et multi-services (02/12/2026)

**Contrat source : [#64](https://github.com/r9327/Atlas-Holding/issues/64).** Holding devient le point de pilotage permanent de projets de toute nature, Git ou non, depuis un téléphone ou un PC. Un petit serveur externe reçoit les ordres authentifiés et conserve leur état ; les workers autorisés, d'abord Windows et GPU local, exécutent les capacités disponibles. Dofus Atlas devient un profil spécialisé, non une condition de fonctionnement du noyau. Le parcours local hors ligne reste supporté après provisioning. L'utilisateur fixe les objectifs et délégations ; l'IA planifie, agit, vérifie et reprend sans GO répétitif dans ces limites.

**État : HUB-01/02/06/07 en implémentation partielle (#65).** Le registre, le plan de contrôle SQLite et l'import nommé sont en place. Préparation de migration réversible (backup STOP, copie inactive, grants désactivés et verrou de cutover), validée sur Ubuntu/Windows au SHA `03df0a84117b304aa4e11f69fab144c70f117502` ([run](https://github.com/r9327/Atlas-Holding/actions/runs/46878088192)). Service Documentaliste hors Git invoqué par opérateur, limites et reprise par exports immutables ; recherche indexée des missions HOPT-024/035 (fixture 1000 missions) : [tests ciblés Ubuntu/Windows](https://github.com/r9327/Atlas-Holding/actions/runs/46878695381) au SHA `e928bad79b8fba146f653f0851e40e766685f51a`. Raccordement du moteur Git local au scope, namespace de branches et checkout séparés : [tests Ubuntu/Windows](https://github.com/r9327/Atlas-Holding/actions/runs/46879661498) au SHA `0d660d62be34b63576537d7d069759bcf2fd13e4` (Git réel, agent fixture, QA_PENDING). Refus des consommateurs QA/R&D croisés et absence de probe au démarrage suspendu : [tests Ubuntu/Windows](https://github.com/r9327/Atlas-Holding/actions/runs/46880585340) au SHA `9b41998f066ebdfcaa67b703ba005867336eeaa6`. Nouveau reçu signé v2 lié au profil/dépôt/branche et CLI QA nommées : [validation ciblée Ubuntu/Windows PASS](https://github.com/r9327/Atlas-Holding/actions/runs/46881290512) au SHA `d272c864cce8e58e0f57e2bdda4db3a3c539099d`. Nouveau candidat HUB-02/07 : roadmap locale typée, grant dédié, Documentaliste sur l'ordonnanceur existant, reçu SHA-256 reproduit, replay immuable et clôture locale avec revalidation des artefacts ; [tests ciblés Ubuntu/Windows PASS](https://github.com/r9327/Atlas-Holding/actions/runs/46891014130) au SHA `d52f60dd484b24bece22ca5c1e27477c57fd0225`. HUB-06a : bundle de benchmarks épinglé et sélection QUALITY_FIRST sur tags/digests installés, budget et contexte exacts ; enrôlement initial réutilisé sans écrasement. Qualification à chaque dispatch et journal du modèle : [tests Ubuntu/Windows PASS](https://github.com/r9327/Atlas-Holding/actions/runs/46898470252) au SHA `ae4d8ab503041095a0015edc60a2e99add7167bb`. Routage sur demande autorisée, multiplexage équitable de services scoped et verrou de génération coopérant interprocessus ; tests ciblés du nouveau candidat à exécuter. [Contrat profils et commandes](docs/roadmap/PROJECT_PROFILES_V1.md). Restent notamment cutover et artefacts historiques, multi-dépôts, qualification QA et mutations GitHub scoped, MCP, autres services hors Git, amendement local, benchmarks natifs et routage des autres rôles, transport VPS/worker et recette. Aucune case de livraison cochée, aucun benchmark natif revendiqué.

**HUB-06 :** routage IA et orchestration validés Ubuntu/Windows (runs 46898470252 et 46899618490). **HUB-07 :** contrat de CI générique Git v3 et reçu lié au digest implémentés, qualification ciblée du nouveau candidat à exécuter. Pas de certification réelle non-Atlas.

**HUB-02 :** amendement local transactionnel, historique préservé et contrôle des versions concurrentes ; **HUB-07 :** contrôle de provenance run/job/check des workflows distincts épinglés. Qualification ciblée à exécuter.

### Registre actif et frontières

| Propriétaire | Rôle | Dépendances et sortie |
|---|---|---|
| [#65](https://github.com/r9327/Atlas-Holding/pull/65) / #64 | Identité, cycle de mission, services, protocole, serveur et UI distante | Lots HUB-01…08 ci-dessous ; réutilisation #20, #3, #11 et R&D existante |
| [#63](https://github.com/r9327/Atlas-Holding/pull/63) / #62 | Performance, qualité IA, contexte, ressources, mesures, prévention des régressions | Baselines et garde-fous dès le socle ; résultats A/B après stabilisation ; 47 IDs préservés |
| [#60](https://github.com/r9327/Atlas-Holding/pull/60) | Évaluation/adaptation des outils OSS | Préflight OS-L01 puis lots indépendants, seuls les outils justifiés sont adoptés ; pas de blocage global par les 21 candidats |
| [#61](https://github.com/r9327/Atlas-Holding/pull/61) | llmfit facultatif, aide au choix de modèles par worker/service | Inventaire local, sélection et benchmarks canoniques ; intégration setup #9 si retenu |
| [#67](https://github.com/r9327/Atlas-Holding/pull/67) / #66 | P0 lecture IA et premier ordre | AIR-001…008 ; indépendant d'Opti V3, dès maintenant, contexte compact sans perte de règles |
| [#69](https://github.com/r9327/Atlas-Holding/pull/69) | Refonte et migration du noyau qualité Doctor | DOCU-001…009 et ADV-01…09 ; consomme les contrats HUB-06/07 ; aucune deuxième orchestration ; parité avant bascule |
| [#9](https://github.com/r9327/Atlas-Holding/pull/9) | Installation, packaging, preuves Windows et release | REL-U01…05 ; validation de la composition finale, aucun contournement des preuves natives |

Les quatre PR historiques sont en Draft. #1–#7, #11 et #20 sont fusionnées ; #8 est fermée sans fusion, son interface a été portée dans #11. #25/#26/#28–#32 sont fusionnées ; #27 est fermée sans fusion, correctifs de saisie/reprise repris par #32 selon son contrat. #38 et #39 sont fusionnées. F02/F09/F10 ont avancé via #48–#59 (hors #57 fermée sans fusion comme doublon). Vérifier la couverture restante sur les sources/tests au SHA courant, ne pas rouvrir ni recopier les branches anciennes. #9 reste nonrelease : la dernière preuve Doctor Atlas observée en échec ne devient pas PASS par cette évolution.

### Lots universels — exigences stables et critères de réception

#### HUB-01 — Identités, isolation et migration (P0 ; entrée : socle main)

- [ ] HUB-01a : inventaire du moteur, registre de profils multiprojet #20, `ControlPlane.import_roadmap`, stockage et consommateurs ; distinguer code présent, profil de dépôt, projet logique et capacité effectivement exécutable. Réutiliser `project-profile/v1` et le registre existant, non un deuxième registre.
- [ ] HUB-01b : projets distincts dans un même dépôt, projets multi-dépôts et projets sans Git ; identifiants stables, espaces de données/livrables, préférences et historique séparés ; profil Atlas conservé, règles du dépôt cible au SHA courant lorsqu'il existe. Contrat typé projet/mission/service/capacité/worker et permissions bornées par ressource.
- [ ] HUB-01c : migration/version de schéma et sauvegarde réversible ; relecture de toutes les missions historiques sans perte, doublon ni élargissement de grants ; tests négatifs d'accès croisé, symlinks et chemins hors espace autorisé ; export/suppression explicites et sûrs.
- [ ] HUB-01d : aligner `AGENTS.md`, `AI_ENTRYPOINT.md`, `ZERO_TRUST_RULES.md`, `docs/USER_AUTONOMY_PROFILE.md` et contrats directement consommateurs après audit de règles ; conserver leur autorité, pas de copie parallèle. Réconcilier F01–F18 avec le plan machine existant sans modifier une source hashée sans régénérer son plan.

Sortie : deux projets isolés dont un hors Git, migration vérifiée, une mission non Atlas admissible et une mission Atlas conservant ses gates.

#### HUB-02 — Exécution autonome persistante (P0 ; dépend HUB-01)

- [ ] HUB-02a : réutiliser `holding/engine.py`, `state_store.py`, les contrats roadmap, replanification et recovery ; DAG, critères stables, révisions, priorité, tâches indépendantes, un écrivain par cible. Import exhaustif des roadmaps et diff ciblé si changement d'objectif.
- [ ] HUB-02b : contexte compact par projet, sources/version, décisions vérifiées et résultats réutilisables ; lire intégralement les documents pertinents sans répétition des preuves fraîches ; checkpoint après résultats utiles, prochaine action exécutable, budget de contexte/outils et anti-boucle mesurés (#63). Ne pas arrêter à un commit ou un test réussi.
- [ ] HUB-02c : état durable, IDs idempotents, tentatives bornées, changement de stratégie après stagnation, pause/reprise/annulation, séparation des blocages ; une panne ne remet pas les travaux vérifiés à zéro. Définir les frontières du journal d'exécution local et de l'autorité serveur avant transport ; pas de deuxième ordonnanceur métier.
- [ ] HUB-02d : preuve par étape, artefacts sourcés, invalidation limitée aux dépendances affectées, clôture automatique lorsque critères satisfaits. Test de roadmap longue, changement de directive et échec injecté ; tâches indépendantes poursuivies et zéro GO routinier.

Sortie : mission multi-lots rejouable, arrêt justifié et reprise vérifiée ; aucune réussite auto-déclarée.

#### HUB-06 — Routage intelligent IA/outils/ressources (étapes 2–5 ; fondations HUB-01/02 ; qualification locale avant raccordement HUB-05 à l'étape 6)

- [ ] HUB-06a : réutiliser `model_selection.py`, inventaire, tool registry et politiques MCP. Sélection automatique par tâche/service/capacité, qualité mesurée, modèle et worker disponibles, budget contexte, RAM/VRAM et coût ; GPU local prioritaire, cloud optionnel et budget payé 0 € par défaut.
- [ ] HUB-06b : planification équitable multi-projets, priorités et quotas, file bornée, un modèle lourd à la fois si nécessaire, parallélisme indépendant selon ressources et droits ; changement de modèle à checkpoint sûr. #61 fournit un avis matériel facultatif, non un second sélecteur.
- [ ] HUB-06c : outils déclarés, prêts, autorisés et éprouvés distingués ; #60 évalue/adapte seulement les capacités justifiées ; #63 mesure qualité, contexte, overhead, latence, retries et longue durée. Aucun accès réseau ou dépense accordé par une sortie IA.
- [ ] HUB-06d : tests sur plusieurs services et un matériel réel, modèle indisponible/OOM, context overflow, reprise compacte, échec de tool call, refus de faux PASS ; réutiliser la configuration saine avant nouveau téléchargement.

Sortie : choix automatique prouvé, au moins deux missions de types différents, arbitrage de contention et fallback explicite sans coût implicite.

#### HUB-07 — Services extensibles (étapes 2–5 ; dépend HUB-01/02 ; qualification locale avec HUB-06)

- [ ] HUB-07a : contrat d'adaptateur de service, paramètres validés, inputs/outputs typés, permissions, préflight, critères de preuve, annulation et reprise ; catalogue existant, aucun framework ou moteur d'agents parallèle.
- [ ] HUB-07b : développement générique sur dépôts autorisés, Git et tests adaptés au dépôt, profil Atlas spécialisé Doctor/Graphify ; validation sur dépôt non Atlas, projet multi-dépôts sans fusion implicite.
- [ ] HUB-07c : réutiliser R&D, recherche/documentaliste, simulations numériques/RC et mesures existantes ; projets hors Git, provenance/hypothèses/limitations, export des dossiers, révision interactive, résultats testables.
- [ ] HUB-07d : ajouter capacités analyse de données, création documentaire et automatisation de processus selon besoins et moyens réels ; fichiers/livrables versionnés, tests adaptés, limites d'accès et effets externes explicites. Une capacité absente est INDISPONIBLE, non simulée comme livrée.
- [ ] HUB-07e : extension future (nouveau langage, outil, modèle, domaine) via contrats/registry sans modifier le cycle métier ; essai d'un nouveau service isolé et contrôles négatifs de permissions.

Sortie : au moins un service code hors Atlas et un service hors Git réellement vérifiés ; les autres services sont qualifiés individuellement, jamais annoncés universellement disponibles sans preuve.

#### HUB-04 — Serveur externe et API durable (étape 6 ; après fondations HUB-01/02 et stabilisation locale HUB-06/07 ; contrats techniques préparables avant)

- [ ] HUB-04a : contrat API/worker versionné, authentification utilisateur et identité worker distincte ; autorisations serveur à chaque ressource, révocation, TLS, sessions sécurisées, protection CSRF si cookies, rate limits, validation des paramètres ; secrets hors prompts/Git/logs. Pas d'API shell générale.
- [ ] HUB-04b : ordres acceptés persistants, clé idempotente, affectation/claim atomiques, lease avec expiration et fencing/version ; rejet d'un worker périmé, réconciliation des effets externes déjà commis avant retry, prévention des doubles mutations. Une seule autorité sur l'état ; aucune promesse exactement-une-fois pour un effet externe non transactionnel.
- [ ] HUB-04c : stockage borné des messages, événements et artefacts par projet, permissions, quotas, rétention, sauvegarde/restauration testée et migrations compatibles ; suivi/annulation asynchrones. Redémarrage VPS sans perte d'ordre. Pas de secret dans les backups ou traces exportées.
- [ ] HUB-04d : déploiement reproductible sur petit VPS sans GPU ni LLM lourd obligatoire, healthcheck, maintenance, observabilité et budget d'hébergement à autoriser séparément. Choix de stack/hébergeur fondé sur exigences et mesures ; pas de microservices, Redis ou cluster imposé.

Sortie : API authentifiée, ordre durable, deux workers concurrents/lease expirée et restauration testés, aucune dépense implicite.

#### HUB-05 — Worker local distant (étape 6 ; contrat HUB-04 stabilisé ; raccordement HUB-06/07)

- [ ] HUB-05a : connexion sortante authentifiée au serveur (aucun port entrant sur le PC), appairage explicite, identité révocable, heartbeat, version et capabilities ; un worker déconnecté n'est jamais affiché comme disponible. Ordres en attente si PC éteint ; réveil facultatif sous autorisation et matériel compatible.
- [ ] HUB-05b : exécuter les tâches typées dans les worktrees/espaces autorisés, politique d'exécution existante, ressources et secrets minimaux ; checkpoint/local journal et fencing avant mutation ; aucune autorité déduite d'un prompt.
- [ ] HUB-05c : crash moteur/Ollama, redémarrage Windows, réseau instable, expiration lease au milieu d'une opération et reprise après réconciliation ; préserver le mode local sans serveur après provisioning, conflits offline explicitement traités.
- [ ] HUB-05d : limites CPU/RAM/VRAM/disque, annulation et arrêt des descendants, version de protocole et mise à jour/rollback sûrs ; installation intégrée par #9, pas de second setup.

Sortie : vrai worker Windows connecté, ordre reçu/exécuté avec reprise démontrée ; serveur et PC indisponibles traités séparément.

#### HUB-03 — Interface web/mobile et adaptation Windows (étape 8 ; après gate fonctionnel des étapes 1–7 ; contrats HUB-04/05/06/07 stabilisés)

- [ ] HUB-03a : web responsive installable si PWA supportée, authentification et navigation projets/services, chat/ordres/roadmaps, pièces jointes bornées, vue des résultats et décisions. Ne pas dépendre d'un fil ChatGPT.
- [ ] HUB-03b : lecture de l'état serveur, suivi incrémental/paginé, statuts en attente/en cours/bloqué/vérifié, reconnexion avec curseur, reprise de consultation, pause/reprise/stop réellement exécutés ; pas de faux pourcentage ni succès optimiste.
- [ ] HUB-03c : écran verrouillé, onglet fermé, téléphone hors réseau : ordre déjà accepté continue côté worker ; retour sur le même état, notification de fin ou décision nécessaire si canal autorisé et supporté. Pas de promesse de push iOS non vérifié.
- [ ] HUB-03d : contrôles d'accès par projet, affichage de la provenance des preuves, téléchargement sûr des livrables, clavier/accessibilité et réseau lent ; maintenir Control Center local et ses protections.

Sortie : vrai iPhone utilisable pour envoyer un ordre, verrouiller l'écran et récupérer le résultat sans garder le navigateur actif.

#### HUB-08 — Recette intégrée et livraison (P0 avant release ; dépend HUB-01…07)

- [ ] HUB-08a : parcours mobile → VPS → vrai worker GPU Windows → résultat, écran verrouillé, trois lots autorisés sans relance, modification d'objectif, projet Git et hors Git ; vraie preuve de qualité, pas de mock seul.
- [ ] HUB-08b : campagne ciblée de pannes : crash, coupure serveur/PC, expiration et concurrence leases, doublon d'ordre, token révoqué, annulation, isolement inter-projets, restauration et upgrade protocole. Aucun état faux ni perte.
- [ ] HUB-08c : #63 mesure A/B, succès, temps utile/setup/tests/attente, répétitions, tokens, appels, RAM/VRAM/CPU/IO et coûts séparés serveur/PC ; sessions multi-heures mesurées, pas de durée garantie. Respect des budgets Windows existants ; seuils VPS/web après baseline.
- [ ] HUB-08d : #9 reprend packaging, pins et REL-U01…05, tests natifs d'installation et mise à jour, provenance des binaires et gates de distribution ; pilote nonrelease distinct d'une release publique. Ne pas supprimer le gate Atlas pour masquer un échec.
- [ ] HUB-08e : inventaire exhaustif exigence → lot → preuve, audit de chaque commit et diff final, tests ciblés puis CI finale au SHA exact, vraie recette serveur/mobile/Windows et autorisations de publication. Les statuts CODE_DONE / VALIDATED / CERTIFIED restent séparés.

Sortie : version complète certifiée seulement quand toutes les exigences applicables sont prouvées et les décisions non déléguées résolues. Un MVP utilisable peut être testé en nonrelease sans prétendre livrer tous les services.

### Rattachement de l'Autonomie V2 (IDs d'origine conservés)

| Capacité | Lot propriétaire / coordination |
|---|---|
| F01, F15 | HUB-01/02 : conversation et décisions par projet |
| F02 | HUB-01/06 : préflight existant #48/#49/#51, étendu aux workers/services |
| F03, F08 | HUB-03 : suivi réel et notifications ; moteur produit les événements |
| F04, F06, F13, F17 | HUB-02/06 : stagnation, sandbox, régression et replay ; #60/#63 pour méthodes/mesures |
| F05, F16 | HUB-02/04/05 : rollback, reprise et arrêt d'un travail obsolète |
| F07, F18 | HUB-02 : mémoire vérifiée et réemploi ; #63 pour cache/contexte, #60 pour outils optionnels |
| F09, F11 | HUB-02 : critères traçables et livraisons ; conserver #50 |
| F10 | HUB-01/07 : réutilisation et consommateurs existants ; conserver #52–#59 hors doublon #57 |
| F12 | HUB-02/07 : dépendances PR, synchronisation et preuves du dépôt |
| F14 | HUB-05/06 : environnement et réparation autorisée ; #9 setup, #61 advisor facultatif |

Le tableau associe les responsabilités, non des états DONE. Chaque F-ID garde son contrat et sa preuve d'origine. Les changements de roadmap et leurs dépendances se font selon le contrat machine existant.

### Ordre de réalisation

**Ordre directeur validé par le porteur du projet le 02/12/2026 : capacités et intelligence avant présentation.** Cette section gouverne l'ordre des PR ouvertes et leurs lots, même si leurs numéros ou leur date de création diffèrent. Ne pas développer l'interface utilisateur complète tant que le moteur et ses capacités ne sont pas stabilisés et vérifiés.

| Étape | PR / lots propriétaires | Travail et condition de passage |
|---|---|---|
| P0 transverse | #67 — AIR-001…008 | Démarrer dès maintenant, indépendant de #65/#63 ; mesurer le premier ordre et la conformité, sans troncature des règles. |
| 1 | #65 — HUB-01 | Noyau universel, identités, isolation, migration et contrats communs. |
| 2 | #65 — HUB-02, fondations HUB-06/07 | Autonomie réelle, orchestration, persistance, reprise, intelligence et contrats de capacités ; essais ciblés sans UI complète. |
| 3 | #60 + #65 — HUB-07 ; #69 — DOCU-001/002/005 | Évaluer les OSS et intégrer les outils/services justifiés au moteur existant ; inventaire Doctor anticipable, contrat qualité compatible avec HUB-07, étude des lacunes. Qualification des services code et hors Git. |
| 4 | #61 + #65 — HUB-06 | Sélection automatique IA par tâche/service et ressources, benchmarks réels ; llmfit facultatif, jamais autoritaire. |
| 5 | #63 + #65 — HUB-02/06/07 ; #69 — DOCU-003…007 | Optimiser qualité, contexte, tokens, ressources et fiabilité sur baselines mesurées ; valider les 47 exigences applicables ; refondre et qualifier le noyau Doctor local et ses adaptateurs selon les contrats disponibles. |
| 6 | #65 — HUB-04 puis HUB-05 | Serveur VPS, protocole sécurisé, ordres persistants, worker distant et raccordement des services/routage déjà éprouvés localement. |
| 7 | #65 + #60/#61/#63/#67/#69 selon leurs owners | Gate fonctionnel avant UI : parcours sans UI complète, missions code/hors Git, sélection IA, sécurité, permissions, panne/reprise, transport et budgets éprouvés ; qualité universelle et preuves indépendantes qualifiées pour les capacités exposées. Corriger les blocages pertinents. |
| 8 | #65 — HUB-03 | Interface web/mobile et adaptation du Control Center Windows existant aux capacités et contrats stabilisés ; aucune logique métier dupliquée. |
| 9 | #65 — HUB-08, preuves #63/#67/#69 | Recette intégrée mobile/VPS/Windows, vrais modèles et outils, pannes, sécurité, performances et clôture ; qualification Doctor sur les parcours distribués exposés ; preuves exact-SHA. |
| 10 | #9 — REL-U01…05 | Composition finale, installation automatique, packaging, recette Windows et distribution ; dernière PR de livraison, aucun contournement Doctor. |

**Ordre de pilotage des PR : #67 (P0 indépendant) en parallèle ; #65 (socle et intelligence) → #60 (outils/services), #61 (sélection IA), #69 (Doctor, par lots), #63 (optimisations et mesures) selon leurs dépendances → #65 (transport, validation moteur, interface et recette) → #9 (distribution).** #65 reste propriétaire de ses lots ; cette séquence ne demande pas de fusionner la même PR deux fois. Les fondations ou contrats nécessaires à d'autres branches peuvent être intégrés par une sous-PR cohérente, certifiée et reliée à #65, puis les branches réconciliées sans duplication. Ne jamais créer une dépendance circulaire de fusion, ni considérer une PR Draft comme une dépendance livrée. L'ordre de fusion effectif suit le DAG des dépendances réelles et les gates exact-SHA ; #9 reste dernière.

Parallélisme intelligent : baselines et garde-fous #63 dès le socle, préflight OS-L01 et étude #61 dès que leurs entrées sont disponibles, lots indépendants sur fichiers/worktrees distincts. Les optimisations et tests accompagnent chaque étape ; les étapes 3–5 ne sont pas une attente artificielle de tous les 21 OSS ni de l'adoption de llmfit. Les contrats et clients CLI/API, projections existantes et écrans strictement techniques nécessaires aux tests sont autorisés avant l'étape 8 ; pas de design complet, PWA finale ou refonte Windows prématurée. Aucun blocage artificiel des travaux indépendants ni de diagnostic Doctor #9, mais l'assemblage et la publication finale restent en dernier. Un choix éventuel de V1 locale avant la version universelle reste distinct et non autorisé par cette roadmap.

**Raccord Doctor / lecture IA :** #69 inventorie sans attendre, réutilise les contrats #65 disponibles et l'entrée compacte #67 ; #60 reste propriétaire du registre et des intégrations génériques, #63 des budgets et benchmarks transversaux, #61 du conseiller modèle. Les adaptateurs et règles spécifiques restent au projet ; l'ancien Doctor Atlas reste actif jusqu'à parité prouvée. DOCU-008/009 : préparation de la transition Atlas App dès l'inventaire, bascule du noyau après qualification ; le retrait du dépôt Atlas Dev dépend en plus d'Opti Atlas et de la migration applicative vérifiée, distinct de la recette Holding, sans l'imposer comme prérequis à tout lot indépendant. Les ADV-01…09 se rattachent aux lots DOCU concernés : pas de campagne lourde universelle ni de nouvelle chaîne CI concurrente. Ne pas attendre la fusion intégrale de #65 pour commencer #69 ; si une interface non encore livrée bloque, stabiliser le contrat via le mécanisme de sous-PR déjà prévu, sans cycle de fusion et sans créer de PR supplémentaire par défaut. La release #9 exige les preuves des capacités effectivement livrées ; aucune ancienne preuve ne certifie un nouveau SHA.

Gates : chaque lot conserve ses critères, preuves, sécurité et propriétaires. PR Draft pendant développement ; tests ciblés au fil des travaux, certification finale du candidat complet à son SHA, jamais de PASS transféré. Ne pas supprimer un lot, une exigence ni un gate pour respecter l'ordre.

### Dispatch des lots — parallélisme sûr (02/12/2026)

Entrées de travail, pas états de livraison. Avant reprise, vérifier HEAD, critères et preuves du propriétaire ; ne pas recommencer un lot déjà prouvé. Commencer les tâches indépendantes, différer uniquement les tâches dont une entrée est réellement absente.

| PR / lots | Travaux anticipables et parallèles | Dépendances de clôture |
|---|---|---|
| #67 AIR-001…008 | A inventaire/baseline immédiatement ; B après A ; C/D après contrat B, fichiers distincts ; corpus A/B préparé tôt. | E après C/D intégrés et vrais fournisseurs ; indépendant du VPS, UI, Doctor universel. |
| #65 HUB-01/02 | Reprendre le candidat réel ; tests isolation/migration et mission/replanification sur fixtures séparées ; HUB-01d coordonné #67. | Cutover après sauvegarde, contrats et preuves d'isolation ; un writer par stockage/cible. |
| #65 HUB-06/07 | 06a/b routage/équité et 07a/b contrats/preuves sur interfaces stabilisées ; 07c/d services et corpus hors Git sur espaces indépendants. | 06c/d/07e après capacités réellement prêtes, droits et interfaces ; aucun blocage global sur OSS facultatif. |
| #60 OS-L01…08 | L01 préflight/baseline ; L02/L03/L05/L06/L07 après entrées L01 disponibles ; corpus L04 et étude L08 préparables tôt. | L04 preuves outils/baselines ; L08 décision sur L01/04 ; licences, grants, OS et worker par outil. |
| #61 A–E | Reprendre A/C existants ; fixtures matériel, tests négatifs et plan B sans installation ; préparer benchmark D. | C après A qualifié, B installation autorisée, D après contrat sélection #65 et vrai modèle ; UI complète après gate 7, E après intégration/Windows. |
| #63 A–F | A baseline tôt ; B cache/LLM/MCP, C SQLite/runtime, D mesure, E garde-fous sur fichiers/owners disjoints ; réutiliser mesures #67/#69. | Ne pas refaire #67 contexte, #65 orchestration, #60 instrumentation générique ; mesures des surfaces futures après livraison, F après preuves A/B. |
| #69 DOCU-001…009 | 001 tôt ; 002 après inventaire ; 005 étude lacunes et corpus anticipables ; 003/004/006 par interfaces distinctes après 002 ; préparation 008 et scénarios ADV tôt. | 007 parité après intégration ; 009 bascule après preuves et rollback ; transition App distincte. |
| #65 HUB-04/05 | Schémas, menace, fixtures et tests négatifs préparables tôt, sans déploiement. | Transport après qualification locale HUB-06/07 ; worker après contrat 04, vrais leases/droits ; autorisation VPS séparée. |
| #65 HUB-03/08 | Préparer critères UX, accessibilité, fixtures et matrice de recette. | UI complète après gate 7 ; HUB-08 après services/transport/UI applicables, vrais environnements. |
| #9 REL-U01…05 | U01 audit provenance/pins, diagnostic Doctor existant, préparer scénarios U02/03/04 et fixtures Windows. | Composition après composants qualifiés ; U02 installation, U03 parcours réel, U04 mesures/rollback, U05 clôture ; release dernière. |

**Interfaces partagées — contrôle des diffs des sept PR :**
- `holding/recovery.py` : #65 remplace le parcours global par `store.mission(mission_id)`, #9 refuse le replay si HEAD propre mais non journalisé. Hunks distincts, conserver les deux ; #65 propriétaire de recovery, #9 du correctif de sûreté et essais installés. Tester CREATE, HEAD divergent, commit vérifié, lease au SHA combiné.
- `tests/test_inventory.py` : #60 ajoute NativeSemgrepAdapterTests/WorkerToolPreflightTests, #63 teste les sorties bornées du runner/probe. Hunks distincts ; conserver les deux, exécuter module combiné et contrats des consommateurs. #60 possède les outils, #63 les processus bornés.
- Aucun autre chemin commun observé dans les comparaisons disponibles. Cela ne prouve pas l'absence de collision fonctionnelle future. Avant chaque lot, déclarer chemins et interfaces, vérifier branches actives et base, sérialiser écritures partagées, réconcilier sans écraser les protections. Réutiliser les runners et preuves compatibles, certification finale au SHA complet ; aucune CI lourde supplémentaire uniquement pour ce tableau.
- Interfaces sensibles : #65 (état, ACL, contrats, sélection et proofs), #60 (outillage/registre), #61 (advisor), #63 (mesures/processus), #67 (contexte/règles de démarrage), #69 (décision qualité et parité), #9 (composition/installation). Une dépendance manquante bloque seulement le consommateur ; stabiliser les contrats via mécanisme de sous-PR existant si indispensable, pas de nouvelle branche/PR automatique ni de cycle de fusion.

### Points de vigilance issus de l'audit statique du moteur Holding

À vérifier sur le candidat réel avant édition, dans les lots propriétaires existants. Constats de code et risques à reproduire, non tests exécutés.

- **HUB-02c/d / #65 — priorité haute, équité de réparation QA** : `holding/qa_repair.py::QaRepairCoordinator.requeue_one` sélectionne une mission signée FAIL (ORDER BY/LIMIT 1), puis refuse REPAIR_LIMIT ou INSPECT_REQUIRED sans écarter durablement le candidat. `holding/service.py::_maintain_queue` ignore ce retour. Risque : une mission irrécupérable monopolise la sélection QA et empêche la réparation d'une autre mission indépendante. Tester deux missions, première épuisée/dirty et seconde éligible ; traiter la seconde sans modifier le statut bloqué, sans contourner grants/fence, sans réinspection répétitive du candidat inchangé. Réutiliser le scheduler.
- **HUB-02a / #65 et HOPT-016/017/024 / #63 — coût du dispatch** : `StateStore.claim_next` charge toutes les missions/grants sous transaction et `choose_next` revalide le DAG et trie les READY à chaque appel. Mesurer durée du verrou SQLite, latence, mémoire et requêtes sur 100/1000/10000 missions. Si goulot confirmé, validation de DAG/version transactionnelle et requêtes ciblées avec invalidation après replanification ; ne jamais supprimer les contrôles de dépendances/preuves.
- **HUB-02/07 et #69 ADV-01/04 — concurrence QA** : `qa_dispatch.py` réserve une tentative par mission/SHA via délai et supprime la ligne par mission après succès. Tester deux dispatchers, expiration, nouvelle candidate pendant achèvement, STOP/reprise ; si course reproduite, borner claim et règlement à l'identité de tentative/SHA. Aucun PASS du runner consultatif, aucune conclusion de fail sans reproduction.
- **Architecture / #69 + #63** : `StateStore` et `HoldingService` concentrent de nombreuses responsabilités. Cartographier consommateurs/transactions, mesurer les chemins chauds et extraire uniquement les responsabilités indépendantes prouvées, pas de découpage cosmétique. `tools/architecture_guard.py` contrôle cycles, corps de fonctions identiques et frontière UI ciblée ; examiner les nouvelles surfaces serveur/worker/GUI et appels indirects avec témoins positifs/négatifs, sans garde concurrent.
- **Gate moteur avant interface / #65, #69, #9** : prioriser le parcours local reproductible sans UI complète ni VPS, plusieurs missions indépendantes dont une bloquée, vrai modèle, preuves indépendantes, interruption/reprise et résultat utile. Élargir aux services hors Git et transport selon HUB/REL. Ne pas substituer un smoke ou mock à la recette native, ni annoncer une release anticipée.
- **Exploitation / #65 + #67** : diagnostic compact par mission (prochaine action, blocage, preuve manquante, propriétaire, état de reprise), checkpoint versionné ; projections et journal existants uniquement. Vérifier qu'un blocage local n'arrête pas des missions autorisées indépendantes ; préserver STOP/ACL et éviter les réessais sans progrès.

Les contrats actuels de signatures, permissions, leases et provenance sont des atouts à préserver. Les gains, performances et fonctionnement réel multi-lots restent à établir au SHA exact. Ces constats ne modifient ni gates ni autorisations et ne créent pas de PR supplémentaire.

## V0 — historique et exigences de base conservées

Les sections V0 suivantes décrivent le parcours initial et les critères historiques, **pas l'état courant des PR ni une obligation de limiter Holding à Dof-Atlas**. En cas de divergence de périmètre, la direction active et les lots ci-dessus gouvernent la planification, sans abaisser les exigences de sécurité, autonomie, offline ou preuve native. Les nouvelles règles doivent être implémentées et vérifiées, pas déduites d'une mise à jour documentaire.


**Source de vérité du projet Holding**. Objectif utilisateur : depuis une GitHub Release, télécharger `AtlasHoldingSetup.exe`, double-cliquer, choisir un disque, laisser le setup inspecter / installer / configurer les outils locaux puis piloter des agents IA et plugins via un Control Center Windows. La Holding doit importer toute une roadmap de développement et travailler hors ligne avec reprise fiable, puis contre-expertiser et synchroniser quand Internet revient.

**Statut réel au 19/10/2026 : SPECIFICATIONS UNIQUEMENT.** Les neuf PR [#1 à #9](https://github.com/r9327/Atlas-Holding/pulls) sont en Draft et ne constituent pas un EXE utilisable. Aucun modèle n'est installé sur la machine par le seul fait que cette roadmap existe. Les cases ci-dessous sont des critères à satisfaire, **pas des états de livraison**.

## Parcours cible « je télécharge, je clique »

1. Ouvrir les Releases du dépôt `r9327/Atlas-Holding` et télécharger **un seul** `AtlasHoldingSetup.exe` indépendant de Python sur la machine de l'utilisateur.
2. Le setup lit la configuration Windows (CPU, GPU/VRAM, RAM, disques, espace disponible, connexion, privilèges) et **détecte la présence ET le bon fonctionnement** de Git, Python/venv si nécessaire, Ollama, OpenCode, modèles téléchargés et serveurs MCP. Ne jamais réinstaller sans raison.
3. Afficher un plan d'installation transparent : « déjà prêt », « à réparer », « à installer », « optionnel », « nécessite Internet/connexion utilisateur », avec **volume de téléchargement estimé** avant de lancer un LLM.
4. L'utilisateur choisit l'emplacement initial ; la Holding choisit automatiquement le modèle compatible avec 3060 Ti 8 Go/32 Go et lance les téléchargements nécessaires dans l'autorisation d'installation globale donnée une seule fois. Le setup exécute les installations officielles épinglées, valide hashes/versions/healthchecks, réessaie et reprend les téléchargements interrompus.
5. Les secrets et préférences restent hors dépôts Git. Auth GitHub ou services tiers uniquement lorsque nécessaire, via procédure sécurisée ; les permissions système ou changements irréversibles exigent un accord clair. Aucune clé n'est incluse dans le binaire ou les logs.
6. Le setup clone/choisit **le dépôt canonique** `r9327/Dof-Atlas`, lit ses instructions et prépare des worktrees isolés. Ne jamais lancer automatiquement un writer sur `main` ou un clone utilisateur sale.
7. Afficher le Control Center : santé des modèles/plugins, agents, progression réelle, Doctor/Graphify/AI Context, stockage, consommation système, tâches bloquées, bouton pause/reprendre/stop, journal lisible.
8. L'utilisateur choisit sa roadmap exacte et lance le CEO : planification, découpage exhaustif, agents alternés, tests Doctor **locaux** et sauvegarde persistante.
9. Connexion retrouvée : checkpoint sûr, contre-expertise externe ciblée (Context7/Firecrawl/GitHub), corrections locales si nécessaire, push des commits et PR Draft ; **une CI finale pour une PR entièrement terminée**, sur son dernier SHA. Fusion sous protections et délégation requises.
10. Windows redémarre, l'application ou un plugin échoue, ou le réseau disparaît : la Holding retrouve l'état persistant sans double mutation ni perte du travail.

**Limite physique :** un tout premier téléchargement de modèle ou de dépendance indisponible localement exige Internet. « Fonctionne hors ligne » signifie **après provisioning** ; les MCP distant lancés depuis le PC ne rendent pas la documentation ou les pages Web accessibles sans Internet. Firecrawl auto-hébergé reste un composant avancé optionnel, jamais installé par défaut sur 32 Go RAM.

## Lots de construction et ordre

| Lot | PR | Fonction attendue | Dépend de |
|---|---|---|---|
| 0 | [#1](https://github.com/r9327/Atlas-Holding/pull/1) | Règles, sécurité, architecture, catalogue capabilities, contrat exact-SHA | — |
| 1A | [#3](https://github.com/r9327/Atlas-Holding/pull/3) | CEO, roadmap entière, DAG, SQLite, worktrees sûrs, reprise après crash | #1 |
| 1B | [#2](https://github.com/r9327/Atlas-Holding/pull/2) | Détection/installation/réparation Windows et modèles avec choix du disque | #1 |
| 2A | [#4](https://github.com/r9327/Atlas-Holding/pull/4) | IA alternées locales, programmation, revue contradictoire, limites de tokens/ressources | #3 |
| 2B | [#5](https://github.com/r9327/Atlas-Holding/pull/5) | Hub MCP plugins-first : locaux puis caches puis distants autorisés | #3 |
| 3A | [#6](https://github.com/r9327/Atlas-Holding/pull/6) | Atlas Doctor, AI Context, Graphify exact-SHA, vrais tests | #4, #5 |
| 3B | [#7](https://github.com/r9327/Atlas-Holding/pull/7) | Réseau retrouvé, contre-expertise, synchro GitHub/PR/CI, reprise | #6 |
| 3C | [#8](https://github.com/r9327/Atlas-Holding/pull/8) | UI PySide6 indépendante, outils, ressources, preuves et boutons utiles | #3, puis interfaces #4/#5/#7 |
| 4 | [#9](https://github.com/r9327/Atlas-Holding/pull/9) | Packaging Setup.exe, Windows tests E2E, artefact GitHub Release | #1–#8 |

Des lots indépendants peuvent être développés séparément, mais jamais deux agents modifiant les mêmes fichiers/worktrees. La PR #9 est la **dernière** à déclarer terminée. Décomposition détaillée : [docs/DELIVERY_TO_EXE.md](docs/DELIVERY_TO_EXE.md).

## Critères de sortie globale (tous bloquants)

- [ ] **EXE réel** téléchargeable sur GitHub Release avec SHA-256 et traçabilité de build ; fonctionne sur Windows x64 propre sans Python préalable.
- [ ] Installation automatique **idempotente** : ce qui existe et fonctionne est conservé ; version incompatible réparée ou migrée proprement ; échecs affichés et récupérables ; choix du disque.
- [ ] Installation Ollama, OpenCode, Git, Python et serveurs MCP adéquats avec vérification des versions, permissions et healthchecks ; provisionnement modèles avec consentement sur téléchargements volumineux.
- [ ] Clone ciblé r9327/Dof-Atlas et règles réelles au SHA courant, zéro mutation de `main` ; aucune donnée utilisateur détruite.
- [ ] Roadmap entière importée et couverte sans oubli ; CEO choisit par dépendances ; scripts/outils spécialisés priorisés, contexte externe non fiable.
- [ ] Plusieurs rôles d'IA se succèdent sur un modèle local compatible avec RAM/VRAM, un seul writer, aucune décision de PASS par génération textuelle.
- [ ] Doctor et Graphify locaux effectifs avec vrais tests, preuves exact-SHA et non-régression ; contrôle UI/Windows quand pertinent.
- [ ] L'interface affiche états et preuves réelles, contrôle pause/reprise, reste réactive ; le daemon survit à la fermeture de l'UI.
- [ ] Réseau interrompu / revenu : travail sauvegardé, vérification différée utile seulement, GitHub idempotent, CI à fin de PR, correction puis nouvelle certification si nécessaire.
- [ ] Quotas/devises : dépense de services payants **désactivée par défaut**, besoins d'auth et impossibilités rendus explicites. Jamais de faux succès.
- [ ] Test de bout en bout Windows propre : installation, deux lots, un test FAIL, correction, reconnexion, PR, certification du SHA final, redémarrage et reprise.
- [ ] Publication bloquée tant qu'un gate de sécurité ou de validation est rouge ou non exécuté.

## Sources de référence

- [AGENTS.md](AGENTS.md) : règles communes de la Holding.
- [docs/LOCAL_MCP.md](docs/LOCAL_MCP.md) : plugins locaux, caches, permis et contraintes.
- [docs/ROADMAP_INTAKE.md](docs/ROADMAP_INTAKE.md) : ingestion autonome d'une roadmap.
- [docs/ONLINE_REVALIDATION.md](docs/ONLINE_REVALIDATION.md) : revue Internet différée.
- [docs/AUTOPILOT_PLAN.md](docs/AUTOPILOT_PLAN.md) : inventaire de tâches techniques.
- [docs/DELIVERY_TO_EXE.md](docs/DELIVERY_TO_EXE.md) : organisation des PR.

## Discipline des PR

**Draft pendant le développement**, tests ciblés et Doctor local avant toute certification. Une seule certification finale au candidat complet, puis re-certification sur un nouveau SHA uniquement si correction. Aucune interprétation d'un `skipped` comme `PASS`. Une documentation seule ne constitue pas l'implémentation.

## Sélection LLM sans connaissance technique requise

La Holding doit **choisir elle-même une configuration IA locale privilégiant la qualité du code**, à partir du matériel et de tests comparatifs, sans demander à l'utilisateur de sélectionner un nom de modèle. Elle réutilise les modèles installés et n'autorise de gros téléchargements qu'après affichage de leur volume et accord. La comparaison de modèles et l'affectation codeur/auditeur doivent être fondées sur des benchmarks/tests **mesurés**, pas sur des descriptions marketing. Voir [docs/LLM_AUTO_SELECTION.md](docs/LLM_AUTO_SELECTION.md) (contrat partagé par PR #2, #4, #8 et #9).

- [ ] Premier lancement « configuration recommandée — priorité qualité » sans question technique sur les noms des modèles.
- [ ] Matériel réellement mesuré, choix compatible prouvé, poids installés réutilisés et gros téléchargements consentis.
- [ ] Bascule/réévaluation sans perte de préférences et refus d'un modèle non validé.

## Expérience sans pilotage humain récurrent

**Seule action récurrente : transmettre la ligne directrice des roadmaps.** Le CEO importe les objectifs, structure les lots, choisit modèles et plugins, travaille, teste, revoit, commite, puis synchronise/certifie/fusionne **dans les délégations durables choisies une fois pendant l'installation**. Aucune confirmation manuelle routinière, aucun « continue ». Les décisions réellement hors périmètre restent visibles sans arrêter les autres lots. Voir `docs/USER_AUTONOMY_PROFILE.md` (règle prioritaire pour ce profil).

Le partage mobile de l'utilisateur est **illimité** : aucune limite quotidienne en Go à imposer. Afficher tailles et progression et permettre la reprise en cas de coupure ; continuer à respecter espace disque, quotas API/Firecrawl et politique zéro dépense. La Holding n'est pas lancée pendant les sessions de jeu : inutile de développer une reconnaissance des jeux ; seules les protections système générales restent nécessaires.

## Gestion des changements de roadmap et fin réelle du chantier

L'utilisateur peut envoyer une nouvelle ligne directrice **pendant** une exécution. La Holding doit versionner chaque import (fichier/URL, SHA/hash, date), produire le diff des objectifs, préserver les preuves déjà valides, replanifier les seuls lots touchés et ne jamais annuler une écriture ou une PR au milieu d'une opération atomique. Une modification importante n'autorise pas à écraser du travail déjà fusionné ; les incompatibilités sont traitées comme migrations/PR correctives.

Quand tous les lots sont réellement `DONE` au regard des critères et preuves à jour, le CEO arrête sa boucle, ferme les activités inutiles et présente un **bilan final vérifiable** : objectifs couverts, PR fusionnées, SHA, tests Doctor/CI, vérifications externes, décisions différées, blocages et reste à faire. Une tâche sans preuve ne devient jamais `DONE` pour afficher 100 %.

**Critères bloquants à implémenter :**
- [ ] Une roadmap initiale, puis une directive modifiée pendant le codage : diff, replanification à checkpoint sûr, aucun doublon/écrasement.
- [ ] Deux versions de roadmap dont une exigence a changé : invalider uniquement les validations affectées et conserver les autres avec leurs SHA.
- [ ] Fin de tous les lots : arrêter la boucle de création de tâches, produire rapport final vérifiable et attendre une nouvelle directive.
- [ ] Une tâche bloquée : ne pas afficher `100 % terminé` et ne pas relancer à l'infini, poursuivre ce qui reste possible.


## Autonomie V2 — capacités retenues le 28/10/2026

Voir [docs/roadmap/HOLDING_AUTONOMY_V2_2026-10-28.md](docs/roadmap/HOLDING_AUTONOMY_V2_2026-10-28.md) pour les 18 capacités, leurs propriétaires, dépendances, statuts et critères de sortie, ainsi que le [plan machine](docs/roadmap/HOLDING_AUTONOMY_V2_2026-10-28.plan.json). Cette extension ne remplace pas les contrats de fiabilité et de certification existants.
