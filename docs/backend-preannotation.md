# Backend de la pré-annotation

Complète [backend-datasets.md](backend-datasets.md), [backend-tabular-annotation.md](backend-tabular-annotation.md),
[backend-timed-media.md](backend-timed-media.md) et [image-annotation-ideas.md](image-annotation-ideas.md). Les conventions
de ces documents s'appliquent (couches, `Actor`, UUID, Alembic, pas de table `users`, formes de réponse par type de tâche).

Une **pré-annotation** est un traitement où un **modèle** propose une réponse pour chaque élément d'une tâche. Un humain
doit **valider, corriger ou rejeter** chaque proposition: tant qu'il ne l'a pas fait, la proposition ne compte pour rien.
Ce que les humains décident est conservé: c'est ce qui permet de savoir quel modèle utiliser ensuite.

## 1. Ce que le frontend fait aujourd'hui (avec des données simulées)

| Besoin | Où dans le frontend |
|---|---|
| Lancer, suivre, arrêter, reprendre, supprimer un traitement | `PreannotationDialog.tsx`, `runs.ts` |
| Les modèles proposés selon le type de tâche | `models.ts` (`modelsFor`) |
| Voir et valider une proposition dans l'espace d'annotation | `ProposalBanner.tsx` et les espaces de travail |
| Enregistrer ce qui a été décidé | `store.ts` (`commitAnswer`, `rejectProposal`, `Decision`, `statsOf`) |
| Comparer les modèles | `PreannotationDialog.tsx` (tableau « Quel modèle choisir ? ») |
| Produire des propositions | `preannotate.ts` (`makeProposal`): **simulation**, à remplacer par un vrai appel de modèle |

Règles déjà en place dans l'interface, que le backend doit garantir:
- Une proposition n'est **jamais** une réponse: elle n'entre ni dans la progression, ni dans l'accord entre annotateurs,
  ni dans les exports tant qu'un humain ne l'a pas validée.
- Le modèle est choisi parmi ceux **compatibles avec le type de tâche** (pas de détecteur d'objets sur du texte).
- Supprimer un traitement retire les propositions pas encore décidées; **les réponses validées et les statistiques restent**.
- Une réponse garde sa **provenance**: `human`, `model` (proposition validée telle quelle) ou `model_edited`.

## 2. Principes

1. **Une couche à part.** Les propositions vivent dans leurs tables, pas dans `annotations`. Une réponse n'est créée que
   par un humain.
2. **Les décisions sont immuables.** Elles ne sont jamais modifiées ni supprimées avec le traitement (voir **8** pour la
   durée de conservation).
3. **Le serveur recalcule ce qui compte.** Le client dit « j'ai validé cette proposition »; c'est le serveur qui compare la
   réponse à la proposition et déduit « telle quelle » ou « modifiée ». On ne fait pas confiance au client pour les
   statistiques.
4. **Un modèle ne voit que ce qu'on lui donne.** Il lit les éléments par URL présignée de courte durée et ne reçoit jamais
   les réponses des humains.
5. **Les erreurs d'un modèle ne bloquent pas les humains.** Un traitement qui échoue laisse intactes les propositions déjà
   faites et les annotations.

## 3. Modèle de données

### 3.1 Les modèles

**`models`**: le catalogue des modèles utilisables.
- `id` (UUID), `name` (ex. `ner-legal`), `description`, `owner`, `status` (`active` | `deprecated` | `disabled`).
- `task_types` (tableau): les types de tâche qu'il sait faire (`ner`, `image_detection`, `audio_transcription`…).
  C'est ce qui fait que le menu n'affiche que les modèles compatibles.
- `modalities` (tableau): les types de données (texte, image, son…), redondant avec les types de tâche mais utile pour filtrer.
- `provider` (`internal` | `http` | `external_api`), `endpoint`, `config` (JSONB, sans secret), `secret_ref` (référence à un
  coffre, jamais la valeur), `timeout_s`, `max_batch`, `cost_per_item` (nullable).
- `external` (bool) et `data_policy`: indique si les données quittent l'infrastructure (voir **7**).

**`model_versions`**: `id`, `model_id`, `version` (`2.1.0`), `released_at`, `changelog`, `status`. **Les statistiques
se rattachent à une version**, pas au nom du modèle: une version corrigée ne doit pas hériter du score de la précédente.

### 3.2 Les traitements

**`preannotation_runs`**
- `id`, `task_id`, `model_version_id`, `dataset_version_id` (la version du dataset est **figée** au lancement).
- `status`: `queued` | `running` | `stopped` | `done` | `failed` | `deleted`.
- `total` (éléments à traiter, fixé au lancement), `processed`, `succeeded`, `failed_items`.
- `selection` (JSONB): quels éléments (voir **4.2**). `params` (JSONB): réglages envoyés au modèle.
- `started_by`, `started_by_username`, `created_at`, `started_at`, `ended_at`, `error` (dernier message d'échec).
- `cost` (estimé puis réel), `deleted_at`.
- Index sur `(task_id, status)`.

**`preannotation_run_items`**: la file de travail. `(run_id, item_ref)` unique, `position`, `status` (`todo` | `done` |
`failed` | `skipped`), `attempts`, `error`. Elle permet l'arrêt, la reprise et les nouvelles tentatives sans recalculer
la sélection.

### 3.3 Les propositions

**`proposals`**
- `id`, `run_id`, `task_id`, `item_ref` (comme pour les annotations: split et ligne, identifiant de série, clip…),
  `model_version_id`.
- `payload` (JSONB): **la même forme qu'une réponse de ce type de tâche** (voir les corps de `PUT …/annotation` des autres
  documents). Ainsi le frontend préremplit le formulaire avec la proposition sans conversion.
- `confidence` (0 à 1, nullable) pour l'élément entier, et, dans `payload`, une confiance **par objet** quand le modèle en
  donne une (par boîte, par entité, par région): voir **10**.
- `status`: `active` | `superseded` | `deleted`.
- `created_at`. Unique `(task_id, item_ref)` parmi les propositions `active`: **un élément n'a qu'une proposition active**;
  une nouvelle proposition d'un autre traitement passe l'ancienne à `superseded`.

**`proposal_decisions`**: **une ligne par annotateur et par proposition**, jamais modifiée.
- `id`, `proposal_id`, `run_id`, `task_id`, `annotator` (`sub`), `outcome` (`accepted` | `edited` | `rejected`),
  `annotation_id` (la réponse produite, nulle si rejetée), `at`.
- Copie **dénormalisée** de ce qui sert aux statistiques, pour qu'elles survivent à toute suppression:
  `model_version_id`, `task_type`, `modality`, `language`, `confidence`, `edit_score` (voir **6.2**), `decision_ms`
  (temps passé sur l'élément).
- Unique `(proposal_id, annotator)`.

**`annotations`** (existante): ajouter `origin` (`human` | `model_accepted` | `model_edited`), `proposal_id` et `run_id`
(nullables). C'est la provenance que le frontend affiche déjà (`Answer.origin`, `model`, `run`).

### 3.4 Un écart avec le frontend à corriger

Le frontend simulé retire la proposition **dès que la première personne l'a décidée**. Le modèle réel est différent: une
tâche a **plusieurs annotateurs**, chacun répond de son côté. La proposition reste donc **active pour tous**, et chaque
annotateur a sa propre décision (`proposal_decisions` est par annotateur). Une proposition n'est « à valider » que pour
ceux qui n'ont pas encore décidé. Au branchement, le compteur « à valider » devient **par utilisateur**.

## 4. Cycle de vie d'un traitement

```
queued ─► running ─► done
            │  ▲
        stop│  │resume
            ▼  │
          stopped          running ─► failed
   (tout état) ─► deleted
```

### 4.1 Lancer

`POST /tasks/{id}/preannotations`, qui renvoie `202` et le traitement en `queued`. Le service refuse si:
- le modèle n'est pas compatible avec le type de tâche ou le dataset (422);
- la personne n'a pas le droit (voir **9**);
- un traitement est déjà `queued` ou `running` sur cette tâche (409). Une seule exécution à la fois par tâche (le
  frontend le fait déjà); des limites globales par utilisateur et par jour s'ajoutent (quota).
- le dataset est une version qui n'est pas prête (fichiers en cours de traitement).

Il estime le **coût** et le renvoie avant exécution (`dry_run=true` pour le seul calcul).

### 4.2 Choisir les éléments

`selection.mode`: `unannotated` (défaut, comme le frontend), `all`, ou `sample` (avec `size` et `seed`). Par défaut, un
élément est ignoré s'il a **déjà une réponse humaine**. L'option `overwrite_proposals` (faux par défaut) décide si l'on
remplace les propositions actives d'un autre traitement.

La sélection est calculée **une fois**, au lancement, et stockée dans `preannotation_run_items`: un élément annoté à la
main pendant le traitement est ignoré à l'exécution (comme le fait `runs.ts`).

### 4.3 Exécuter

Un **worker** (file de tâches) traite la file par lots (jusqu'à `model.max_batch`):
1. Lit les éléments (URL présignées), appelle le modèle.
2. Écrit les propositions et fait avancer `processed` **dans la même transaction**: l'opération est **idempotente**
   (unique `(run_id, item_ref)`), donc un lot rejoué après un plantage ne crée pas de doublon.
3. Vérifie à chaque lot que le traitement n'est pas `stopped` ou `deleted`: l'arrêt est **coopératif** (au plus un lot de
   retard).

Un élément en échec est retenté (3 fois, avec attente croissante), puis passe `failed` sans arrêter le traitement.
Le traitement finit `done` si au moins un élément a réussi, `failed` si le modèle est injoignable ou si plus de la moitié
des éléments échouent (seuil configurable).

### 4.4 Arrêter, reprendre, supprimer

- **Arrêter**: `POST …/stop` → `stopped`. Les propositions déjà faites restent utilisables.
- **Reprendre**: `POST …/resume` → `running`, continue la file là où elle s'est arrêtée (même version de dataset).
- **Supprimer**: `DELETE …` → `deleted` (suppression **logique**). Il passe les propositions `active` du traitement à
  `deleted`; **il ne touche ni aux réponses, ni à `proposal_decisions`**. Il demande confirmation côté interface.

### 4.5 Suivre la progression

`GET /preannotations/{id}` renvoie `status`, `total`, `processed`, `failed_items`, les décisions déjà prises
(`accepted`, `edited`, `rejected`) et le nombre de propositions en attente **pour l'utilisateur courant**. Pour éviter
d'interroger toutes les secondes: `GET /preannotations/{id}/events` (Server-Sent Events) qui pousse chaque changement
d'état et de compteur, avec repli sur un sondage toutes les 3 s.

## 5. API

Préfixe `/api`, connecté, pagination par curseur pour les listes.

**Modèles**
- `GET /models?task_type=&modality=` : les modèles compatibles, avec leurs versions.
- `GET /models/{id}` · administration: `POST /models`, `PATCH /models/{id}`, `POST /models/{id}/versions`.

**Traitements**
- `POST /tasks/{id}/preannotations` : `{ model_version_id, selection, params, dry_run }` → `202`.
- `GET /tasks/{id}/preannotations` : l'historique (y compris les supprimés).
- `GET /preannotations/{id}` · `GET /preannotations/{id}/events`
- `POST /preannotations/{id}/stop` · `POST /preannotations/{id}/resume` · `DELETE /preannotations/{id}`

**Côté annotateur**
- `GET /tasks/{id}/rows` : chaque ligne contient, quand l'utilisateur n'a pas encore répondu, sa **proposition active**:
  `{ "proposal": { "id", "model": "ner-legal", "version": "2.1.0", "confidence": 0.82, "payload": { … } } }`.
- `PUT /tasks/{id}/rows/{ref}/annotation` accepte `proposal_id`. Le serveur compare la réponse à `proposal.payload`
  (voir **6.2**), enregistre `origin` et crée la décision dans la même transaction. Les chemins existants (sans proposition)
  ne changent pas.
- `POST /proposals/{id}/reject` : l'annotateur rejette; une décision `rejected` est créée, aucune réponse.
- `POST /proposals/{id}/accept` (raccourci): enregistre la proposition telle quelle comme réponse de l'utilisateur.

**Statistiques**
- `GET /tasks/{id}/preannotations/stats` : par modèle et version, **pour cette tâche**.
- `GET /model-stats?task_type=&modality=&language=` : par modèle et version, sur **toutes les tâches du même type et du
  même type de données** (le frontend a déjà les deux portées « cette tâche » et « tous les … sur … »).
- Le résultat inclut les effectifs, les parts, la confiance, un score (voir **6**) et une indication de fiabilité
  (« pas assez de décisions »).

## 6. Mesures et choix du modèle

### 6.1 Ce qu'on compte

Par modèle (version), type de tâche et type de données:

| Mesure | Définition |
|---|---|
| `decided` | nombre de décisions |
| `accept_rate` | part de propositions validées **telles quelles** |
| `edit_rate`, `reject_rate` | part de propositions corrigées, rejetées |
| `score` | `(acceptées + corrigées / 2) / décidées` (la définition affichée dans l'interface) |
| `mean_edit_score` | **effort de correction moyen** sur les propositions corrigées (voir 6.2) |
| `decision_ms` | temps moyen et médian passé par élément, avec et sans proposition |
| `confidence_acceptees / rejetees` | confiance moyenne du modèle sur ce qui a été accepté puis rejeté |
| `calibration` | taux d'acceptation par tranche de confiance (0–0,1, 0,1–0,2…) |

### 6.2 L'effort de correction

« Corrigée » ne dit pas si c'était un détail ou une réécriture complète. Le serveur calcule un `edit_score` entre 0 (rien
changé) et 1 (tout refait) en comparant la proposition à la réponse, selon le type de tâche:

| Type de réponse | Calcul |
|---|---|
| Label(s), classification | 0 si identique, 1 sinon (ou 1 − Jaccard pour plusieurs labels) |
| Valeur de régression | `|valeur − proposition| / (max − min)` de l'échelle |
| Texte (transcription, description) | distance d'édition normalisée (Levenshtein / longueur) |
| Entités, régions temporelles | 1 − F-mesure des empans appariés par IoU |
| Boîtes, polygones | 1 − IoU moyen des objets appariés (les objets ajoutés ou supprimés comptent 1) |
| Suivi d'objets | 1 − IoU moyen image par image après interpolation (`box_at`) |
| Cellules (tableau) | part de cellules différentes |

Ce calcul est un module (`app/services/proposal_diff.py`) testé avec des **vecteurs partagés**, car il décide de ce que
l'interface affichera comme « corrigée ».

### 6.3 Recommander un modèle

- Un modèle n'est **comparable** qu'avec au moins N décisions (le frontend utilise 10; en production 30 par modèle est
  plus honnête). En dessous, on affiche les chiffres sans classement.
- Le classement s'appuie sur la **borne basse d'un intervalle de confiance** (intervalle de Wilson) du score, pas sur la
  moyenne: 5 décisions parfaites ne battent pas 200 décisions à 90 %.
- La recommandation est donnée **par type de tâche et de données** (et par langue quand elle existe): un modèle excellent
  sur le texte français n'est pas recommandé sur du texte anglais sans mesure.
- **Pas de recommandation automatique silencieuse.** L'interface propose, un humain choisit.

### 6.4 Les biais à connaître

- **Biais d'ancrage.** Un annotateur qui voit une proposition a tendance à l'accepter. Un taux de validation de 95 % peut
  mesurer la fatigue, pas la qualité du modèle. Pour le mesurer, prévoir un **mode « à l'aveugle » sur un échantillon**
  (par exemple 5 % des éléments, tirés au hasard): l'annotateur répond sans voir la proposition, et on compare sa réponse
  à celle du modèle. Les éléments à l'aveugle donnent la **vraie** concordance.
- **Validations de complaisance.** Repérer les annotateurs qui acceptent presque tout en un temps très court
  (`decision_ms` très bas et taux d'acceptation proche de 1). Ne pas les exclure automatiquement: les signaler.
- **Éléments d'or.** Quelques éléments dont la réponse est connue (annotée à la main par un expert) servent à mesurer si
  les annotateurs valident à tort des propositions fausses.
- **Dérive.** Les statistiques se calculent sur une **fenêtre glissante** en plus du total (un modèle peut se dégrader si
  les données changent).

## 7. Intégration des modèles

Une interface unique, indépendante du fournisseur: `POST {endpoint}/predict`, avec pour chaque élément la **même
forme que la réponse attendue** (voir les autres documents), plus un champ `confidence` facultatif.

```jsonc
// requête
{ "task": { "type": "ner", "labels": [ { "id": "…", "name": "PERSONNE", "description": "…", "kind": "entity", "value_type": "text", "formats": [] } ] },
  "items": [ { "ref": "train:12", "url": "https://…presigned…", "text": null } ],
  "params": { } }

// réponse
{ "results": [ { "ref": "train:12", "confidence": 0.82, "payload": { "spans": [ { "label_id": "…", "start": 12, "end": 24 } ] } } ],
  "errors": [ { "ref": "train:13", "message": "…" } ] }
```

- **Les labels de la tâche, avec leurs descriptions, formats et exemples, sont envoyés au modèle** (ce sont des consignes
  pour un modèle généraliste). Le modèle renvoie des `label_id` de la tâche, jamais des noms libres. Le serveur **rejette**
  (et compte comme échec) les labels inconnus.
- Le serveur **valide chaque `payload`** avec les mêmes règles que celles d'une annotation humaine (bornes, labels existants,
  nombre de points…) avant de l'écrire. Une proposition invalide devient un échec d'élément, pas une proposition cassée.
- **Données qui quittent l'infrastructure.** Un modèle `external = true` envoie les éléments à un tiers. Chaque dataset a une
  politique (`allow_external_models`: faux par défaut); le serveur refuse le lancement sinon, et le dialogue le dit.
  Les URL présignées sont de courte durée et jamais journalisées.
- Les **secrets** (clés d'API) ne sont jamais dans `config`: seulement une référence au coffre.
- Coût: `cost_per_item × total` estimé avant, réel après; un plafond par traitement et par jour.

## 8. Conservation et suppression

- `proposal_decisions` et les statistiques agrégées sont **conservées** même si le traitement, la tâche ou le dataset sont
  supprimés (les colonnes dénormalisées n'ont pas de clé étrangère bloquante).
- Elles ne contiennent **ni le contenu annoté ni les réponses**, seulement des identifiants, des nombres et des dates, pour
  pouvoir les garder sans conserver de données personnelles. Durée de conservation à fixer (voir **12**).
- Les propositions `deleted` et `superseded` sont purgées au bout de 30 jours (configurable). Elles peuvent contenir le
  contenu prédit.
- Supprimer un **modèle** le passe `disabled`; ses versions et ses statistiques restent pour l'historique.

## 9. Permissions

| Action | Qui |
|---|---|
| Voir les modèles compatibles | toute personne qui peut lire la tâche |
| Lancer, arrêter, reprendre, supprimer un traitement | créateur de la tâche, maintainer du dataset, admin |
| Voir et valider les propositions | toute personne qui peut annoter la tâche |
| Rejeter une proposition | idem (cela ne touche que sa propre décision) |
| Voir les statistiques d'une tâche | créateur, maintainer, admin; les annotateurs voient seulement les leurs |
| Voir les statistiques entre tâches (`/model-stats`) | maintainer d'au moins un dataset concerné, admin |
| Gérer le catalogue de modèles | admin |

Les statistiques par annotateur (qui accepte trop vite) ne sont **jamais montrées aux autres annotateurs**.

## 10. Granularité de la confiance

Le frontend ne connaît qu'**une confiance par élément**. Les modèles en fournissent souvent plusieurs (une par boîte, par
entité, par région), et c'est plus utile: on peut ne montrer ou ne préremplir que ce qui dépasse un seuil.

- Dans `payload`, chaque objet peut avoir `confidence` (spans, boîtes, régions, pistes, paires question-réponse).
- `proposals.confidence` est l'agrégat (minimum ou moyenne, au choix du modèle) pour l'élément.
- Option de tâche à prévoir: `min_confidence` (n'afficher que les propositions au-dessus) et « seulement les éléments en
  dessous d'un seuil » pour l'apprentissage actif (voir **12**).

## 11. Correspondance avec le frontend

| Frontend | Backend |
|---|---|
| `PreRun` (`store.ts`) | `preannotation_runs` + `preannotation_run_items` |
| `Proposal` | `proposals` (`payload` = la réponse attendue) |
| `Decision`, `commitAnswer`, `rejectProposal` | `proposal_decisions`, `PUT …/annotation` avec `proposal_id`, `POST /proposals/{id}/reject` |
| `runs.ts` (`startRun`, `stopRun`, `resumeRun`, `deleteRun`, minuteur) | les routes de **5** et le worker de **4.3** |
| `models.ts` (`modelsFor`) | `GET /models?task_type=` |
| `preannotate.ts` (`makeProposal`) | un appel `POST {endpoint}/predict` (voir **7**) |
| `statsOf` | `GET …/stats` (le calcul est côté serveur; le frontend n'affiche que) |
| `Answer.origin`, `model`, `run` | `annotations.origin`, `proposal_id`, `run_id` |

Conversions à prévoir:
- Les compteurs « à valider » deviennent **par utilisateur** (voir **3.4**).
- `Proposal.runId` et `Decision` deviennent des identifiants serveur; le frontend n'invente plus de `Decision`.
- La progression passe d'un minuteur à des événements serveur (`events`) ou un sondage.
- Le calcul de `score` et d'acceptation vient du serveur; le tableau du dialogue ne fait plus que l'afficher.

## 12. Ordre de construction proposé

1. **Catalogue de modèles** (`models`, `model_versions`) et `GET /models?task_type=`; un modèle interne trivial pour tester.
2. **Lancer un traitement** sur le type de tâche le plus simple (classification de texte): table des traitements, file,
   worker, propositions, progression, arrêt, reprise, suppression, tests.
3. **Valider**: `proposal_id` sur `PUT …/annotation`, `reject`, `proposal_decisions`, provenance dans `annotations`.
4. **Statistiques et comparaison** (`stats`, `model-stats`, intervalle de Wilson), sans le mode à l'aveugle.
5. **Autres types de tâche**, un par un: pour chacun, la validation du `payload` et le calcul d'`edit_score` avec ses
   vecteurs de test.
6. **Mode à l'aveugle, éléments d'or et détection de complaisance.**
7. **Modèles externes**: politique de données, secrets, coût et plafonds.
8. **Plus tard**: apprentissage actif (proposer d'abord les éléments les plus incertains), ré-entraînement à partir des
   réponses validées, choix automatique du meilleur modèle par défaut.

Chaque étape: migration Alembic, tests, mise à jour de `docs/data-model.*`.

## 12bis. Ce qui est construit (issue 84)

La couche des propositions existe, **sans file ni worker**: la plateforme n'exécute aucun modèle. Celui ou celle qui en
fait tourner un (un script, un carnet) ouvre un traitement, envoie ses prédictions **en lots JSON** (jusqu'à 2000 lignes
par appel) et le ferme. Un envoi de fichier pourra s'ajouter plus tard sur la même couche.

| Ce qui est dans le code | Où |
|---|---|
| Tables `preannotation_runs`, `proposals`, `proposal_decisions`; `annotations.origin`, `proposal_id`, `run_id` | `models/preannotation.py` |
| Ouvrir, lister, arrêter, reprendre, terminer, supprimer un traitement; envoyer un lot | `routers/preannotations.py` |
| Valider (`PUT …/annotation` avec `proposal_id`, ou `POST /proposals/{id}/accept`), rejeter | idem, `services/annotations.py` |
| Statistiques d'une tâche par version de modèle: `GET /tasks/{id}/preannotations/stats` | `services/preannotations.py` |
| Effort de correction par type de tâche | `services/proposal_diff.py` (vecteurs dans `tests/services/test_proposal_diff.py`) |

Écarts avec les sections précédentes, voulus:
- Le modèle est **nommé** (`model`, `version`, texte libre) et non lié au catalogue (étape 1 de l'ordre ci-dessus): les
  statistiques se regroupent par ce couple. Le lien vers le catalogue viendra avec lui.
- Pas de table `preannotation_run_items` ni de sélection d'éléments: l'envoi est idempotent par (traitement, ligne), ce
  qui rend un lot qui a échoué à moitié rejouable tel quel. Une ligne déjà décidée par quelqu'un n'est plus modifiée.
- Statuts d'un traitement: `running` (il prend des lots), `stopped`, `done`, `deleted`. Supprimer efface les
  propositions, **pas** les réponses ni les décisions (`proposal_decisions` n'a aucune clé étrangère bloquante).
- Un lot est vérifié **en forme** (le bon champ pour la tâche, des étiquettes de la tâche, une valeur dans l'échelle, des
  lignes qui existent); les positions et le texte d'une entité ne sont vérifiés que lorsque quelqu'un valide, puisque
  c'est là que le texte de la ligne est lu. Un élément invalide est renvoyé dans `rejected`, les autres sont gardés.
- La décision est **créée à la soumission** (pas pour un brouillon) et seulement si `proposal_id` est envoyé: le serveur
  compare la réponse à la proposition (une raison est un commentaire, pas une correction), pose `origin`
  (`model_accepted`, `model_edited`) et note `accepted` ou `edited` avec son `edit_score`. Une décision ne change plus; si
  la réponse est modifiée ensuite, `origin` suit la réponse, la décision reste.
- Un annotateur ne voit que ses décisions dans les statistiques; ceux qui peuvent éditer la tâche voient celles de tous.
- Frontend (issue 85): `PreannotationDialog` de l'API (`ApiPreannotationDialog.tsx`): ouvrir un traitement (modèle, version),
  le suivre, l'arrêter, le terminer, le supprimer, comparer les versions; la bannière d'une proposition dans les espaces de
  classification, d'extraction et de tableau (valider tel quel, corriger puis envoyer, rejeter). SDK: `client.tasks`,
  `task.start_run`, `run.send_proposals`, `task.stats()`.
- Pas encore: `GET /model-stats` entre tâches, l'intervalle de Wilson, le mode à l'aveugle, les types d'image, audio et
  vidéo (leur `payload` et leur `edit_score` viendront avec leurs tâches).

## 12ter. Les préannotateurs (issue 139, épopée 144)

Un **préannotateur** est un programme (un worker, un script, un service) qui fait tourner un modèle et produit des
propositions. Il **s'enregistre lui-même** et dit ce qu'il sait faire; ensuite (issue 140) il vient chercher le travail,
au lieu que la plateforme l'appelle: rien n'a à atteindre sa machine.

| Ce qui est dans le code | Où |
|---|---|
| Table `preannotators` (unique `(owner, name)`) | `models/preannotation.py` |
| `PUT /api/preannotators/{owner}/{name}` (enregistrer; deux fois la même chose ne change rien; après un changement, remplace ce qui était dit et fait revenir un préannotateur parti), `POST …/heartbeat`, `DELETE` (partir), `GET` (un, ou la liste) | `routers/preannotators.py` |
| Les règles | `services/preannotators.py` |

- **Ce qu'il déclare** : `task_types` (au moins un, vérifiés contre les types de tâche que la plateforme sait faire:
  un inconnu est refusé avec la liste des connus), `modalities` (vide: toutes celles de ses tâches), `languages` (libres),
  `max_batch` (1 à 2000), `params` (un petit schéma: nom, type `string|integer|number|boolean|choice`, défaut, bornes,
  options, description; le défaut et les bornes sont vérifiés) et `shared`.
- **En ligne** n'est pas stocké : c'est calculé depuis `last_seen_at` (`PREANNOTATOR_ONLINE_AFTER_SECONDS`, 90 s par
  défaut: quelques battements manqués). Un préannotateur arrêté reste dans la liste, hors ligne. `DELETE` le met hors
  ligne tout de suite (`left`) et un battement est alors refusé (409): il faut s'enregistrer de nouveau.
- **Qui le voit** : son propriétaire seul (les autres reçoivent 404). `shared` le rend utilisable par ceux qui peuvent
  éditer le dataset sur lequel il doit travailler : `GET /api/preannotators?dataset=owner/name&task_type=…&online=…` les
  trouve, avec les siens, et filtre par type de tâche, par modalité du dataset et par présence. Sans `dataset`, la liste
  est celle de la personne. Une personne en a 50 au plus (`PREANNOTATORS_MAX`).
- **Écart avec l'issue** : l'adresse porte le propriétaire (`{owner}/{name}`, comme un dataset) et non le seul nom: deux
  personnes peuvent nommer le leur pareil. L'enregistrement se fait avec le jeton d'accès de son propriétaire (portée
  écriture); un jeton limité à ce seul usage vient avec l'issue 143.
- Pas encore : le SDK (141), l'interface (142), la politique de confidentialité (143).

## 12quater. La file de travail (issue 140, épopée 144)

Deux modes de run coexistent. En **push**, un script ouvre un run (`model`) et envoie ses lots lui-même. En **file**,
on donne la tâche à un préannotateur enregistré (`preannotator: "owner/name"`) et c'est lui qui vient prendre les lignes.

| Ce qui est dans le code | Où |
|---|---|
| `POST /api/tasks/{id}/preannotations` avec `preannotator`, `params`, `selection` (au lieu de `model`) | `routers/preannotations.py` |
| `POST /api/preannotators/{owner}/{name}/claim` et `/results` (propriétaire seul) | `routers/preannotators.py` |
| Table `preannotation_items` (une ligne du run: `todo`, `leased`, `done`, `failed`, bail, essais) | `models/preannotation.py` |
| Les règles | `services/preannotation_queue.py` |
| Le balayage (`POST /api/internal/dataset-uploads/expire`, déjà appelé par le worker) | `routers/internal.py` |

- **Lancer** : refusé si le préannotateur ne fait pas ce type de tâche ou cette modalité, s'il est hors ligne ou parti,
  si un run en file est déjà en cours sur la tâche (409), si les paramètres ne respectent pas son schéma (les défauts
  sont complétés), ou s'il n'y a rien à faire. Les lignes sont choisies **au lancement** et gardées : `unannotated`
  (défaut: sans réponse soumise), `all`, ou `sample` (`size` lignes, tirage reproductible avec `seed`).
- **Prendre** : `claim` donne un lot sous un **bail** (`PREANNOTATION_LEASE_SECONDS`, 300 s) : texte de la ligne, ou
  colonnes et cellules pour un tableau, avec les étiquettes de la tâche et les paramètres. Les lignes sortent par split
  puis par rang. Sans travail : `lease` nul. Demander est un signe de vie. Deux demandes ne reçoivent jamais la même
  ligne (`FOR UPDATE SKIP LOCKED`). Les lignes sont lues avec les droits de la personne qui a lancé le run.
- **Rendre** : `results` envoie des propositions (vérifiées comme celles du push; une invalide fait échouer sa ligne,
  les autres sont gardées) et les lignes qu'il n'a pas pu faire. Deux fois les mêmes résultats ne changent rien. 409 si
  le bail est inconnu ou que ses lignes sont reparties ailleurs, ou si le run est arrêté.
- **Bail expiré** : au prochain `claim`, les lignes reviennent (`todo`) jusqu'à `PREANNOTATION_MAX_TRIES` (3) essais,
  puis échouent. Une ligne répondue à la main entre-temps est laissée de côté.
- **État du run** : `queued` → `running` au premier lot; `done` quand plus rien n'est à faire; `failed` si aucune ligne
  n'a pu être faite ou si le préannotateur est parti depuis `PREANNOTATION_ABANDON_AFTER_SECONDS` (1 h). `stopped` et
  la reprise marchent comme pour le push. `queue` dans la réponse compte les lignes par état.
- Un run en file refuse l'envoi direct de propositions. Les propositions restent des propositions: jamais des réponses.

## 12quinquies. Le SDK des préannotateurs (issue 141, épopée 144)

Le SDK donne seulement le contrat (`sdk/myhug/preannotator.py`, `_preannotator.py`, `apreannotator.py`) : la classe
`Preannotator` (`name`, `task_types`, `max_batch`, `params`, `setup`, `predict(task, items)`), les aides qui construisent
un résultat sans écrire le JSON (`task.label`, `entities`, `value`, `answers`, `cells`, `Failed`), `serve` / `aserve`
(enregistrement, battements, `claim`, `predict`, `results`, arrêt propre, départ du registre) et `dry_run` pour essayer
sans serveur. Une ligne qui échoue n'entraîne pas son lot; un `predict` qui lève fait échouer le lot (chaque ligne avec
la raison) et la boucle continue. Les résultats sont renvoyés avec `retry=True` : les mêmes résultats deux fois ne
changent rien (140). `task.give(...)` donne une tâche à un préannotateur. Mode d'emploi : `sdk/README.md`.
Pas encore : les aides pour les images, sons, vidéos et séries, qui viennent avec leurs tâches (#125).

## 12sexies. Le dialogue de préannotation (issue 142, épopée 144)

Dans le dialogue de préannotation d'une tâche (`ApiPreannotationDialog`), la section « Demander à un préannotateur »
(`PreannotatorPicker`) liste ceux qui répondent au type de la tâche et lisent le dataset (`GET /api/preannotators?dataset=…
&task_type=…`, relue toutes les 15 s) : version, en ligne ou non, ce qu'ils savent faire, et les résultats de leurs versions
tirés des statistiques de la tâche (#84). Un préannotateur hors ligne est montré et ne peut pas être choisi; si aucun n'est
en ligne, le dialogue renvoie vers la documentation du SDK. Les paramètres qu'il déclare deviennent un formulaire (texte,
nombre avec bornes, choix, case à cocher; les défauts sont préremplis, un champ vidé n'est pas envoyé). On choisit les
lignes (sans réponse, toutes, ou un échantillon d'une taille donnée), puis on lance.

Le suivi d'un run en file : avancement (lignes faites ou échouées sur les lignes choisies), temps restant d'après le
rythme depuis le lancement, arrêt et reprise (un run `failed` ne reprend pas), lignes échouées avec leur message
(`GET /api/preannotations/{id}/failures`, 200 premières, éditeurs seulement), et un avertissement quand le préannotateur
ne donne plus signe de vie (`preannotator_online` sur le run) : le run n'est pas laissé en silence. Les propositions
arrivent dans les écrans qui les montrent déjà.

## 12septies. Confiance, limites et jeton d'un préannotateur (issue 143, épopée 144)

Un préannotateur reçoit les lignes d'un dataset et exécute du code que la plateforme ne contrôle pas.

- **Politique du dataset** : `datasets.allow_external_preannotators` (faux par défaut, `PATCH /api/datasets/{owner}/{name}`
  par ceux qui peuvent l'éditer). Les lignes vont aux préannotateurs du propriétaire du dataset; à ceux d'un autre
  seulement si le dataset le permet. Le lancement est refusé sinon (403, avec la raison), et le dialogue le dit et offre
  la case. La politique est relue à chaque `claim` : si le propriétaire la retire, le run échoue et plus aucune ligne ne
  sort.
- **Jeton limité** : portée `preannotator` (`POST /api/tokens`, par une personne connectée). Il n'atteint que
  `/api/preannotators/…` (enregistrer, battement, `claim`, `results`) pour les préannotateurs de son propriétaire : toute
  autre route, même en lecture, répond 403. Le jeton agit comme son propriétaire; un préannotateur ne reçoit que les lignes
  des runs lancés pour lui, sous bail, et ne peut pas rendre les résultats d'un bail qu'il ne détient pas (409).
- **Limites** (réglages, avec défauts) : `PREANNOTATION_MAX_ITEMS` (lignes d'un run), `PREANNOTATION_MAX_LEASE_ITEMS` (500,
  lignes d'un bail quel que soit son `max_batch`), `PREANNOTATION_MAX_TRIES` (3), `PREANNOTATION_LEASE_SECONDS` (300),
  `PREANNOTATION_MAX_RUNS_PER_DAY` (20 par tâche et par 24 h, sinon 429), `PREANNOTATION_MAX_RESULT_BYTES` (5 Mo par
  appel `results`, sinon 413).
- **Ce qui est gardé** : le préannotateur, sa version et les paramètres du run restent sur le run; la proposition les
  montre (nom, version, paramètres) et les statistiques se lisent par version.
- **Adresses signées** : pour les images (12octies), l'adresse est celle du stockage, signée, valable pour ce fichier
  seulement et jusqu'à la fin du bail plus cinq minutes. Elle n'est jamais écrite dans un journal.

## 12octies. Les images (issue 167, épopée 125)

Premier morceau de l'épopée 125 : les images dont la réponse est simple.

- **Les types** : `image_classification` (un label, ou plusieurs quand la tâche l'autorise : `labels`),
  `image_caption` (`captions`, de 1 à 10 textes non vides) et `image_vqa` (`pairs`, la réponse est un texte : ni
  passage ni source). Un mauvais champ, un label d'une autre tâche ou une légende vide sont refusés par l'élément, comme
  pour le texte. Les formes et les points ont leur section (12nonies).
- **Les lignes** sont les images du jeu de données (`row_counts` : le nombre d'images par split, pas le nombre de
  lignes d'un tableau). Une proposition pour une image qui n'existe pas est refusée.
- **`claim`** donne à chaque élément un objet `image` : `path`, `url`, `content_type`, `width`, `height`. L'adresse
  `url` est signée par le stockage (comme celle d'un navigateur), s'ouvre avec un simple `GET` sans jeton, et n'ouvre que
  cette image. Elle est refaite à chaque `claim`; l'API de la plateforme ne voit jamais les octets.
- **Les décisions** gardent `modality = "image"` et, pour la correction, l'effort est `1 - Jaccard` des labels, la
  distance des textes pour les légendes, et celle des paires pour les questions.
- **L'écran** (`ImageAnswerWorkspace`) part de la proposition tant qu'on n'a pas répondu : la réponse envoyée porte
  `proposal_id`, et le serveur dit si elle garde ou corrige la proposition. Le bandeau « valider tel quel / rejeter » est
  celui des autres tâches.
- **Le SDK** : `item.image.read()` (octets du fichier; seules les adresses `http` et `https` sont lues),
  `task.multilabel([...])`, `task.describe([...])`, `dry_run` sur des fichiers (`Path`) ; l'exemple est
  `sdk/examples/describe_images.py`.

## 12nonies. Les formes et les points (issue 169, épopée 125)

Deuxième morceau : `image_detection`, `image_segmentation`, `image_polyline` (champ `objects`) et `image_keypoints`
(champ `keypoints`). Ce sont les mêmes champs qu'une réponse.

- **Le contrat** : `objects = [{label_id, points: [[x, y], ...], reason?}]` en fractions de l'image (0 à 1). Une boîte est
  ses quatre coins. `keypoints = [{instance, label_id, x, y, occluded}]`. Une liste vide est une proposition valable
  (le modèle n'a rien trouvé).
- **La vérification** est celle d'une réponse (mêmes fonctions : labels de la tâche, au moins 3 points pour un polygone
  et 2 pour une ligne, au plus `max_points`, points dans l'image, un point par instance et par label, 100 instances).
  Une proposition qui ne les respecte pas échoue pour sa ligne seulement (`rejected`). Un nombre hors de 0–1 est refusé
  plus tôt, par le schéma, avec tout l'appel (422) : le SDK le dit avant d'envoyer.
- **`payload_of` / `canonical`** : `same` compare les formes arrondies à 1e-6, sans tenir compte de l'ordre.
- **L'effort** (`proposal_diff.effort`) : pour les polygones, une forme proposée est « gardée » quand une forme du même
  label la recouvre au moins à moitié (IoU, sur une grille de 64 × 64, les polygones sont tracés une fois); pour les
  lignes, quand leur écart moyen (20 points répartis sur la longueur) reste sous 2,5 % de l'image; effort = `1 - F` des
  formes. Pour les points clés, un point est gardé quand il a bougé de moins de 2 % de l'image et reste aussi visible;
  effort = part des points non gardés. L'effort n'est nul que si les deux côtés sont identiques.
- **L'écran** : `ShapesForm` et `KeypointsForm` partent de la proposition (formes dessinées, déplaçables, supprimables,
  ajoutables) ; le bandeau « valider tel quel / rejeter » est celui des autres tâches.
- **Le SDK** : `task.boxes`, `task.polygons`, `task.lines`, `task.keypoints`, `item.image.fractions` (pixels vers
  fractions), les vérifications de `dry_run`, l'exemple `sdk/examples/outline_images.py`.
- **Pas ici** : appeler un modèle pour un clic ou une boîte (propositions interactives), seuil de confiance.

## 12decies. Les adapters du SDK (issue 170, épopée 125)

Troisième morceau : la colle pour appeler un modèle, dans le SDK (`myhug.adapters`). Rien ne change côté plateforme : elle
ne lance toujours aucun modèle, et le SDK n'en dépend d'aucun (l'adapter reçoit la fonction du modèle en argument).

- **Les familles** : `ZeroShot` (CLIP, SigLIP : les noms des labels sont les prompts), `Grounding` (Grounding DINO,
  OWL-ViT : les labels sont ce qu'on cherche), `Detector` et `Segmenter` (YOLO, DETR, Mask2Former : leurs propres classes),
  `LLM` (`classification`, `row_label`, `ner`, `qa`, `cell_review` : le prompt, le JSON de la réponse).
- **Chaque adapter** est appelable `(task, items) -> list[Result]` : `predict` fait `return self.adapter(task, items)`.
  Un item qui échoue (le modèle lève, dit un label inconnu) devient `Failed`, sans toucher le reste du lot.
- **`ClassMap`** : les classes d'un modèle vers les labels de la tâche, écrites une fois en paramètre du préannotateur
  (`"person=human, car=vehicle, bus=-"`, `-` écarte la classe). Une classe au nom d'un label y va seule. Ce qui ne mène à
  rien est écarté, compté (`left_out`) et dit une fois dans les logs ; une classe envoyée vers un label qui n'existe pas
  est une erreur pour l'item.
- **Les offsets du `ner`** sont retrouvés dans le texte par l'adapter : le modèle donne le passage, pas les caractères.
- **L'exemple** `sdk/examples/model_adapters.py` a un préannotateur par famille, essayé avec des faux modèles.

## 12undecies. Seuil de confiance et relecture triée (issue 172, épopée 125)

Cinquième morceau : choisir quelles propositions voir, et dans quel ordre les relire. Rien n'est accepté en bloc : tout
passe encore par une personne.

- **`GET /api/tasks/{id}/rows?min_confidence=0.6`** : les propositions moins sûres que le seuil ne sont pas montrées (la
  ligne reste dans la liste, sans proposition). Une proposition qui ne dit pas sa confiance n'est pas connue pour être
  en dessous : elle reste. `total` ne change pas.
- **`...&order=confidence_asc|confidence_desc`** : la liste devient une **relecture** : seules les lignes qui ont une
  proposition active, les moins sûres (ou les plus sûres) d'abord, sans confiance en dernier. `total` est leur nombre,
  `offset` et `limit` portent sur ce classement, et chaque ligne garde son propre `row_index` (elle est relue là où elle est
  dans le jeu de données). `left` dit combien restent à décider (ni décision, ni réponse de moi). Une ligne à laquelle
  j'ai répondu reste dans la liste : elle ne bouge pas. Un ordre ne se combine pas avec `filter` ni `sort` (422), et il
  faut pouvoir répondre à la tâche.
- **Les tables** prennent le seuil seulement : elles ont déjà leur tri par colonne.
- **Les statistiques** (`.../preannotations/stats`) ont `bands` par modèle et version : cinq tranches de confiance
  (0–0,2, 0,2–0,4... la dernière contient 1) avec décidées, gardées, corrigées, rejetées et `accept_rate`. Une décision
  dont la proposition n'avait pas de confiance n'est dans aucune tranche. Elles servent à choisir le seuil.
- **L'écran** : un bloc « Propositions à relire » (seuil et ordre) dans l'espace d'annotation des tâches qui ont des
  propositions, retenu par tâche dans le navigateur (`localStorage`). Le dialogue de pré-annotation montre les tranches.
- **Pas ici** : accepter en bloc au-dessus d'un seuil (voir les questions ouvertes), calibrer la confiance d'un modèle.

## 12duodecies. La description des colonnes (issue 173, épopée 125)

Sixième morceau, première partie : `column_schema`. Cette tâche n'a pas de lignes à répondre : une personne décrit chaque
colonne (rôle, type, formats, unité, sens). Un préannotateur peut proposer ces descriptions.

- **Une colonne est une « ligne »** d'un split à part, `columns`, et son numéro est sa **place** dans la dernière
  version du jeu de données. Les propositions, la file, les baux, les décisions et les statistiques sont donc celles des
  autres tâches. Une proposition porte `column = {name, role_label_id, value_type, formats, unit, description}` ;
  elle est refusée (pour sa ligne seulement) si `name` n'est pas la colonne à cette place, si le rôle n'est pas un label de
  la tâche, ou si le type, les formats, l'unité ou le texte sortent des limites d'une description.
- **`claim`** donne à chaque élément un objet `column` : `name`, `dtype`, `value_type`, `description` (ce que le jeu de
  données dit déjà) et `values`, au plus 20 valeurs différentes (200 caractères chacune) lues dans les 200 premières lignes
  **comme la personne qui a lancé le traitement peut les lire**. Le préannotateur ne reçoit jamais le tableau. Les règles de
  confidentialité sont celles des lignes (un préannotateur d'une autre personne ne lit les valeurs que si le propriétaire
  l'autorise).
- **Sélection** : `unannotated` donne toutes les colonnes (une description n'est pas une réponse de ligne : la file ne
  saute pas les colonnes déjà décrites).
- **Les décisions** : `PUT /api/tasks/{id}/columns/{colonne}` accepte `proposal_id` (et `decision_ms`) ; le serveur
  compare la description à la proposition et enregistre la décision, une fois : « gardée » si rien ne diffère, sinon
  « corrigée », avec un effort égal à la part des cinq champs (rôle, type, formats, unité, texte) qui diffèrent. Le rejet
  est `POST /api/proposals/{id}/reject`. `POST /api/proposals/{id}/accept` est refusé (422) pour ces tâches : on garde une
  proposition en décrivant la colonne. Les statistiques comptent comme pour les autres tâches (modalité `table`).
- **`GET /api/tasks/{id}/columns/proposals`** : ce que les modèles ont proposé et que je n'ai pas décidé (une colonne que
  j'ai déjà décrite n'y est plus).
- **L'écran** (`ColumnsWorkspace`) : une colonne qui a une proposition démarre dessus, avec « valider tel quel » et
  « rejeter » ; enregistrer avec des changements corrige.
- **Le SDK** : `item.column` (`Column`), `task.column(item, type=..., role=..., formats=..., unit=..., description=...)`,
  `dry_run` sur des `Column(...)`, l'exemple `sdk/examples/describe_columns.py`.
- **Appliquer au schéma** reste le geste d'une personne qui édite le jeu de données (`/apply`) : une proposition de
  modèle ne change jamais le schéma de référence.

## 12terdecies. Les sons et les vidéos (issue 174, épopée 125, première tranche)

Septième morceau, découpé : cette tranche couvre `audio_classification`, `audio_caption`, `audio_segments`,
`audio_transcription`, `video_classification`, `video_caption` et `video_segments`. Le suivi d'objets (`video_tracking`)
et les séries temporelles ont chacun leur issue.

- **Une ligne est un fichier** (son ou vidéo), par sa place dans le split, comme pour les images. Les propositions, la
  file, les baux, les décisions et les statistiques sont ceux des autres tâches ; la modalité des statistiques est
  `audio` ou `video`.
- **Les propositions** : un label (ou plusieurs si la tâche le permet) pour une classification, des textes pour une
  légende, et pour les tâches de plages `regions = [{start, end, track, label_ids, text, reason}]`, en secondes depuis le
  début du fichier. Le serveur applique les règles d'une réponse, sauf la durée du fichier (lue seulement quand une
  personne valide, car la file ne lit pas les fichiers) : une plage dure 0,05 s au moins, est sur une piste de la tâche,
  a un seul label de la tâche ; un segment a un label, une transcription un texte ou un label. Une proposition sans plage
  utile est refusée, pour sa ligne seulement. Une plage au-delà de la fin du fichier est acceptée à l'envoi et refusée
  (422) à la validation.
- **`claim`** donne à chaque élément un objet `media` : `path`, `url` (adresse signée du stockage qui ouvre ce fichier
  jusqu'à un peu après la fin du bail, sans jeton), `content_type`, `duration_s`, et `sample_rate`, `channels`, `fps`,
  `width`, `height` quand ils sont connus. Le préannotateur lit le fichier au stockage, pas par l'API.
- **L'effort** d'une proposition de plages est `1 - F` : une plage du modèle est gardée si une plage de la personne la
  recouvre pour moitié ou plus (intersection sur union du temps) avec le même label (pour une transcription, sans tenir
  compte du label) ; en transcription, une plage gardée compte à hauteur de la ressemblance de son texte avec le texte
  corrigé. Les légendes et les labels d'un son ou d'une vidéo se comptent comme ceux d'une image.
- **L'écran** : le formulaire des plages part de la proposition (`RegionsForm`), le bouton de pré-annotation est offert
  sur ces tâches ; valider tel quel ou corriger enregistre la décision comme pour les autres.
- **Le SDK** : `item.media` (`Media`, avec `read()`/`aread()`), `task.segments([(début, fin, "label")])`,
  `task.transcript([(début, fin, "texte")])`, `dry_run` sur des `Media(...)` (la durée sert à vérifier les plages),
  l'exemple `sdk/examples/mark_sounds.py`.

## 12quaterdecies. Les propositions interactives (issue 171, épopée 125)

Quatrième morceau : une personne clique un objet (ou trace une boîte autour) et un préannotateur qui est là rend le
polygone en quelques secondes (SAM et ses semblables). Ce n'est ni un lot ni une proposition.

- **Ce n'est pas une proposition.** Rien n'est gardé pour un modèle et rien n'est compté : le polygone est un
  **brouillon de la personne**, qu'elle corrige et valide comme une forme dessinée ; sa réponse est `human`, sans
  `proposal_id`. Les statistiques par modèle n'en parlent donc pas.
- **Le préannotateur annonce `interactive`** à l'enregistrement (refusé s'il ne répond ni `image_detection` ni
  `image_segmentation`). Comme tous les préannotateurs il vient chercher son travail : `POST
  /api/preannotators/{owner}/{name}/calls/claim` retient la question quelques secondes (`INTERACTIVE_WAIT_SECONDS`) et rend
  un appel (`id` nul s'il n'y en a pas : demander de nouveau tout de suite). Un appel porte l'image (adresse signée, valable
  `INTERACTIVE_IMAGE_SECONDS`, sans jeton), les labels de la tâche et le prompt : `points` (`x`, `y`, `positive`) et/ou
  `box` `[x1, y1, x2, y2]`, en fractions de l'image, et le label choisi. Il répond à `/calls/{id}/answer` par `points` (le
  polygone, en fractions) ou `error` (pourquoi il n'y en a pas).
- **L'appel de la personne** : `POST /api/tasks/{id}/rows/{split}/{ligne}/suggest` (clics et/ou boîte, label). Il faut
  pouvoir répondre à la tâche, qu'elle soit ouverte et que ce soit une tâche de boîtes ou de contours. Le serveur choisit
  un préannotateur **en ligne**, interactif, qui répond à ce type, qui est à la personne ou partagé, et qui peut lire les
  données (règles de la 143 : celui d'un autre n'a l'image que si le propriétaire du jeu de données l'autorise). La requête
  attend la réponse, au plus `INTERACTIVE_DEADLINE_SECONDS` : **504** passé le délai, **502** si le préannotateur dit qu'il
  n'a pas pu ou rend une forme invalide (mêmes règles qu'une forme : dans l'image, 3 points au moins, pas trop de points),
  **409** si personne n'est là, **429** au-delà de `INTERACTIVE_CALLS_PER_MINUTE` appels par personne et par minute.
- **`GET /api/tasks/{id}/interactive`** dit si un préannotateur pourrait répondre maintenant : l'écran n'offre son outil
  que dans ce cas.
- **Où c'est gardé** : la table `interactive_calls` (appel, état `pending`/`taken`/`done`/`failed`/`expired`, résultat). Elle
  ne sert qu'à passer l'appel et la réponse (plusieurs processus du serveur) et à limiter les appels ; un appel que la
  personne n'attend plus n'est plus donné.
- **L'écran** : l'éditeur de formes ajoute l'outil « Clic pour détourer » (touche O) quand un préannotateur est là. Un clic
  ou une boîte tracée appelle ; le polygone arrive comme une forme avec le label choisi, sélectionnée pour être corrigée.
  Une erreur s'affiche et la personne continue à la main.
- **Le SDK** : `interactive = True` et `outline(task, image, prompt)` (`prompt.clicks`, `positives`, `negatives`, `box`,
  `label`, `pixels(image)`), qui rend `[(x, y), ...]` en fractions ou `Failed("pourquoi")`. `serve` et `aserve` répondent
  aux appels dans un autre fil, pendant que `predict` travaille. Exemple : `sdk/examples/outline_from_click.py`.

## 12quindecies. Le suivi d'objets dans une vidéo (issue 186, épopée 125)

Suite de la 174 : `video_tracking`. Une proposition suit des objets à travers la vidéo.

- **La proposition** porte `tracks = [{label_id, keyframes: [{t, box, outside}], reason}]` : `t` en secondes, `box` =
  `[x1, y1, x2, y2]` en fractions de l'image (le premier coin avant le second), `outside` quand l'objet est caché à partir
  de cet instant. Le serveur applique les règles d'une réponse (label de la tâche, boîte dans l'image, un seul point clé
  par instant, au moins un où l'objet est vu), sauf la durée de la vidéo, lue à la validation. Une proposition sans piste
  est refusée, pour sa ligne seulement.
- **La file** donne `media` (adresse signée, durée, fps, taille) comme pour les autres vidéos.
- **L'effort** est `1 - F` : une piste du modèle est gardée quand une piste de la personne, du même label, la recouvre pour
  moitié ou plus. Le recouvrement de deux pistes est la moyenne des recouvrements de leurs boîtes aux instants des points
  clés des deux (boîte tenue puis déplacée en ligne droite entre deux points clés, absente après `outside` ; un objet vu par
  l'un et caché pour l'autre ne compte pour rien).
- **L'écran** : le formulaire des pistes part de la proposition (`TracksForm`) et le bouton de pré-annotation est offert.
- **Le SDK** : `task.tracks([("voiture", [(0, (x1, y1, x2, y2)), (2.5, box, True)])])`, vérifié par `dry_run` (instants dans
  la vidéo, boîtes dans l'image, un point clé par instant). Un modèle de suivi (SAM 2 avec ByteTrack) rend ses boîtes image
  par image ; il lui revient de n'envoyer que les points clés utiles.

## 12sexdecies. Les séries temporelles (issue 187, épopée 125)

Dernier morceau de la 174 : `timeseries_classification`, `timeseries_caption` et `timeseries_segments`.

- **Une ligne est une série** (le fichier d'une série, par sa place dans le split). Les propositions, la file, les baux, les
  décisions et les statistiques sont ceux des autres tâches ; la modalité des statistiques est `timeseries`.
- **Les propositions** : un label (ou plusieurs), des textes, ou des plages `regions` **en points** (comptés depuis 0, un
  point au moins, jusqu'au dernier point `points - 1`). Mêmes règles qu'une réponse, la fin de la série étant lue à la
  validation (la file ne lit pas les fichiers) : une plage au-delà est acceptée à l'envoi et refusée (422) à la validation.
  L'effort des plages est celui des sons : `1 - F` par recouvrement, d'au moins la moitié, avec le même label.
- **`claim`** donne à chaque élément un objet `series` : `path`, `url` (adresse signée du **fichier** de la série, sans
  jeton, jusqu'à un peu après la fin du bail), `content_type`, `key`, `points`, `time_column`, `start`, `end`, `freq` et
  `value_columns`. **La plateforme n'envoie pas les points** : les valeurs restent dans le fichier (le serveur ne les lit
  jamais) et le préannotateur lit le CSV ou le Parquet comme il veut, les colonnes dont il a besoin. C'est un écart avec
  l'idée de départ de l'issue (« les points d'une fenêtre ») : pas de lecture de fichier côté serveur, pas de limite à
  fixer, et un modèle de séries lit de toute façon des colonnes entières.
- **L'écran** : le formulaire des plages (déjà celui des séries) part de la proposition, et le bouton de pré-annotation est
  offert sur ces tâches.
- **Le SDK** : `item.series` (`Series`, avec `read()`/`aread()`), `task.label`, `task.describe`, `task.segments` (en points),
  `dry_run` sur des `Series(url, points=...)` qui vérifie les plages, l'exemple `sdk/examples/mark_series.py`.

Avec cette tranche, chaque famille de tâches de l'épopée 125 a des propositions (la liste complète est dans
`preannotation-models.md`).

## 13. Questions ouvertes

1. **Plusieurs traitements en parallèle** sur la même tâche (deux modèles pour les comparer sur les mêmes éléments)? Le
   frontend n'en autorise qu'un à la fois. Comparer deux modèles sur **les mêmes éléments** donne une mesure bien plus
   juste que sur des éléments différents.
2. **Écraser les propositions d'un autre traitement** par défaut, ou les garder à côté (l'annotateur choisit)?
3. **Validation en bloc.** Accepter d'un coup toutes les propositions au-dessus d'un seuil de confiance, avec un contrôle
   par échantillon? Cela contourne l'idée d'une validation humaine par élément; à n'autoriser que sur décision explicite
   d'un maintainer, avec audit.
4. **Qui paie** le calcul, et existe-t-il des quotas par organisation?
5. **Durée de conservation** des décisions et des statistiques, et leur sort si un dataset est supprimé pour des raisons
   juridiques (droit à l'effacement).
6. **Mode à l'aveugle**: obligatoire, ou réglable par tâche? Quelle part de l'échantillon?
7. **Plusieurs annotateurs et une seule proposition.** Quand l'un l'accepte et l'autre la rejette, la décision « du
   modèle » compte-t-elle deux fois dans la statistique? Proposition: oui, une décision par annotateur, la vérité de
   référence étant tranchée par la revue.
8. **Ré-entraînement.** Les réponses validées servent-elles à améliorer le modèle, et avec quel consentement des
   propriétaires du dataset?
9. **Version des labels.** Si le créateur renomme ou décrit un label pendant un traitement, les propositions déjà faites
   gardent l'ancien sens. Faut-il les marquer périmées?
10. **Modèles internes ou externes en premier.** Les deux demandent des politiques différentes (données, coût, latence).
