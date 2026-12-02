# P0 — Lecture IA compacte et fiable
Date : 02/12/2026 · Statut : PARTIAL — lecture et reçus consultatifs, compaction non activée · Risque : HIGH (règles et validation, pas de permission nouvelle).

## Résultat visé et limites
Réduire le temps entre le premier ordre et le premier acte de développement pertinent, ainsi que les tokens et appels de lecture, sans réduire la qualité, les exigences, le niveau de preuve ou les contrôles existants. Cette PR est autonome sur la branche principale. Les PR voisines sont des points de compatibilité, pas des dépendances ni des prérequis de fusion. Une seule autorité par obligation, pas de deuxième routeur, moteur de validation, mémoire, registre ou workflow CI. Ne pas traiter le symptôme iOS comme cause démontrée; mesurer séparément latence réseau, fournisseur, outils et contexte. Aucune migration Doctor, refonte runtime, nouvelle dépendance obligatoire, dépense, permission ou modification de ruleset dans ce lot.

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

Candidat code : `58b39fe5fda0d3ece6f9e4116796482f60e440d3`. Historique des vérifications précédentes :
[état au 7815122](https://github.com/r9327/Atlas-Holding/blob/781512218b4da8f18df3259a1eceecbe7665c4f7/docs/roadmap/AI_READING_P0.md).
Cartographie : [AI_READING_BASELINE.md](AI_READING_BASELINE.md).
Les critères de réception ci-dessus demeurent inchangés.

| ID | État | Preuve / suite |
|---|---|---|
| AIR-001 | PARTIAL | Baseline statique et cartographie; consommation transitive et télémétrie réelle non qualifiées. |
| AIR-002 | CODE_DONE (Draft) | AGENTS 9753→1743 caractères; ancien blob intégral déplacé sans modification, pointeurs et CORE adaptés; qualification réelle avant main. |
| AIR-003 | PARTIAL | Inventaire exact-SHA groupé; transport runtime des chemins explicites; couverture transitive et sélection par profil/Doctor ouvertes. |
| AIR-004 | PARTIAL | Bootstrap et budget statique; AGENTS + entrée déclarée Claude 1955 / Copilot 2003 caractères; injection réelle et enveloppes NOT_OBSERVED. |
| AIR-005 | PARTIAL | Reçu consultatif recalculé; transport Git exact, refus des contrats absents/altérés/hors budget et protection des chemins; préflight global et intégration propriétaire non qualifiés. |
| AIR-006 | PARTIAL | Comparaison exact-SHA des blobs et garde HEAD avant écriture; handoff et invalidation projet/autorisation à raccorder. |
| AIR-007 | PENDING | Recette A/B complète, GPT High/GitHub, local et Windows natif. |
| AIR-008 | PENDING | Audit intégré et certification finale; réconciliation #65/#63/#69 et vérification distribution #9. |

### Vérifications réellement effectuées

- Compaction : commit `58ff05bff1e9830aaf9b398539b9f1c713468f9f`.
  AGENTS initial et contrat déplacé possèdent le même blob
  `9a18d8eae36189ee36007c1cc46f6d57ff6e6fdb`; nouvelle entrée
  `a9c9b2429f80d6a4225e4557c3e0cfa308f74530`.
  Contrôle de 24 chemins réguliers non vides et des pointeurs dans l'arbre.
- Linux : 36 tests ai_reading réussis sur dépôts fixtures, fichiers
  exacts `b321900fb963cfd1f49cd1bc94ed41517fdd1e58` et
  `7cb7d04103ce3aec5a2e60daf9c929a708b3c177`.
  13 tests ai_policy_check réussis avec entrées synthétiques, code/tests
  exacts `0d3725b24e434d0475f90ba059570323a22fe1b5` et
  `849fa7764be0f06f84a35e110feec3b44143a91d`; ce n'est pas le
  contrôle du checkout réel.
- Runtime : 11 essais supplémentaires réussis sous Linux sur dépôts Git
  fixtures avec extraits source vérifiés (longueurs et FNV64 identiques
  au candidat) : lecture exacte UTF-8, liens, chemins, doublons, absence,
  état sale/HEAD obsolète, limite, contrôle de transport et chemins protégés.
  Harnais isolé, inspect et constantes de fixture : ni suite intégrale,
  ni service de production, ni inférence réelle. Les tests ajoutés au
  dépôt couvrent git_worktree, code_worker et ollama_protocol; leur
  exécution dans le checkout complet reste NOT_RUN.
- Checkout intégral inaccessible (DNS GitHub) ; politique/architecture
  globale, suites intégrées, Windows, modèle réel, A/B et CI finale NOT_RUN.
  Aucun résultat de certification, aucun gain tokens/latence GPT revendiqué.

### Raccord runtime et reprise

`GitWorktrees.read_contract_context` lit les chemins obligatoires explicitement
fournis par le propriétaire, au SHA de la mission et dans le worktree propre.
Le service et le code worker acceptent `required_contract_paths` depuis leur
appelant de confiance; Ollama valide le transport, réserve les octets et
n'échantillonne pas deux fois les mêmes chemins. Couverture EXPLICIT_PATHS_ONLY;
le mode historique sans configuration n'est pas qualifié. Aucun grant
supplémentaire, aucun cache ou registre nouveau. Dépassement de 64 KiB ou
de la limite de requête existante : blocage, sans troncature des règles.
La limite du contexte effectif du modèle doit encore être qualifiée.

#65 inspectée au SHA `97b7e67b47f911ef979dc281340117999b3ff20b` :
réconcilier les changements de git_worktree, code_worker, service,
ollama_protocol et leurs tests, conserver les signatures et protections
spécifiques au moteur universel. Le profil de projet et Doctor restent
responsables du choix exhaustif des chemins, de leur preuve et des
autorités. Ne pas faire déterminer ces chemins par le LLM ou le seul
inventaire Holding. Raccorder préflight et handoff existants, traiter
l'identité/digest hors Git et qualifier le parcours réel. Vérifier les
pins d'installation du script Ollama (#9). Ensuite effectuer la recette
A/B et la certification exacte-SHA unique du candidat complet.
Garder Draft : pas de fusion ni de PASS implicite.

### Compatibilité du transport AIR-005 (reprise Dot)

Pour un scope explicite, le superviseur exige le signal de capacité
`project_contracts_v1` avant tout appel `plan_patch`. Il vérifie ensuite
que l'adaptateur a soumis le SHA et la liste ordonnée de chemins/digests
attendus avant d'appliquer le patch. Un ancien adaptateur, un accusé absent
ou un digest inattendu bloquent le patch. Sans scope configuré, le
comportement historique est inchangé et reste hors qualification.
L'accusé atteste uniquement le transport par l'adaptateur épinglé, pas
la lecture effective, le budget de tokens du modèle ni un PASS.
Préflight propriétaire, profil exhaustif et pins de livraison restent
à qualifier; ne pas autoriser de repli silencieux.

Le paramètre keyword-only a été déplacé pour éviter un conflit textuel
dans `holding/service.py` avec #65 (`97b7e67`), sans importer cette branche.
Un test du service exerce le chemin avec un processus réel de fixture,
contrat exact et état `QA_PENDING` sans preuve certifiée. La sélection des
contrats par les propriétaires et le raccord fonctionnel de #65 restent
à qualifier. Les essais A/B incluant Codex/Work n'ont pas été lancés lors
de cette reprise; Windows natif et inférence Ollama réelle restent
distincts des essais sur doubles.


### Préflight autonome et démarrage configuré

Le moteur accepte une configuration d'installation v7, créée par le circuit
d'enrôlement existant lorsque le propriétaire lui fournit
`required_contract_paths` pour le dépôt canonique. Les anciens formats
restent compatibles ; aucun chemin n'est choisi par le modèle, par la roadmap
ou par une autre branche. Ce mode valide la sélection explicite, sans prétendre
inventorier toutes les obligations transverses d'un projet.

Avant de créer une branche de mission, le préflight Git valide les documents
au SHA de base (documents réguliers, UTF-8, tailles, empreintes). Un échec ne
crée ni branche ni entrée de création dans le journal. Le daemon revérifie les
autorisations et refuse une base déplacée. Reprendre sur une branche de mission
ne réutilise pas un ancien reçu : les documents sont relus au SHA du worktree,
et une base canonique déplacée ou une règle changée bloque le parcours configuré.
Le test d'intégration exerce l'installation et le vrai daemon avec un faux
serveur Ollama local ; les essais Windows natifs et fournisseur restent séparés.

Pour comparer indépendamment un reçu avant édition, utiliser le même SHA,
le même type de tâche, les mêmes chemins, fournisseurs et lots sur les deux
commandes. Garder le reçu hors du worktree pour ne pas rendre celui-ci sale :

```text
python -B -X utf8 -m tools.ai_reading --sha SHA --task structural --path holding/code_worker.py --lot docs/roadmap/AI_READING_P0.md --receipt-only
python -B -X utf8 -m tools.ai_reading --sha SHA --task structural --path holding/code_worker.py --lot docs/roadmap/AI_READING_P0.md --verify-receipt
```

La deuxième commande lit sur stdin le JSON généré par la première. Un scope
différent, un arbre sale, un SHA obsolète ou un reçu modifié aboutissent à un
blocage, pas à une autorisation. Le contrôle n'atteste pas que l'agent a lu ou
appliqué les documents.


### Routage spécialisé et lecture groupée

L'enrôlement v7 accepte en option une table de routes du propriétaire, sans
nouveau registre ni dépendance. Exemple de fragment d'installation :

```json
{
  "required_contract_paths": ["AGENTS.md", "AI_ENTRYPOINT.md"],
  "contract_routes": {
    "guide-ui": {
      "patch_paths": ["src/ui/", "docs/guide.md"],
      "contracts": ["docs/rules/ui.md", "docs/rules/accessibility.md"]
    }
  }
}
```

La mission exacte déclenche la lecture du socle et de ses règles spécialisées
avant génération. Les répertoires sont explicites, postfixés par `/` ;
la casse et les limites de répertoire sont vérifiées avant toute écriture.
Une mission non référencée reçoit l'union des règles configurées, sans ajout
de permissions. Les règles d'une autre route restent protégées en écriture.
Le modèle et la roadmap ne choisissent pas ni n'étendent la route ; l'équipe
du projet reste responsable de déclarer les obligations transitives.
Un scope inconnu hors configuration ne constitue pas une preuve d'exhaustivité.

Le routeur de contribution et le moteur utilisent le même lecteur d'objets
Git. En runtime, chaque collecte fait un `ls-tree`, une lecture groupée des
tailles et une lecture groupée des contenus. Les blobs identiques ne sont lus
qu'une fois, mais chacun de leurs chemins compte dans le budget transmis.


### Télémétrie de qualification locale

Le moteur configuré demande une mesure sans texte à l'adaptateur Ollama.
L'événement `CODER_CONTEXT_MEASUREMENT` conserve le nombre de caractères
des messages envoyés, le temps de l'appel local et les compteurs que
[l'API Ollama](https://docs.ollama.com/api/chat) retourne réellement
(tokens de prompt et durées serveur). Une valeur non fournie ou mal formée
reste `null`, pas zéro. Un ancien adaptateur sans mesures continue à être
compatible si son accusé de règles est correct. Ces données ne déterminent
ni permissions, ni qualité, ni couverture, ni certification. La suite de
tests l'exerce avec un serveur de test ; cela ne constitue pas un essai
A/B fournisseur.


### Recette Windows du chemin de lecture

Sur une machine Windows qui dispose déjà de l'adaptateur natif construit
depuis le candidat et d'un modèle Ollama local épinglé, le harnais existant
accepte une recette dédiée, sans télécharger de modèle ni toucher à un
projet réel :

```powershell
py -3.13 -B -X utf8 -m tests.native_windows_code_mission_smoke --agent C:\Atlas\agents\AtlasHoldingAgent.exe --model-json C:\Atlas\agents\AtlasHoldingModel.json --qualify-reading
```

Le test crée un dépôt jetable et écrit un marqueur aléatoire uniquement dans
un document de règles spécialisé non visible par la collecte facultative.
Il exige un patch limité à la portée enrôlée et un AST exact où le marqueur
apparaît sans ajout de code exécutable. Il refuse un compteur de tokens
Ollama manquant, ne passe jamais en mode simulé et laisse la mission en
`QA_PENDING`. Un succès éventuel atteste ce scénario local précis, pas le
parcours A/B complet ni la certification.

### Premier ordre de l’IA qui contribue au dépôt

Le point d’entrée ouvre d’abord, en lecture seule, le fichier ou le test
directement lié à la demande. Le mode `--first-order` vérifie le SHA, le
scope et la présence des contrats sans envoyer leurs contenus. La politique
de routage est le seul blob qu’il charge pour calculer son plan. Le texte
intégral des règles reste obligatoire avant l’édition; la liste renvoyée
n’accorde ni permission ni validation. Sans shell, suivre le même ordre de
lecture par blobs GitHub épinglés. L’export des contrats et la vérification
du reçu restent disponibles pour le moment où ils sont nécessaires.


### Verrou local avant le premier patch

Le parcours du développeur utilise le même reçu de récupération qu’avant.
`--guarded-patch RECU.json` lit le diff sur stdin, exige un worktree associé
au clone Holding, une branche dédiée, un HEAD exact et propre, puis exige
que chaque fichier modifié soit présent parmi les chemins approuvés.
Le texte complet des règles et les permissions restent indépendants du reçu.
Le contrôle applique et met en index le correctif, sans commit, push ni CI ;
il ne s’applique pas aux autres outils d’écriture, dont GitHub sans shell.

Le test de bout en bout applique le même petit correctif par Git brut et
par le verrou, puis vérifie un résultat et un test fonctionnel identiques.
Il couvre également un reçu modifié, un SHA obsolète, une mutation hors
périmètre et la tentative de modification de la structure. Ce n’est pas
une mesure de qualité d’un modèle fournisseur.


### Couverture du routeur de contribution — scripts et profils d'exemple

Le parcours `--first-order` et le reçu reconnaissent maintenant les fichiers
réguliers versionnés sous `scripts/` et `examples/profiles/`. Le socle et
l'intégralité des contrats spécialisés restent sélectionnés. Les fichiers
absents, globaux ou hors des familles connues restent non résolus ; aucun
reçu ne confère une autorisation. Pas de modification du moteur local.

Régression reproduite avant correction et quatre tests ciblés réussis après
correction sur dépôts Git fixtures Linux, avec les blobs source de
`tools/ai_reading.py` et `holding/git_contract_blobs.py` vérifiés. Contrôle
statique de politique exécuté sur données de fixture, pas sur le checkout
intégral. Suite complète, Windows natif, A/B fournisseur et certification
sur le nouveau candidat : NOT_RUN. AIR-003 reste PARTIAL.


### Verrou local : vérification réelle du texte avant mutation

Une régression a montré qu'un diff textuel peut modifier la partie ASCII
d'un blob contenant des octets binaires. Le verrou contrôle maintenant
l'encodage UTF-8 du diff et des blobs Git cibles exacts, refuse NUL,
les blobs incohérents et un dépassement de 8 Mio de contenu cible distinct,
avant `git apply --index`. Un fichier vide régulier reste admissible.
Le propriétaire explicite traite les changements hors de ce périmètre.

Cinq tests ciblés sur dépôts Git fixtures Linux réussis après correction,
incluant les refus sans modification, le budget et un patch UTF-8 valide.
Les sources du routeur et du lecteur Git ont été vérifiées par empreinte de
blob. Le contrôle statique IA a été exécuté sur données de fixture ; checkout
complet, suite complète, Windows natif et certification du nouveau HEAD
restent NOT_RUN. Aucun changement de permission, runtime ou workflow.


### AIR-006 — comparaison compacte au premier ordre de reprise

Le mode `--first-order --previous-sha SHA_PRECEDENT` réutilise le comparateur
existant pour les blobs des contrats actuellement sélectionnés. Il renvoie
un compteur inchangé et les chemins modifiés ou absents/non réguliers avant,
sans exporter les empreintes détaillées ni charger les textes des contrats.
Les contrats absents au SHA courant restent bloquants. Le scope historique,
la lecture, les permissions et la réutilisation des preuves restent non
vérifiés/non autorisés ; les règles complètes restent obligatoires avant édition.

Régression du mode combiné reproduite, puis onze tests ciblés sur dépôts Git
fixtures Linux réussis, dont les tests existants de comparaison détaillée,
lecture groupée et premier ordre. Un seul blob de contenu (profil consultatif)
est lu pour le premier ordre de reprise ; le JSON du scénario nominal reste
sous 3 000 octets. Pas de mesure fournisseur déduite. Contrôle de politique sur
fixture réussi ; checkout complet, Windows natif et certification au nouveau
HEAD NOT_RUN. Le raccord de reprise runtime reste distinct. AIR-006 PARTIAL.


### AIR-005/006 — reçu local v2 lié à la branche et au worktree

La reproduction sur deux branches au même SHA a montré qu'un reçu pouvait
être rejoué dans un autre worktree. Le reçu v2 lie maintenant le ref complet
et l'empreinte des emplacements Git résolus, sans exporter les chemins locaux.
Le verrou les recontrôle avant mutation. Une autre branche, un autre clone
ou un changement de worktree impose un nouveau reçu. Les reçus v1 ne sont
pas transférés ; aucune nouvelle permission ou preuve de lecture n'est donnée.

Douze tests ciblés sur dépôts Git fixtures Linux réussis après correction,
incluant un clone distinct à branche identique, le renommage de branche et
l'application après renouvellement. Source de production vérifiée par blob,
contrôle IA sur fixture réussi. La suite intégrée, le vrai modèle, les essais
Windows natifs et la certification du nouveau HEAD restent NOT_RUN. Le
premier ordre reste sans lecture des contrats et sans coût de liaison du reçu.
