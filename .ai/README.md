# Routage de tâches IA — Holding

task_profiles.json est une table de recommandations de rigueur, et non une implémentation de sélection de modèle ou un niveau de certification. La sélection exécutable reste dans holding/model_selection.py avec ses benchmarks, rôles et limites mémoire. Les profils BALANCED_VERIFIED et QUALITY_FIRST correspondent à ses profils connus.

L'autorité outils/plugins est config/tool_registry.json, validé par holding/tool_registry.py et holding/mcp_policy.py. Un tool déclaré n'est pas nécessairement installé, autorisé ou disponible hors ligne.

Contrôle statique: python -B -X utf8 -m tools.ai_policy_check. Ce contrôle ne certifie ni Doctor, ni Graphify, ni Ollama, ni les serveurs MCP.

## Inventaire de lecture P0 (contribution Holding, partiel)

`python -B -m tools.ai_reading --sha SHA_COMPLET --task localized_fix --path holding/mcp_policy.py --provider none`

Le CLI utilise les catégories consultatives existantes et sélectionne les
contrats versionnés du dépôt Holding, avec empreintes SHA-256 et volumes
statiques. Un scope inconnu, absent, nouveau, non régulier ou glob étend les contrats
connus et retourne un statut non résolu. Seule l'inspection en lecture
seule d'un contrat identifié utilise une route spécialisée réduite ; les
changements de sources et les risques élevés conservent tous les groupes
connus, faute de couverture transitive qualifiée. Les chemins de scope sont
vérifiés dans l'arbre Git au commit demandé, sans refs de remplacement.
Un HEAD différent ou un worktree non propre est signalé, sans mutation.
Aucun texte n'est tronqué. Les règles complètes restent en vigueur et doivent
être lues ; une liste de références n'atteste pas leur lecture. Les métriques
ne sont pas celles du prompt réellement transmis. Cette commande ne couvre
pas la mission sur un dépôt cible et ne délivre aucun grant, PASS ou préflight
runtime. Les contrats spécialisés supplémentaires et la résolution sûre des
globs restent à qualifier avant compaction des entrées obligatoires.

### Prévisualisation du bootstrap (AIR-004 partiel)

Ajouter `--bootstrap` pour produire le texte d'amorçage consultatif et ses
mesures Unicode/UTF-8. Ajouter `--include-contracts` pour obtenir les textes
intégraux sélectionnés, au même SHA et sans nouvelle lecture des blobs.
Le rapport distingue le texte rendu, l'entrée fournisseur déclarée et le
volume des contrats uniques. L'injection réelle et la couverture exhaustive
restent non vérifiées. Cible 3 000 caractères, alerte au-delà de 5 000 pour
l'amorçage prévisualisé avec l'entrée déclarée; aucun texte n'est tronqué.
Les métriques n'incluent pas les enveloppes d'outils, le lot réel, le handoff
ou les instructions effectivement injectées par un fournisseur. Le CLI
ne doit pas être utilisé pour remplacer la lecture intégrale avant édition.

### Comparaison de reprise (AIR-006 partiel)

`--previous-sha SHA_PRÉCÉDENT` compare les identifiants de blobs Git des
contrats sélectionnés actuellement au snapshot précédent, sans relire leur
ancien contenu ni introduire un cache parallèle. Identifie les contenus
inchangés, modifiés et absents/non réguliers précédemment. La comparaison
ne prouve pas le scope, la lecture ou les permissions antérieures ; elle ne
réutilise aucune preuve et ne permet pas de sauter une lecture obligatoire.
Combiné à `--first-order`, le comparateur renvoie uniquement les différences
et le nombre de contrats inchangés sans charger leurs textes. Le raccord au
handoff runtime, aux décisions projet et à l'invalidation des permissions
reste à réaliser. Aucun état de reprise n'est écrit.

Les lectures Git des contrats sont groupées (`ls-tree`, `cat-file --batch-check`,
`cat-file --batch`) par ensemble connu, avec taille maximale par document,
contrôle des en-têtes et de la taille, empreinte Git et SHA-256 du texte.
Les blobs identiques sont lus une seule fois par lot; les chemins restent
distincts dans le rapport. La comparaison précédente groupe aussi ses
lectures de métadonnées. Aucune mise en cache persistante ni permission.

### Contexte explicite du lot

`--lot docs/roadmap/AI_READING_P0.md` ajoute le document complet, au SHA
exact, à la sélection. Répétable, limité aux chemins réguliers de roadmap
(`ROADMAP.md`, `docs/roadmap/**/*.md` ou `*.plan.json` explicitement nommés,
pas de glob). Lot absent/non régulier/invalide : erreur. Aucun lot implicite,
aucune sélection de roadmap par modèle. Les chemins de roadmap explicitement
présents dans `--path` sont aussi inclus, ainsi que l'entrée fournisseur
explicitement ciblée en édition. Les vérifications Git de périmètre sont
groupées; limites de 64 chemins, 16 lots et 8192 caractères par chemin.
Le plan de conception `docs/AUTOPILOT_PLAN.md` rejoint le groupe roadmap.
La couverture transitive reste NOT_VERIFIED; aucun droit n'est accordé.

### Reçu de récupération (AIR-005 partiel, non exécutable)

`--receipt` ajoute un reçu déterministe de récupération, sans texte complet
par défaut. Chaque document conserve son objet Git, SHA-256 et taille;
les sections sont des plages d'octets contiguës, non tronquées (titres
ATX Markdown hors fences comme étiquettes, pas comme identités de règles).
La somme des plages reconstruit exactement le texte d'origine. Le SHA-256
du JSON canonique v2 lie commit, scope, lots, fournisseur, risque, état
observé, branche et empreinte locale du worktree (aucun chemin absolu exporté).
Un reçu v1 ou provenant d'un autre worktree doit être régénéré. Ce hash
n'est pas une signature ni un reçu d'autorisation.
La couverture, la lecture par l'agent et le contexte d'autorisation ne
sont pas vérifiés; préflight runtime NOT_RUN, mutation_authorized false.
Aucun contrôle existant n'est remplacé, aucun fichier de preuve n'est écrit.

Le bootstrap rappelle les interdits essentiels sans remplacer les contrats.
Si une comparaison est demandée, il rappelle le SHA précédent sans transfert
de preuve. Les mesures distinguent désormais le candidat compact et le
scénario statique qui additionne aussi l'AGENTS.md actif :
`active_entry_budget` ne peut pas être confondu avec le seul budget du texte
prévisualisé. Même ce scénario ne prouve pas l'injection réelle du fournisseur.

Les index de sections sont bornés (128 plages, titre de 256 octets maximum).
Si ces limites sont dépassées, une plage unique représente tous les octets
avec le statut WHOLE_DOCUMENT_INDEX_LIMIT, sans perte de contenu. Reçu
canonique limité à 8 Mio, dépassement bloquant. La fonction
`verify_retrieval_receipt` recalcule l'inventaire à partir d'entrées épinglées
par l'appelant, compare le JSON canonique et rejette les champs dupliqués,
les valeurs non JSON, les différences de scope, SHA ou état observé.
Un hash recalculé par un modèle sur une fausse déclaration ne suffit pas.
Ce contrôle de correspondance ne valide pas la mission, le projet, les
permissions ou la lecture par l'agent, et ne remplace aucun gate runtime.

Les commandes Git neutralisent les variables GIT_* héritées, désactivent
fsmonitor, les transports Git et le lazy fetch, vérifient la racine réelle
du worktree et conservent les contrôles d'objets. Cela ne transforme pas
un dépôt/configuration locale non fiable en sandbox : utiliser uniquement
le worktree contrôlé par le propriétaire existant. L'identité GitHub et
l'atomicité du préflight runtime ne sont pas attestées par cet outil.

### Point d'entrée compact — candidat Draft

`AGENTS.md` porte l'entrée courte ; `docs/AGENT_OPERATING_CONTRACT.md` contient le texte intégral de l'ancien AGENTS.md sans modification. Lire les deux et les autres contrats obligatoires avant mutation. Le catalogue CORE inclut systématiquement le contrat déplacé, et le contrôle IA existant vérifie les chemins du catalogue et les pointeurs des entrées. Le bootstrap ne répète plus les rappels présents dans AGENTS.md ; il reste consultatif. Aucune activation sur main ni preuve d'injection fournisseur.

### Transport de contrats projet — raccord Draft

L'appelant de confiance de `HoldingService.from_local_agent` peut fournir
`required_contract_paths` (tuple de chemins relatifs explicites). Le
superviseur sélectionne le worktree de mission, contrôle le SHA et récupère
les blobs Git complets; le script Ollama valide les digests et réserve leur
volume avant la sélection heuristique de sources. Les chemins transmis
et les fichiers de règles connus sont protégés contre l'édition par le
codeur. La couverture reste EXPLICIT_PATHS_ONLY. Le choix exhaustif du
scope appartient au profil/Doctor; le mode historique non configuré reste
non qualifié. Ni ce transport ni le reçu CLI ne constituent un grant ou
une preuve que le modèle a lu les documents. Au-delà des limites actuelles
de contexte ou de requête, l'opération est refusée sans tronquer les
contrats. Raccord #65, handoff, hors Git et recette native à terminer.
