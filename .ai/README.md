# Routage de tâches IA — Holding

task_profiles.json est une table de recommandations de rigueur, et non une implémentation de sélection de modèle ou un niveau de certification. La sélection exécutable reste dans holding/model_selection.py avec ses benchmarks, rôles et limites mémoire. Les profils BALANCED_VERIFIED et QUALITY_FIRST correspondent à ses profils connus.

L'autorité outils/plugins est config/tool_registry.json, validé par holding/tool_registry.py et holding/mcp_policy.py. Un tool déclaré n'est pas nécessairement installé, autorisé ou disponible hors ligne.

Contrôle statique: python -B -X utf8 -m tools.ai_policy_check. Ce contrôle ne certifie ni Doctor, ni Graphify, ni Ollama, ni les serveurs MCP.

## Inventaire de lecture P0 (contribution Holding, partiel)

`python -B -m tools.ai_reading --sha SHA_COMPLET --task localized_fix --path holding/mcp_policy.py --provider none`

Le CLI utilise les catégories consultatives existantes et sélectionne les
contrats versionnés du dépôt Holding, avec empreintes SHA-256 et volumes
statiques. Un scope inconnu, absent ou glob étend les contrats connus et
retourne un statut non résolu ; un HEAD différent n'est pas courant.
Aucun texte n'est tronqué. Les règles complètes restent en vigueur et doivent
être lues ; une liste de références n'atteste pas leur lecture. Les métriques
ne sont pas celles du prompt réellement transmis. Cette commande ne couvre
pas la mission sur un dépôt cible et ne délivre aucun grant, PASS ou préflight
runtime. Les contrats spécialisés supplémentaires et la résolution sûre des
globs restent à qualifier avant compaction des entrées obligatoires.
