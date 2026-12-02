# P0 — Lecture IA compacte et fiable
Date : 02/12/2026 · Statut : PARTIAL — inventaire, bootstrap et reprise consultatifs · Risque : HIGH (règles et validation, pas de permission nouvelle).

## Résultat visé et limites
Réduire le temps entre le premier ordre et le premier acte de développement pertinent, ainsi que les tokens et appels de lecture, sans réduire la qualité, les exigences, le niveau de preuve ou les contrôles existants. Priorité indépendante d'Opti V3, sans attendre la fin des autres PR. Une seule autorité par obligation, pas de deuxième routeur, moteur de validation, mémoire, registre ou workflow CI. Ne pas traiter le symptôme iOS comme cause démontrée; mesurer séparément latence réseau, fournisseur, outils et contexte. Aucune migration Doctor, refonte runtime, nouvelle dépendance obligatoire, dépense, permission ou modification de ruleset dans ce lot.

## Architecture minimale
1. Point d'entrée unique : AGENTS.md court, avec autorité, interdits essentiels, procédure avant mutation et renvoi vers le routeur canonique. Les entrées fournisseurs pointent dessus/vers AI_ENTRYPOINT.md selon les contraintes existantes; pas de copie de politique.
2. Routage déterministe par type de tâche, projet, lot, chemins, risque, dépendances et contrats transitifs. Règles permanentes toujours présentes; sections spécialisées complètes avant l'action concernée (structure, UI, données, sécurité, outils, CI…). Pas de sélection par simple similarité LLM ni de résumé destructeur. Inconnu, conflit, indice périmé ou extension de scope => élargir la lecture ou bloquer uniquement la mutation concernée. La découverte read-only reste possible.
3. Une obligation = un propriétaire canonique, ID stable ou ancre précise; inventaire de correspondance avant/après, y compris exceptions, priorités, commandes, tests et preuves. Historique conservé via Git; pas de suppression sans équivalence démontrée.
4. Handoff existant : projet, branche, HEAD/base, lot et critères, dernier résultat prouvé, prochaine action, chemins/contrats/digests, bloqueurs. Ne pas dupliquer les logs; liens vers preuves exactes. Réutiliser la lecture si contenu/version et scope inchangés; un SHA nouveau exige requalification des preuves, jamais de PASS transféré. Changements de règles, de dépendances, de projet, de scope ou de contexte d'autorisation invalident les lectures concernées.
5. Reçu compact de préflight : références exactes, règle/section/digest, scope, risque, statut et raisons de dépassement; vérification par propriétaire existant avant écriture lorsque possible. Un reçu de récupération prouve la récupération, pas la compréhension ni l'exécution d'une règle; tests et contrôles existants prouvent le comportement. Ne jamais laisser un texte IA auto-déclaré délivrer un PASS. Les agents GitHub-only ne peuvent pas être forcés par un Markdown à lire ou à agir : appliquer le circuit de preuve existant, sinon NOT_RUN/BLOCKED sur les mutations qui en dépendent; pas de contournement.

## Budget et métriques
Bootstrap cible 3 000 caractères Unicode (environ 1 000 fondamentaux + 500 routage + 1 000 lot/critères + 500 checkpoint). Alerte à 5 000, pas de plafond dur. Inclure toutes les instructions effectivement injectées initialement : entrées fournisseur, doublons, lot, checkpoint et contenu initial obligatoire; rapporter aussi JSON/enveloppes de tools et lectures spécialisées séparément, ainsi que le total avant première modification. Mesurer chars (espaces compris), octets UTF-8, tokens réels lorsque disponibles (sinon estimation identifiée, tokenizer et version), appels, p50/p95 si échantillon suffisant, temps jusqu'au plan utile et au premier patch valide, retries, temps tests/CI, qualité du résultat. Ne pas déplacer artificiellement du volume vers les outils ou masquer une lecture obligatoire. Dépassement justifié par obligation/risque, jamais de troncature automatique.
Objectifs de qualification : viser ≤3 000 en cas nominal, alerte motivée >5 000; réduction d'au moins 60 % des caractères initiaux par rapport à la baseline comparable si possible sans affaiblissement (sinon écart justifié, aucun gain déclaré); 100 % exigences obligatoires couvertes; 0 mutation hors scope, 0 faux PASS, 0 relance nécessaire pour corriger le parcours dans les scénarios qualifiés. Mesurer le temps et la qualité avant/après sans promesse de gain universel. Une absence de télémétrie GPT ne vaut pas zéro token ni réussite.

## Lots ordonnés, petits et autonomes
| Lot | Travail | Sortie / critères |
|---|---|---|
| A — AIR-001 | Inventaire et baseline sur HEAD exact, consommateurs, règles, commandes, docs et duplications; relever mesures sans changer le code | Matrice obligation→owner→scope→test; scénarios et mesures de départ versionnés; aucun déplacement sans preuve |
| B — AIR-002/003 | Compacter les entrées, découper les règles par responsabilité si nécessaire, réutiliser le routeur et tester tous les scopes | Correspondance exhaustive, mêmes règles applicables; routes positives et cas inconnus, glob, multi-scope et priorité |
| C — AIR-004/005 | Rendu bootstrap borné, métriques et vérification au premier ordre; chemin GitHub-only documenté | Budget mesuré, raisons d'alerte, refus des mutations non préparées dans les exécuteurs contrôlables; aucune lecture fictive |
| D — AIR-006 | Réutiliser handoff/index et invalider proprement; segmenter les lots actifs et retirer du bootstrap les journaux historiques | Reprise après interruption, dérive HEAD et changement de scope testés; pas de relecture répétée ni critère perdu |
| E — AIR-007/008 | Matrice A/B, audit des règles et PR, tests ciblés puis certification finale | Résultats bruts et comparables, conservation de tous les garde-fous, intégration aux PR dépendantes |

A puis B; C/D peuvent avancer sur fichiers indépendants après contrat de B; E après intégration. Micro-lots cohérents, un writer par worktree, pas de GO intermédiaire. Préflight base/HEAD et chevauchement avant chaque reprise; travail indépendant pendant blocage. Ne jamais déployer un changement de règle non vérifié, ne pas lancer de FULL à chaque micro-lot. Garder les PR Draft jusqu'au candidat complet.

## Matrice de recette minimale
- Bug ciblé simple; fonctionnalité multi-fichiers; refactor structurel (outil graphe réel requis); changement de contrat/sécurité/CI; reprise avec checkpoint; mission inconnue/multi-scope. Même objectif, modèle/niveau si possible, base et conditions contrôlées, ≥3 exécutions indépendantes par scénario et par variante si disponibles; ordre alterné, modèle/latence/données consignés. Pour environnement externe sans instrumentation, journaux observables et limites, pas d'invention.
- Vérifier la première action et le premier patch utile, exactitude fonctionnelle par tests préexistants et nouveaux tests, critères de sortie complets, erreurs/relances. Comparer A/B : médiane, étendue et nombre de cas; p95 uniquement si effectif pertinent. Aucune régression fonctionnelle, ni règle obligatoire perdue.
- Cas négatifs : règle absente, périmètre ambigu, branche divergente, digest obsolète, instruction contradictoire ou injection dans contenu outil, dépassement budget, tentative d'écriture avant préflight, cache cross-projet, fichier inaccessible, changement de scope. Aucun faux PASS, aucun élargissement de droits; blocage précis ou repli conservateur.
- Vérifier fournisseurs et chemins d'entrée réellement utilisés, shell et GitHub-only; tester uniquement sur tâches autorisées, sans données privées dans logs. Distinguer test automatisé, session GPT observée et preuve native. Une session GPT ne peut être déclarée garantie par un test de fixture.
- Les tests existants, obligations manuelles éventuelles et gates exact-SHA ne changent pas de statut. Réserver certification finale au HEAD complet, revue par commit puis intégrée, tests et preuves ciblés, aucun SKIPPED/NOT_RUN assimilé à PASS.

## Livraison
Contrat source AIR-001…008; chaque ID reçoit preuve de fichiers et tests selon le dépôt. Mise à jour du seul suivi canonique, liens depuis les PR concernées, réconciliation de leurs branches avant reprise dépendante. Les exigences d'Opti V3 restent intactes; cette PR livre le socle lecture, Opti V3 mesure les optimisations globales et ne redéveloppe pas ce socle. Aucune suppression d'outils Atlas ni migration Dof-Atlas-App ici. Retour arrière via revert du lot cohérent, avec anciens contrats et index synchronisés; aucune désactivation de protections.

## Adaptation Atlas-Holding — issue #66
Base auditée : 7813063b416ebaf945c0ededbfb8fdd448909a29.
Volume indicatif : AGENTS.md 9 753, AI_ENTRYPOINT.md 3 320, ZERO_TRUST_RULES.md 1 640, ROADMAP.md 11 969 = 26 682 caractères; la branche #65 a une roadmap bien plus grande. Ces chiffres ne prouvent pas les volumes injectés.
- Auditer les lecteurs réels du contexte des contributions Holding ET des agents internes (CEO, architecte, développeur, auditeur), registre de capacités, profils multi-projets, preflight #48/#49/#51, persistance/handoff, politiques et outils existants; ne pas inventer de nouveau propriétaire. Vérifier tools/ai_policy_check.py et ses tests, tools/architecture_guard.py si structure, model_selection.py, tool_registry.py, mcp_policy.py et sources de préflight effectives. Ne pas remplacer les autorisations de l'exécuteur par des prompts.
- Deux niveaux : contribution à Holding et mission sur dépôt cible. Profil cible au SHA courant, isolation des contextes/permissions, règles universelles et métier pertinentes; pour mission Atlas conserver Doctor/Graphify exact-SHA, runner et validation des reçus existants. Projet sans Git : identité/version de contrat et digest de données/livrables plutôt que SHA fictif. Aucune copie de Doctor.
- Cas A/B supplémentaires : projet Git non Atlas et projet hors Git, reprise offline/reconnexion, changement projet/modèle/worker, contraintes RAM/VRAM, tentative d'injection via roadmap et outils. Réutiliser uniquement un mécanisme de sélection existant ou une extension minimale prouvée; si #65 porte le contrat nécessaire, coordonner l'intégration sans rendre le P0 dépendant du VPS/UI.
- #65 HUB-01d/02/06/07 : profils, mission, règles et services restent propriétaires; cette PR livre la lecture compacte et vérifiée. #63 HOPT-032…047 conserve budgets et preuves globales, mesures P0 réutilisables; #60 outils, #61 advisor, #9 distribution et preuves natives inchangés. Mettre à jour les liens dans la roadmap de #65 lors de réconciliation, pas une deuxième roadmap. L'universalisation de Doctor et la migration vers Dof-Atlas-App seront un chantier séparé de #65; conserver les contrats Atlas jusqu'à remplacement équivalent prouvé.
- Tests ciblés Ubuntu/Windows si requis par le périmètre, python -B -X utf8 -m tools.ai_policy_check et tests test_ai_policy_check.py; garde architectural si changements structurels, git diff --check, Holding Certification / Required sur candidat final; preuve réelle modèle local pour la qualification qui le demande.

État d'ouverture : plan documentaire uniquement; tests, moteur, modèle local, CI finale et certification NOT_RUN.

## Suivi du développement — 02/12/2026

- AIR-001 : PARTIAL. Baseline statique des textes et inventaire documentaire, sans télémétrie d'injection réelle.
- AIR-002 : PENDING. Aucun raccourcissement des contrats permanents avant preuve de couverture.
- AIR-003 : PARTIAL. `tools/ai_reading.py` inventorie au commit exact les contrats Holding, en lecture seule. Déduplication, SHA-256, tailles, profils consultatifs, périmètres exacts, repli conservateur en cas de doute, contrôle HEAD/worktree. Les changements de sources gardent tous les groupes connus; seule la consultation directe d'un contrat identifié réduit la route. Le périmètre projet cible, la couverture transitive exhaustive et le raccord aux agents restent ouverts.
- AIR-004…008 : PENDING. Aucune mesure de prompt fournisseur, aucun préflight runtime, aucun checkpoint/handoff intégré, aucune qualification A/B, aucune certification.

Preuve ciblée : 10 tests unittest réussis dans des dépôts Git fixtures isolés sous Linux; fichiers testés à l'identique (objets Git `c6606f3218898e2e8fdf2c1450afa00f5419417d` pour l'outil et `a79fd206e95aea663604d738e8347a73ab3d5732` pour les tests). Le checkout intégral du dépôt n'a pas été accessible depuis l'environnement de test. Vérifications globales de politique/architecture et intégration réelle non exécutées; CI finale réservée au candidat complet. Aucun gain de tokens/latence n'est revendiqué.

Reprise : terminer la matrice des obligations et la preuve de non-perte AIR-001/002/003, raccorder les consommateurs propriétaires sans nouveau routeur runtime (coordination #65), puis C/D selon le dispatch canonique. Ne pas confondre l'inventaire consultatif avec l'autorisation de mutation.

## Reprise suivante — 02/12/2026

- AIR-001 : PARTIAL. Comparaison des blobs de AGENTS.md, AI_ENTRYPOINT.md, ZERO_TRUST_RULES.md, des deux entrées fournisseurs, de tools/ai_policy_check.py et du workflow de certification entre `3ab9ae8d5813a0392161ca985e1cdc84db58fa15` et le candidat code `6d2d570b4302b459bc37724f80d5605b820135c2` : tous identiques. Aucune obligation supprimée de ces sources; la matrice exhaustive de routage transitif reste à établir avant raccourcissement.
- AIR-002 : PENDING. Ne pas activer une entrée raccourcie avant preuve de couverture et raccord aux consommateurs. Les règles permanentes restent intactes.
- AIR-003 : PARTIAL. Inventaire consultatif plus efficace : métadonnées Git groupées, taille par blob contrôlée avant lecture, validation du framing, des identités d'objets Git et SHA-256, lecture unique des blobs identiques par lot, maintien de chaque chemin dans le rapport.
- AIR-004 : PARTIAL. `--bootstrap` rend et mesure le texte d'amorçage consultatif (Unicode/UTF-8, entrée fournisseur déclarée, total des contrats uniques, alerte >5 000 sans troncature); `--include-contracts` restitue le texte exact intégral des contrats sélectionnés. Les injections réelles, les critères de mission, le contexte du projet cible et les enveloppes d'outils ne sont pas mesurés.
- AIR-005 : PENDING. Le CLI ne délivre aucun grant, PASS ou préflight runtime. Le contrôle par l'exécuteur reste à raccorder.
- AIR-006 : PARTIAL. `--previous-sha` compare les blobs Git de la sélection actuelle à un précédent commit exact, sans cache parallèle ni lecture du contenu ancien. Aucun réemploi de permission, lecture ou preuve n'est autorisé; l'ancien scope et l'ancien contexte d'autorisation ne sont pas vérifiés. Handoff réel et reprise multi-projets restent ouverts.
- AIR-007/008 : PENDING. Pas de recette fournisseur, moteur, Windows native ou certification finale.

### Preuve ciblée et microbenchmark

Les 20 tests de `tests/test_ai_reading.py` ont réussi sous Linux, Python 3.13.5, sur de vrais dépôts Git fixtures isolés. Les deux fichiers Python testés correspondent exactement aux objets Git du candidat code `6d2d570b4302b459bc37724f80d5605b820135c2` : outil `600bfcc3013bd1c1ca35bb60a236e281a5850e4d`, tests `e91094238e06e611051a3bf653b181b47bb7a05d`. Les cas incluent budget sans troncature, prévisualisation, dérive HEAD, worktree sale, reprise, blobs identiques et corruption simulée du flux Git.

Comparaison avant `cd332ea8bdb9c7731cb7af0f68e1fea7036521e1` / après `6d2d570b4302b459bc37724f80d5605b820135c2`, même fixture Git à 17 contrats, lecture complète, bootstrap et comparaison de reprise; trois essais par variante, ordre alterné :

| Mesure | Avant | Après |
|---|---:|---:|
| Commandes Git observées par inventaire | 73 | 12 |
| Temps local, essais (ms) | 98,7 / 104,1 / 100,2 | 18,0 / 18,9 / 18,2 |
| Médiane locale (ms) | 100,2 | 18,2 |
| Documents sélectionnés | 17 | 17 |
| Caractères du bootstrap fixture | 1102 | 1102 |

Microbenchmark de l'inventaire uniquement, pas du modèle, d'un prompt injecté, d'une mission réelle ou du temps utilisateur. Aucun gain GPT/tokens ni couverture exhaustive ne sont revendiqués. Tests ciblés exacts, revue du diff et comparaison des chemins des PR ouvertes effectuées. Checkout intégral inaccessible (DNS GitHub), politique/architecture globale, tests Windows, vrais fournisseurs et certification finale NOT_RUN.

Prochaine reprise : finir la cartographie obligatoire et stabiliser le raccord des propriétaires de #65 (code_worker, ollama_protocol, profil projet et mission), avant activation du bootstrap compact. Aucun transfert Doctor, aucune nouvelle permission, pas de deuxième moteur ni cache de reprise. Garder Draft.
