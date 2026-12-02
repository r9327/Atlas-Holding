# Atlas Holding — point d'entrée IA

Ce document est l'entrée canonique pour les contributions IA au dépôt **Atlas-Holding**. Lire AGENTS.md, docs/AGENT_OPERATING_CONTRACT.md, ZERO_TRUST_RULES.md et les contrats applicables avant une édition non triviale. Les missions dans Dof-Atlas restent gouvernées par ses propres règles au SHA courant.

## Premier ordre

1. Épingler le SHA et ouvrir le premier fichier ou test qui permet de diagnostiquer la demande. Ce premier acte est en lecture seule; inutile de charger tous les contrats pour l'effectuer.
2. Avec shell, lancer `python -B -X utf8 -m tools.ai_reading --sha SHA --task localized_fix --path FICHIER --first-order`. Adapter le type de tâche et répéter `--path` ou `--lot` si besoin. La sortie indique la prochaine lecture et la liste des textes requis avant édition, sans exporter leurs contenus.
3. Avec GitHub seul, lire le fichier au SHA épinglé, puis les contrats obligatoires d'AGENTS.md et ceux du lot, par blobs au même SHA. Si un texte manque, poursuivre le diagnostic indépendant et suspendre la seule mutation concernée.
4. Avant la première écriture, lire les textes applicables en entier et suivre la boucle ci-dessous. Le mode `--include-contracts` est une exportation explicite; ne pas l'utiliser comme étape de démarrage. Aucun reçu ne donne un droit d'écriture.

En reprise, ajouter `--previous-sha SHA_PRECEDENT` au `--first-order` :
le plan compare les blobs des contrats actuellement sélectionnés sans relire
leurs textes. Il distingue les changements, les absences antérieures et les
contrats actuels manquants. Cette comparaison ne vérifie ni le scope historique,
ni une lecture antérieure, ni une permission ou une preuve transférable.

### Premier patch en local

Après avoir lu les contrats complets, générer le reçu en dehors du worktree
avec `--receipt-only`, puis appliquer le patch par le même outil avec
`--guarded-patch RECU.json < PATCH.diff`. Garder exactement les mêmes
`--sha`, `--task`, `--path`, `--lot` et `--provider`. Préparer le diff
sans modifier le worktree ; il doit être propre, lié au clone Holding et
sur une branche de travail dédiée.

Le contrôle recalcule le reçu v2, lie la branche et l'empreinte locale du
worktree, compare HEAD et refuse les fichiers hors périmètre. Générer et
vérifier le reçu dans le même worktree ; après un changement de branche,
un déplacement ou une migration de l'ancien format v1, le régénérer. Ce premier patch ne prend en charge que les modifications de
fichiers texte existants et les place dans l’index sans commit ni push.
Le diff et les blobs Git cibles doivent être UTF-8 sans octet NUL ; le
contrôle inspecte au maximum 8 Mio de blobs cibles distincts, sans troncature.
Un encodage différent ou un budget dépassé impose le parcours du propriétaire.
L’ajout, la suppression, le renommage, le changement de mode ou un patch
binaire nécessitent le parcours explicite du propriétaire du dépôt.
Sans shell, le verrou local ne contrôle pas les écritures GitHub : vérifier
les mêmes règles et le SHA avant l’action autorisée, sans prétendre avoir
exécuté ce contrôle. Un reçu n’atteste toujours pas la compréhension.

## Boucle de travail obligatoire

1. Identifier le SHA candidat, le périmètre, les tests et les propriétaires actuels. Lire le code avant de modifier.
2. Classer le risque LOW / MEDIUM / HIGH / CRITICAL. Consulter .ai/task_profiles.json à titre de recommandation; holding/model_selection.py reste seul responsable de choisir un modèle à partir de benchmarks et de la RAM/VRAM.
3. Pour une modification structurelle dans Holding, inspecter les consommateurs et lancer tools.architecture_guard sur la base Git. Dans Dof-Atlas, appliquer les exigences Graphify/Doctor exact-SHA du dépôt cible. Ne pas prétendre avoir exécuté un moteur absent.
4. Choisir les outils par capacité via config/tool_registry.json, holding/tool_registry.py et holding/mcp_policy.py. Outil local vérifié, puis cache daté, puis réseau explicitement autorisé; sinon BLOCKED / OFFLINE_DEFERRED. Jamais de permission ou budget implicite.
5. Modifier sur une branche/worktree isolé sans mutation de main ou d'état utilisateur hors périmètre. Préserver les contrôles de sécurité et de persistance.
6. Tester localement le changement ciblé, vérifier le diff et lancer git diff --check. Pour un changement IA, lancer python -B -X utf8 -m tools.ai_policy_check et les tests test_ai_policy_check.py. Pour le code structurel, lancer python -B -X utf8 -m tools.architecture_guard --base-ref SHA_BASE.
7. Auditer la logique de chaque commit contre son parent, puis l'intégration complète. Verdict de revue: REVIEW OK / IMPROVEMENTS ADVISED / CHANGES REQUIRED. Ne jamais présenter ce verdict comme une certification.
8. Garder la PR Draft pendant l'édition. Une fois le candidat complet et la revue terminée, passer Ready pour déclencher les contrôles au SHA exact. Toute nouvelle modification rend les preuves antérieures périmées.

## Certification

Voir docs/HOLDING_CERTIFICATION.md. Une validation locale ne vaut pas un succès CI, un succès CI ne prouve pas une exécution Windows réelle, et aucune de ces preuves ne vaut automatiquement certification release. Skipped, BLOCKED et tests non exécutés ne sont jamais PASS.

États de preuve : `CODE_DONE` signifie que le patch et sa revue sont terminés ;
`VALIDATED` qu'une vérification délimitée a réellement réussi au SHA indiqué ;
`CERTIFIED` que toute la chaîne exigée par le périmètre a réussi au même SHA.
`NOT_RUN`, `SKIPPED`, `BLOCKED` ou un résultat d'un autre SHA ne sont jamais
des synonymes de `CERTIFIED`.

## Audit borné des règles

Toute modification des instructions d'agents, profils, skills, plugins, registre, CI ou garde-fous doit examiner les consommateurs directs, commandes existantes, permissions, statut d'implémentation et conflits. Garder une autorité canonique et des pointeurs dans les entrées fournisseur.

Contrats: AGENTS.md (entrée), docs/AGENT_OPERATING_CONTRACT.md (orchestration et sécurité, contrat intégral), ZERO_TRUST_RULES.md (règles courtes), docs/TOOLCHAIN.md et docs/LOCAL_MCP.md (outils), docs/HOLDING_CERTIFICATION.md (preuves), docs/QUALITY_RELEASE_GATES.md et docs/WINDOWS_LIVE_ACCEPTANCE.md (acceptation native).
