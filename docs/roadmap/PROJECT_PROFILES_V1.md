# Profils universels de projets (22/10/2026)

## But
Une seule Holding, plusieurs dépôts cibles. **Ne pas forker l'orchestrateur pour DOFUS**, et ne pas demander au propriétaire de modifier Python pour ajouter un projet.

## Contrat
- Manifeste de profil versionné `project-profile/v1`, identifié par nom/dépôt/branche autorisée, chemins locaux, commandes de test/build explicites, adaptateurs Doctor/Graphify/AI Context disponibles et critères de sortie.
- Profil `dofus-atlas` livré par adaptateur ; nouveau profil générique Python/Qt (et ultérieurement autres langages) sans dépendance à Atlas.
- Les tâches héritent du profil et du SHA exact ; état SQLite cloisonné par projet ; interdit de recycler preuve, caches, permissions ou clés d'un projet sur un autre.
- Sélection automatique des plugins disponibles avec refus explicite si nécessaires et absents ; préférer absence de capacité à un faux PASS.
- Autorisations Git bornées par dépôt/branche/worktree ; interdiction d'éditer `main`, rollback par candidat, quotas indépendants et identités Git contrôlées.
- Import/export JSON canonique, migrations versionnées et validation stricte des commandes, chemins et variables ; jamais de commande arbitraire issue du Web.

## HUB-01 — première extension d'identité

Le registre existant conserve son format `holding-project-registry/v1` et les
profils Git `project-profile/v1` gardent leur JSON canonique et leur digest.
Un projet local sans Git peut être enregistré avec
`{"schema":"project-profile/v2","kind":"local","name":"research-lab","workspace_dir":"lab-data"}`.
Il ne possède ni dépôt fictif, ni branche, ni commandes, ni adaptateurs Git.
La sélection reste un état de présentation, pas un droit d'exécution.
`ProjectRegistry.resolve(name, expected_digest=...)` permet de résoudre une
identité explicite sans changer la sélection globale. Le registre refuse les
cibles remplacées sous la même identité et les collisions de noms d'espace
avec un checkout. Un changement de cible doit créer une nouvelle identité ;
aucune migration ou suppression implicite n'est effectuée. Le binding Git
refuse explicitement un projet local.

`ProjectRegistry.open_scope(name, expected_digest=...)` et la commande
`python -m holding.project_registry_cli --root PATH scope NAME --expected-digest SHA256`
réservent un espace local déterministe `project-data/p-NAME/` avec chemins
distincts pour `state.sqlite`, `workspace/` et `artifacts/`. Le marqueur
d'identité épingle le digest du profil et refuse toute adoption d'un dossier
non vide non lié. Les liens symboliques, points de réanalyse Windows et
liens durs sur les fichiers SQLite et de journalisation sont refusés à
l'ouverture. Les profils déjà liés ne peuvent pas changer sans migration
explicite. Ces protections de chemin supposent un opérateur local et des
ACL adéquates ; elles ne sont pas un sandbox contre un processus du même
compte. Aucun moteur ni SQLite n'est démarré par la commande scope.

`ControlPlane.for_project(registry, name, expected_digest=...)` ouvre le
`StateStore` existant dans ce chemin, avec un digest enregistré dans SQLite
atomiquement avec le schéma initial. Une base existante non liée ou copiée
d'un autre projet est refusée ; le chemin historique sans scope ne peut pas
ouvrir une base liée. Les imports, amendements, directions et grants Git
sont bornés au dépôt exact du profil. Deux projets Git de même dépôt ont
des bases et IDs de mission indépendants ; un profil local n'obtient pas
de droits Git. `ControlPlane.import_verified_plan` associe le plan exact-SHA
et ses opérations à l'identité de cette base plutôt qu'à la sélection
globale. Le contrôle canonique du DAG ne le valide plus deux fois pour un
même import (HOPT-003/032 : réduction déterministe d'un appel de validation,
sans prétendre à un gain temporel mesuré). La relecture après claim et les
contrôles Git utilisent désormais `StateStore.mission(id)` sur la clé primaire
(HOPT-024/035) plutôt qu'une désérialisation complète de la file ; fixture
1000 missions, EXPLAIN SEARCH et un seul décodage. Aucun benchmark de
latence ou RAM natif revendiqué. Le moteur local existant est raccordé par `ServiceSettings.for_project`
et `GitWorktrees.for_project`, avec checkout provisionné explicitement
dans `checkout/`, workspace distinct et scope vérifié avant les mutations.
Pour les nouveaux runtimes scoped, la branche du profil est un namespace :
`<branch>/p-<name>/<mission-id>`. Les branches historiques `holding/<id>`
restent inchangées ; aucune migration de worktree implicite. Git local,
journal, lease, checkpoint QA_PENDING et récupération réutilisent leurs
owners. Le dashboard IPC peut ouvrir le scope explicite. Les mutations
GitHub distantes, MCP et setup nécessitent encore un raccordement et une
qualification scoped ; pas d'activation implicite. Les reçus QA v2 signent
l'identité du profil, le dépôt, la branche vérifiée, la mission et le SHA ;
les reçus v1 restent réservés au moteur historique. Le signataire indépendant
réutilise le contrôle FULL existant (contrat Atlas, pas de certification
générique inventée) et refuse une PR de branche différente. Les deux CLI QA
acceptent `--registry-root PATH --project NAME --expected-profile-digest SHA256`
à la place des chemins historiques ; aucun espace absent n'est créé et la QA
Doctor nécessite l'adaptateur déclaré. Les ACL natives du signataire, le
vrai FULL GitHub et la qualification de tests non-Atlas restent à démontrer.
Le premier service hors Git autonome est raccordé au même cycle de mission :
`local-service-roadmap/v1` avec `project_digest`, missions `document_import`,
critère typé `DOCUMENT_EXPORT_MATCHES_PINNED_SOURCES`, `parameters` contenant
`id_field` et `sources` (nom de fichier simple → SHA-256). La colonne
historique `repo` contient alors le resource ID interne `local:<digest>`,
jamais une URL Git. Un grant local distinct et expirant est obligatoire,
sans accès Git ni réseau. L'importeur, le DAG, le lease, la reprise et
le routeur existants sont réutilisés ; outputs dans `artifacts/m-<id>/`.
La preuve locale reproduit la conversion à partir des sources épinglées
avant le DONE transactionnel, puis garde un reçu SHA-256 de l'identité,
du contrat et des exports ; elle ne prétend pas être un SHA Git ou une CI.
Une interruption permet le replay create-only (les outputs valides sont
réutilisés, un conflit est BLOCKED). L'audit rehash les fichiers de sortie,
et les dépendants refusent un artefact altéré. Une coupure au moment d'un
hard-link peut laisser un staging à inspecter, jamais écrasé.
CLI opérateur : `scope`, `import-local-roadmap NAME --expected-digest DIGEST FILE`,
`authorize-local-documents NAME --expected-digest DIGEST --expires-epoch EPOCH`
(`--revoke` pour retirer), `run-local NAME --expected-digest DIGEST [--once]`,
`control-local NAME --expected-digest DIGEST status|pause|resume|stop|clear-stop|coverage|closure`,
`local-receipt NAME --expected-digest DIGEST MISSION`. Le dashboard Git
refuse explicitement les preuves locales tant que son contrat n'est pas
étendu. La couverture et la clôture locales utilisent le reçu
`LOCAL_ARTIFACT_RECEIPT_SHA256` et le verdict `ALL_LOCAL_ARTIFACTS_VERIFIED`,
jamais une certification GitHub. Le bilan revérifie les exports et échoue
si un artefact a changé. Les amendements et directions incrémentales locaux
réutilisent le replan transactionnel : `amend-local-roadmap` / `append-local-direction`
NAME --expected-digest DIGEST FILE [--preview]. Une mission locale déjà claimée
reste épinglée même si sa récupération la ramène à READY ; aucun grant ou
reçu acquis n'est modifié. Une direction concurrente doit être recalculée
si la version de base a changé pendant sa préparation.
Premier service hors Git invoqué explicitement par l'opérateur :
`project_registry_cli --root PATH import-documents NAME --expected-digest SHA256`.
Réutilise le Documentaliste existant sur `workspace/` vers `artifacts/`,
avec limites de taille/nombre, annulation aux frontières des fichiers
et interrogation Pause/STOP bornée à 10 Hz pendant les lots,
refus des liens croisés et journal SQLite de la collection. Les exports
immutables sont vérifiés puis réutilisés lors d'un retry. Aucun réseau,
grant Git, modèle ni certification de mission ; l'intégration à l'ordonnanceur
reste à faire.
La préparation de migration utilise `holding/migrations.py` et le backup SQLite
existant : `project_registry_cli --root PATH prepare-migration NAME
--expected-digest SHA256 --snapshot PATH --snapshot-digest SHA256`.
Créer ce snapshot via `project_registry_cli --root PATH snapshot-legacy NAME
--expected-digest SHA256 --source PATH --destination PATH`, après arrêt
effectif des processus de l'ancienne installation. Lecture seule et backup
sur transaction SQLite cohérente ; la destination ne doit pas exister.
La préparation exige un snapshot vérifié d'une installation STOP, lease libérée et
aucune mission RUNNING ; refuse les historiques d'autres dépôts et les
destinations occupées. La copie complète conserve les IDs, dépendances,
versions et preuves, épingle l'identité projet, reste STOP/PAUSE et désactive
les grants copiés. Le marqueur durable `project_migration_pending` interdit
reprise, effacement du STOP et réattribution de grants avant cutover explicite. Le snapshot et la base d'origine restent intacts.
L'activation/cutover, le transfert des artefacts externes et la revalidation
des preuves et permissions sur la nouvelle cible restent distincts ; aucune
installation n'est déplacée automatiquement. Un historique multi-dépôts
nécessite une migration dédiée, pas un filtrage silencieux.

## HUB-06 — disponibilité et équité du runtime

`StateStore.worker_demand` projette les opérations READY effectivement
autorisées et sans dépendance non prouvée avant les sondages de rôles.
C'est une optimisation consultative ; le claim conserve toutes les
vérifications sous lease. Le routeur ne sonde que ces opérations et une
seule fois un même adaptateur par observation. Un projet scoped peut
rester actif avec un modèle indisponible : WAIT_FOR_WORKER, aucune
consommation du budget de retries ; la récupération et la QA ne sont
pas suspendues par ce manque. Aucun sondage lors de Pause/STOP/migration.
`ProjectServicePool` fait tourner 1..16 services existants d'un registre
commun, un tick par projet, sans dupliquer l'ordonnanceur. Les grants,
bases, preuves et priorités internes restent isolés. Un projet en panne
ou occupé ne bloque pas les suivants. Un verrou fichier distinct
`.model-dispatch.lock` sérialise les appels de génération des codeurs
scoped coopérants du registre, y compris entre processus. Ce n'est pas
une preuve d'exclusivité GPU/Ollama, de déchargement mémoire, de débit
ou de parallélisme natif ; l'hôte doit encore qualifier les ressources,
le pacing, la reprise et les services distants.

## HUB-07 — certification Git générique épinglée

Le profil Git v3 ajoute un contrat opérateur `certification` : workflow
GitHub Actions, job FULL, étapes obligatoires, mapping checks → workflows distincts et blobs
Git SHA-1 épinglés du workflow et des sources de contrôle. Le contrat
fait partie du digest du profil et du reçu signé. Le vérificateur
existant contrôle la branche mission, le HEAD exact, les blobs sur main
et candidat, le dernier run, les étapes et checks non-skipped. Chaque check
est relié par ses identifiants API à un job/run du workflow épinglé, pas à
son seul nom. Aucun
changement des contrats Atlas Doctor ni des digests v1/v2. Pas de
nouvelle autorité de merge, ni de déclaration de CI depuis un LLM.
Le journal de synchronisation historique refuse toute base scoped avant
lecture, reprise ou mutation : un reçu de dépôt seul ne suffit pas, même
pour deux profils du même dépôt. Le protocole broker v1 conserve sa forme
historique d'intent et refuse les contraintes de topologie qu'il ne sait
pas transporter. Les preuves FULL génériques ne sont pas converties en
autorité de merge historique. Le futur broker scoped devra lier identité,
grant, cible, contrat et preuve de bout en bout ; aucune activation ici.
Les tests utilisent une API simulée ; la qualification d'un vrai dépôt
tiers, le contrôle du périmètre transitif des scripts épinglés, les ACL
et l'intégration opérateur restent requis.

## Tests
- Profil valide Atlas ; profil simple Python fictif indépendant avec tests/build ; profil malformé refusé.
- Deux projets concurrents : isolation de la mémoire, du cache, du travail Git et des décisions.
- Refus de traversée `../`, commande non autorisée et mauvais repo ; cycle de validation sans réseau.
- GUI #8 affiche projet/profil et provenance sans démarrer les modèles.

## Dépendances
- Réutiliser PR Holding #3/#4/#6/#7/#8/#11/#12, pas un deuxième service.
- Draft : **spécification de chantier uniquement** jusqu'à l'implémentation et tests Windows.
