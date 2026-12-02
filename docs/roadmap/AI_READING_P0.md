# P0 — Lecture IA compacte et fiable
Date : 02/12/2026 · Statut : PARTIAL — lecture et reçus consultatifs, compaction non activée · Risque : HIGH (règles et validation, pas de permission nouvelle).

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


## Suivi actif — 02/12/2026

Candidat code : `718edc0f61136c2a5833595b7a2c296a0e3d22fe`. Les journaux précédents sont conservés dans
[Git au SHA ef9844e](https://github.com/r9327/Atlas-Holding/blob/ef9844e12c53608df5983291ed989289a8fabf82/docs/roadmap/AI_READING_P0.md);
ne pas les réinjecter à chaque reprise. Cartographie et proposition de
compaction non activée dans [AI_READING_BASELINE.md](AI_READING_BASELINE.md).
Les critères ci-dessus demeurent inchangés.

| ID | État | Preuve / suite |
|---|---|---|
| AIR-001 | PARTIAL | Baseline statique et cartographie des plages des trois entrées actives; consommation transitive et télémétrie réelle non qualifiées. |
| AIR-002 | PARTIAL | Candidat de point d'entrée de 1714 caractères, proposition de déplacement intégral du texte, aucune activation ni retrait des règles. Vérifier politique et consommateurs avant migration. |
| AIR-003 | PARTIAL | Inventaire exact-SHA, lecture Git groupée, lots explicites, chemins bornés, contrôle racine/objets, repli conservateur. Couverture transitive et route projet cible ouvertes. |
| AIR-004 | PARTIAL | Bootstrap, mesures Unicode/UTF-8 et seuils 3 000/5 000; distinguer candidat et scénario incluant AGENTS actif. Injection fournisseur, enveloppes, lot/critères et handoff réels NOT_OBSERVED. |
| AIR-005 | PARTIAL | Reçu de récupération exact, section/plage/digest, vérification recalculée sur entrées épinglées; ni signature, ni grant, ni lecture prouvée. Préflight runtime NOT_RUN, raccord propriétaire obligatoire. |
| AIR-006 | PARTIAL | Comparaison exact-SHA des blobs, pas de cache ni de transfert de preuve, ancien scope non vérifié. Handoff existant et invalidation projet/autorisation à raccorder. |
| AIR-007 | PENDING | Recette A/B complète, GPT High/GitHub, local et Windows natif. |
| AIR-008 | PENDING | Audit intégré et certification finale; réconciliation #65/#63/#69. |

### Vérifications réellement effectuées

- 34 tests ciblés `python -B -m unittest discover -s tests -p test_ai_reading.py -v`
  réussis sous Linux / Python 3.13.5 dans de vrais dépôts Git fixtures.
  Objets testés et vérifiés au candidat code : outil
  `68b64d16ea6cc9bae3778f4242b373d6bf384dbb`,
  tests `1cd2c53eab219ea514f0a8a1487bc8dbef8bfd80`.
- Cas nouveaux : lot absent/symlink/glob, provider explicitement ciblé,
  périmètre groupé/borné, reconstruction exacte des sections, changement
  de scope/état, reçus falsifiés même rehashés, JSON ambigu, budget réel
  de l'entrée active, index de sections borné, environnement Git redirigé
  et racine de worktree incorrecte.
- Cinq commits de code sur la branche Draft depuis `ef9844e12c53608df5983291ed989289a8fabf82`.
  Contrôle de diff limité aux deux fichiers Python transférés : aucune
  erreur d'espaces signalée par git diff --no-index --check. Comparaison
  des blobs des entrées, du check IA et du workflow : tous inchangés.
  Revue ciblée du delta, pas de certification de PR.
- Microbenchmark antérieur conservé au SHA historique : 17 contrats,
  73→12 commandes Git, médiane 100,2→18,2 ms sur trois essais.
  Le catalogue et les contrôles ont évolué; ne pas réutiliser ce chiffre
  comme mesure du candidat actuel ou d'un prompt GPT.
- Checkout intégral inaccessible (DNS GitHub), politique/architecture
  globale, intégration moteur, Windows, fournisseurs réels et CI finale
  NOT_RUN. Aucun gain GPT/tokens revendiqué. La configuration Git locale
  doit rester contrôlée; cet outil n'est pas une sandbox.

### Reprise prioritaire

Raccorder la couverture de lecture aux propriétaires de #65 inspectés
au SHA `97b7e67b47f911ef979dc281340117999b3ff20b` sans modifier
concurremment leur snapshot/worker; réconcilier les branches avant
activation du point d'entrée compact. Adapter et vérifier le check IA
existant, puis réception sur les scénarios réels et intégration des
reçus au circuit existant. Pas de nouveau moteur, permission, cache ou
workflow. Garder Draft jusqu'au candidat complet.
