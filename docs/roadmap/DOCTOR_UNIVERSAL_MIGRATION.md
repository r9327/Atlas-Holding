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
