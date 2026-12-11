# Backend des données tabulaires et de la régression

Complète [backend-datasets.md](backend-datasets.md), qui décrit les datasets, les tâches d'annotation et le texte.
Ce document ne répète pas ce qui y est déjà: il ajoute ce que demandent **les datasets tabulaires** et **la
régression** (texte et tabulaire). Les conventions (couches, `Actor`, UUID, Alembic, pas de table `users`) sont
celles du premier document.

## 1. Ce que le frontend fait aujourd'hui

**Tâches tabulaires** (grille plein écran, panneau à droite, enregistrement au fil de l'eau):

| Tâche | Ce que fait l'annotateur | Réponse |
|---|---|---|
| `row_label` | choisit un label pour une ligne (normale, suspecte, doublon…), raison facultative | `label`, `reason` |
| `cell_review` | signale une cellule (erreur, manquante, aberrante, format), donne la valeur corrigée et une raison | `cells[colonne] = { issue, corrected, reason }` |
| `column_schema` | décrit une colonne: rôle, type, formats, unité, description | `columns[colonne] = { role, valueType, formats, unit, description }` |

**Régression** (`regression`, pour le texte et le tabulaire): un nombre par texte ou par ligne, sur une échelle
définie par le créateur de la tâche (`min`, `max`, `step`, `unit`, légende de chaque extrémité), raison facultative.

Les fichiers concernés: `features/datasets/annotation/TabularWorkspace.tsx`, `ScaleInput.tsx`, `ScaleForm.tsx`,
`store.ts` (types `CellNote`, `ColumnNote`, `Scale`, `Answer`).

## 2. Changements au modèle de données

### 2.1 Types de tâche et configuration

`annotation_tasks.type` passe de `classification | ner | qa` à:

```
classification | ner | qa | regression | row_label | cell_review | column_schema
```

La configuration propre à un type ne doit pas multiplier les colonnes. Proposition: une colonne
`config JSONB` validée par un **modèle Pydantic par type** (union discriminée sur `type`), au lieu de colonnes
nullables:

| Type | `config` |
|---|---|
| `regression` | `{ "min": 0, "max": 10, "step": 0.5, "unit": "€", "min_label": "…", "max_label": "…" }` |
| `row_label`, `cell_review`, `column_schema`, `classification`, `ner` | `{}` (les labels sont dans `annotation_labels`) |
| `qa` | `{}` |

- Règles de validation de `regression`: `min < max`, `step > 0`, valeurs finies. Le `PATCH /tasks/{id}` peut changer
  l'échelle **sans toucher aux valeurs déjà données**: le frontend le promet à l'utilisateur. Les valeurs hors de la
  nouvelle échelle restent stockées; le service les marque `out_of_range` dans les statistiques (voir **5**).
- `row_label`, `cell_review` et `column_schema` réutilisent `annotation_labels` tel quel: les labels de `cell_review`
  sont les types de problème, ceux de `column_schema` sont les rôles. Les champs propres à l'extraction d'entités
  (`kind`, `value_type`, `formats`, `examples`) restent à `NULL` pour ces tâches.

### 2.2 Le schéma d'un dataset tabulaire

Le frontend suppose qu'un dataset tabulaire a un **schéma de référence** (`Dataset.schema`): ce que chaque colonne
doit contenir. Il sert à afficher le format attendu et à valider les valeurs corrigées. Il lui faut une vraie table:

**`dataset_columns`**
- `id`, `version_id`, `position` (ordre des colonnes), `name`, `dtype` (type physique: `string`, `int`, `float`,
  `bool`, `date`…), `value_type` (`text | date | number | identifier | amount`, le même vocabulaire que les labels
  d'entités), `formats` (tableau de texte), `unit`, `description`, `role` (facultatif), `is_row_key` (bool).
- Unique `(version_id, name)` et `(version_id, position)`. Au plus une colonne `is_row_key` par version.
- **À la création d'une version**: on déduit `dtype` du fichier (Parquet: depuis son schéma; CSV: sur un échantillon).
  `value_type`, `formats`, `unit`, `description` restent vides jusqu'à ce qu'un maintainer les remplisse, **à la main
  ou en acceptant une proposition issue d'une tâche `column_schema`** (voir **2.5**).
- `dataset_versions.null_tokens` (tableau de texte, par défaut `['', 'null', 'NaN', 'n/a']`): ce qui compte comme
  « valeur absente ». Les données d'exemple mélangent `''` et `'n/a'`; sans règle commune, « manquante » n'a pas de
  sens. Les valeurs sont stockées **telles que dans le fichier** et interprétées à la lecture.

### 2.3 Adresser une ligne et une colonne

- **Ligne**: `(split, row_index)` comme pour le texte, **plus `row_key`** (texte, nullable) quand le dataset a une
  colonne `is_row_key`. Si une nouvelle version réordonne les lignes, `row_key` permet de retrouver la ligne; sans clé,
  on retombe sur `text_sha256` (hash de la ligne entière), comme dans le premier document.
- **Colonne**: par **nom** de colonne, jamais par position. Le frontend utilise un indice, qu'il doit convertir avant
  l'appel. On garde aussi `column_position` à titre indicatif (une colonne renommée dans une version ultérieure ne
  casse pas l'annotation, qui garde son nom d'origine).
- Une annotation d'une version précédente dont la ligne a disparu est marquée `stale`, comme pour le texte.

### 2.4 Tables des annotations

**`annotations`** (existe déjà, voir le premier document): on y ajoute

- `value NUMERIC(20, 6)` (nullable): la valeur d'une régression. `NUMERIC` et non `float`, pour garder un pas de 0,05
  ou une valeur décimale sans erreur d'arrondi. Contrainte: `value` renseignée seulement si la tâche est `regression`.
- `row_key` (texte, nullable).

Pour `row_label`, on réutilise `label_id` et `reason`: **aucune table nouvelle**. Pour `regression`, `value` et `reason`.

**`annotation_cells`** (`cell_review`): plusieurs cellules par ligne annotée.
- `id`, `annotation_id`, `column_name`, `column_position`, `issue_label_id`, `original_value` (copie de la cellule telle
  qu'elle était, pour relire sans le dataset), `corrected_value` (texte, nullable), `reason`.
- Unique `(annotation_id, column_name)`. Une cellule sans problème n'a pas de ligne.
- `corrected_value` est du **texte**: la bonne valeur peut ne pas être un nombre (`« Lyon »` au lieu de `« lyon »`).
  Le type réel vient de `dataset_columns`.

**`column_annotations`** (`column_schema`): **pas rattachée à une ligne**, donc pas dans `annotations`.
- `id`, `task_id`, `annotator`, `annotator_username`, `column_name`, `role_label_id`, `value_type`, `formats`
  (tableau), `unit`, `description`, `created_at`, `updated_at`.
- Unique `(task_id, annotator, column_name)`.
- Le frontend les range aujourd'hui à la « ligne 0 » du store. À la migration, c'est cette table, pas `row_index = 0`.

### 2.5 Du schéma annoté au schéma de référence

Une tâche `column_schema` **propose**, elle ne modifie pas le schéma du dataset toute seule:

1. Les annotateurs remplissent `column_annotations`.
2. Un maintainer ouvre une vue de synthèse (`GET /tasks/{id}/columns/summary`) qui montre, colonne par colonne, les
   propositions (rôle, type, formats, unité, description) et leurs désaccords.
3. Il accepte une proposition: `POST /tasks/{id}/columns/{name}/apply` écrit dans `dataset_columns` de la dernière
   version.

C'est la seule façon pour qu'une annotation modifie des métadonnées du dataset. Tout le reste reste une couche à part.

## 3. API (ajouts)

Les routes de tâche, de liste de lignes et d'annotation du premier document gardent leur forme. Ajouts:

**Schéma**
- `GET /datasets/{owner}/{name}/schema` : colonnes de la dernière version (`dataset_columns`).
- `PUT /datasets/{owner}/{name}/schema` : le maintainer édite types, formats, unités, descriptions, colonne clé.

**Lignes d'un dataset tabulaire**
- `GET /tasks/{id}/rows?offset=&limit=&filter=&sort=` renvoie
  `{ columns: [...], rows: [{ row_index, row_key, values: [...], annotation }], total }`.
  - `limit` ≤ 200. Le frontend charge **toutes** les lignes d'un échantillon aujourd'hui; avec 85 000 lignes, il faudra
    une grille virtualisée qui demande des fenêtres successives.
  - `filter`: `all | todo | done | flagged` (lignes où il y a au moins une cellule signalée, pour `cell_review`).
  - `sort`: par colonne et sens, pour retrouver une valeur aberrante (voir **7**).
  - `annotation` est **mon** annotation de la ligne (ou `null`), pas celle des autres.

**Annotation d'une ligne** : `PUT /tasks/{id}/rows/{split}/{row_index}/annotation`, idempotent. Corps selon la tâche:

```jsonc
// row_label
{ "label_id": "…", "reason": "…" }

// regression
{ "value": 7.5, "reason": "…" }

// cell_review
{ "cells": [
    { "column": "surface_m2", "issue_label_id": "…", "corrected_value": "54", "reason": "…" }
] }
```

- `cell_review`: le `PUT` **remplace** la liste des cellules signalées de cette ligne. Le service remplit
  `original_value` à partir de la ligne, jamais à partir du client.
- `regression`: refus (422) si `value` est hors de `[min, max]` de l'échelle courante; **pas** de refus si elle n'est pas
  un multiple exact de `step` (le champ numérique du frontend est libre), mais le service arrondit à 6 décimales.
- Une annotation vide (aucun label, aucune valeur, aucune cellule) est supprimée plutôt qu'enregistrée.

**Annotation d'une colonne**
- `GET /tasks/{id}/columns` : mes annotations de colonnes.
- `PUT /tasks/{id}/columns/{column_name}` : crée ou remplace la mienne (idempotent).

**Enregistrement automatique**: le frontend enregistre à chaque modification. Il enverra donc un `PUT` à chaque frappe
s'il n'est pas contenu. Règles côté client: **débattement d'environ 500 ms** par ligne ou colonne, et un seul `PUT` en
vol par ressource. Côté serveur, le `PUT` est idempotent et léger (pas de recalcul global dans la requête).

## 4. Validation des formats, côté serveur

La valeur corrigée d'une cellule (et la valeur normalisée d'une entité) est vérifiée contre les `formats` du schéma. Le
**langage de format est celui du frontend** (`annotation/format.ts`) et le serveur doit se comporter à l'identique:

- Dates: `YYYY`, `YY`, `MM`, `DD`, `HH`, `mm`, `ss`.
- Autres types: `D` chiffre, `A` lettre, `X` lettre ou chiffre, `+` derrière l'un d'eux = un ou plusieurs; le reste est littéral.
- Plusieurs formats: la valeur est acceptée si **l'un** d'eux correspond.

Un seul module, `app/services/formats.py`, avec des **vecteurs de test partagés** entre Python et TypeScript, pour
qu'ils ne divergent pas:

| Format | Type | Valeur | Attendu |
|---|---|---|---|
| `YYYY-MM-DD` | date | `2023-03-12` | accepté |
| `YYYY-MM-DD` | date | `12/03/2023` | refusé |
| `DDDDDDD` | identifier | `2301457` | accepté |
| `DDDDDDD` | identifier | `23014` | refusé |
| `D+.DD` | amount | `18000.00` | accepté |
| `D+.DD` | amount | `18000,00` | refusé |

Comportement: **un avertissement, pas une erreur**. L'API renvoie la valeur enregistrée et un champ `warnings`
(`[{ "field": "cells[0].corrected_value", "code": "format_mismatch", "formats": [...] }]`). Le frontend ne bloque pas
non plus.

## 5. Agrégation, statistiques et export

Plusieurs annotateurs travaillent sur les mêmes lignes. Rien n'est résolu au moment de l'annotation; tout se décide à
la lecture ou à l'export.

| Tâche | Résumé par ligne | Export (colonne ajoutée à la nouvelle config) |
|---|---|---|
| `row_label` | label majoritaire, répartition des votes | `label`, `label_agreement` (part de votes pour le gagnant) |
| `regression` | moyenne, médiane, écart-type, nombre de votes | `value` (moyenne ou médiane, au choix de l'export), `value_std`, `value_n` |
| `cell_review` | pour chaque cellule: problèmes signalés et corrections proposées | fichier de **corrections** `(row_key, colonne, valeur d'origine, valeur corrigée, problème)` |
| `column_schema` | propositions par colonne et désaccords | pas d'export de données: alimente `dataset_columns` (voir **2.5**) |

- **Régression**: l'accord entre annotateurs se mesure par l'écart-type par ligne dans un premier temps, puis par
  un coefficient (corrélation, ICC) plus tard. Les lignes avec un écart-type élevé sont proposées à la revue.
- **Export de `cell_review`**: deux sorties possibles, à ne pas confondre: le fichier de corrections (toujours), et une
  **version « nettoyée »** du dataset où les corrections acceptées sont appliquées (seulement sur demande d'un
  maintainer). La version nettoyée est une **nouvelle version**: les données d'origine ne sont jamais modifiées.
- **Cellule « manquante »**: elle reste une annotation. Remplacer un manquant par une valeur est une correction,
  traitée comme les autres, jamais une imputation automatique.
- Les statistiques de `GET /tasks/{id}/progress` ajoutent, pour la régression: histogramme des valeurs données,
  `min`, `max`, moyenne, et le nombre de valeurs `out_of_range` depuis un changement d'échelle.

## 6. Permissions

Mêmes règles que le premier document, avec une précision: **modifier l'échelle** d'une régression est réservé à la
même population que « modifier les labels » (créateur de la tâche, maintainer, admin). Appliquer une proposition de
schéma (`/columns/{name}/apply`) et publier une version nettoyée demandent le rôle **maintainer**, jamais seulement
annotateur.

## 7. Volumétrie et performance

- Un dataset tabulaire est lu **par fenêtre**: pour Parquet, par groupes de lignes (`pyarrow`), pour un CSV volumineux
  via un index d'offsets construit à la création de la version (ou DuckDB). Jamais de fichier chargé en entier par une
  requête.
- Les tris et filtres de `rows` s'exécutent sur le fichier (DuckDB lit Parquet et CSV directement). Pour
  `filter=flagged`/`done`/`todo`, on joint avec les annotations de l'utilisateur en base: prévoir
  l'index `annotations(task_id, annotator, row_index)`.
- `annotation_cells` peut grossir vite (jusqu'à plusieurs colonnes par ligne): index sur `(annotation_id)` et sur
  `(column_name, issue_label_id)` pour les statistiques par colonne.
- **Côté frontend**: la grille doit être **virtualisée** (une librairie de type `@tanstack/react-virtual`) avant de
  brancher des datasets réels. Le tableau actuel affiche toutes ses lignes.

## 8. Ce que le frontend mocke (et par quoi le remplacer)

| Fichier | Mock | Remplacé par |
|---|---|---|
| `mockData.ts` → `Dataset.schema` et `sample` | schéma et lignes de `house-prices` | `GET …/schema`, `GET /tasks/{id}/rows` |
| `store.ts` → `Answer.cells` | notes de cellules par **indice** de colonne | `annotation_cells`, par **nom** de colonne |
| `store.ts` → `Answer.columns` (rangé à la ligne 0) | notes de colonnes | `column_annotations` |
| `store.ts` → `Answer.value`, `AnnotationProject.scale` | valeur et échelle de la régression | `annotations.value`, `annotation_tasks.config` |
| `TabularWorkspace.tsx` | tout l'échantillon en mémoire, enregistrement immédiat | fenêtres de lignes + enregistrement débattu |
| `format.ts` | validation des formats | garder côté client, **dupliquer** côté serveur (**4**) |

Conversions à prévoir au branchement:
- **Indice de colonne → nom** (`d.columns[c]`), dans les deux sens.
- **Ligne 0 des colonnes → `column_annotations`**.
- **Échelle**: le frontend garde des chaînes dans ses champs (`ScaleDraft`) et envoie des nombres.
- Les identifiants de labels des tâches tabulaires viennent du serveur, comme pour le texte.

## 9. Ordre de construction

1. **Schéma d'un dataset tabulaire**: `dataset_columns`, déduction du `dtype`, `null_tokens`, `GET/PUT …/schema`.
   Sans cela, ni les formats attendus ni les colonnes n'existent côté serveur.
2. **Lecture par fenêtre**: `GET /tasks/{id}/rows` pour Parquet puis CSV, avec `limit`, `filter`, `sort`.
3. **`row_label`** (le plus simple, ne demande aucune table nouvelle) et **`regression`** (`annotations.value`,
   `config`, validation de l'échelle).
4. **`cell_review`**: `annotation_cells`, validation des formats avec avertissement.
5. **`column_schema`**: `column_annotations`, synthèse et `apply`.
6. **Agrégation et exports**: votes, moyenne et écart-type, fichier de corrections, version nettoyée.
7. **Plus tard**: mesure d'accord (coefficient), revue des désaccords, pré-annotation (un modèle propose une valeur
   ou un label; `annotations.source = 'model'`).

Chaque étape: migration Alembic, tests, mise à jour de `docs/data-model.*`.

## 10. Questions ouvertes

1. **Clé de ligne.** Impose-t-on une colonne identifiante par dataset tabulaire (`is_row_key`), ou accepte-t-on
   `row_index` seul et des annotations « fragiles » quand le fichier change?
2. **Valeurs absentes.** Qui définit `null_tokens`: le maintainer à la création, ou une détection automatique à valider?
3. **Régression.** Faut-il une valeur **par ligne et par annotateur** uniquement, ou aussi une **incertitude**
   (intervalle, niveau de confiance) à saisir? Faut-il plusieurs cibles (plusieurs échelles) sur une même ligne,
   ce qui revient à plusieurs tâches, ou à une tâche multi-valeurs?
4. **Corrections de cellules.** L'annotateur peut-il corriger **une autre colonne** que celle qu'il signale
   (par exemple signaler `surface_m2` et corriger `price_eur`)? Le frontend ne le permet pas aujourd'hui.
5. **Version nettoyée.** Qui peut la publier, et faut-il une revue obligatoire avant (deux annotateurs d'accord)?
6. **Données sensibles.** Un tableau contient souvent des données personnelles (noms, adresses). Faut-il un
   marquage des colonnes sensibles, qui masque leur valeur dans l'interface d'annotation ou limite l'export?
7. **Types de colonnes.** Pour les formats, le vocabulaire (`text`, `date`, `number`, `identifier`, `amount`) suffit-il
   (pas d'`email`, de `phone`, de code postal), ou ajoute-t-on des types prédéfinis avec leur format?
8. **Autres modalités.** Les tâches `regression` et `row_label` sont-elles génériques (une ligne = une image, un clip
   audio…) ou propres au texte et au tabulaire? À décider avant de figer `annotation_tasks.type`.

## Ce qui est en place (issue #81): le noyau de l'annotation de texte

Première tranche, classification de texte (les autres types de tâche sont connus du modèle de données mais refusés
par le service tant qu'ils ne sont pas faits). L'issue #83 y ajoute l'extraction d'entités (`ner`) et les
questions-réponses (`qa`), décrites en fin de section.

- **Tâches** : `GET/POST /api/datasets/{owner}/{name}/tasks`, `GET/PATCH/DELETE /api/tasks/{id}`. Une tâche suit
  le dataset (dernière version) ; `config.text_column` est vérifiée contre les colonnes de la dernière version.
  Création/modification : ceux qui peuvent éditer le dataset.
- **Labels** : `POST /api/tasks/{id}/labels`, `PATCH`/`DELETE …/{label_id}`. Renommer ne change pas l'id (les
  réponses suivent) ; supprimer est logique (`deleted_at`), la réponse garde son label, le nom redevient libre.
- **Réponses** : `PUT/DELETE /api/tasks/{id}/rows/{split}/{row}/annotation`. Une réponse par (tâche, split, ligne,
  annotateur), idempotente (upsert). Elle garde le numéro de version du dataset et le hash du texte vu. Brouillon
  sans label possible, réponse soumise avec label obligatoire. Rôles : propriétaire, admin, mainteneur et
  `annotator` répondent ; `reader` lit seulement. Tâche fermée : 409.
- **Lignes et avancement** : `GET /api/tasks/{id}/rows` (texte + ma réponse), `GET /api/tasks/{id}/progress`.
- Un dataset privé illisible pour la personne renvoie 404, comme ailleurs.

### Extraction d'entités et questions-réponses (issue #83)

- **Types** : `classification`, `ner`, `qa`. Une tâche `qa` n'a pas de labels. Seule `ner` accepte, par label, `kind`
  (`entity` ou `semantic`), `value_type`, `formats` et `examples` (même syntaxe de formats que le frontend).
- **Réponse** : `PUT …/annotation` prend `label_id` (classification), `spans` (ner) ou `pairs` (qa), jamais un autre
  champ que celui de la tâche. Un envoi remplace tout le contenu de la réponse précédente.
- **Passages en caractères**, fin exclue, vérifiés contre le texte de la ligne : le serveur copie lui-même le texte
  des passages, des réponses prises dans le texte et des sources. Les passages peuvent se recouvrir, et un même
  passage peut porter plusieurs labels (pas deux fois le même). Une réponse `ner` ou `qa` soumise ne peut pas être vide.
- **Valeurs normalisées** : une valeur qui ne suit pas les formats de son label est gardée telle qu'écrite et
  renvoyée dans `warnings` (avertissement, pas une erreur).
- **Avancement** : `by_label` compte, pour `ner`, les réponses qui ont au moins un passage de ce label.
- Le frontend travaille en indices de mots et convertit en caractères à la frontière (`passages.ts`).

### Tableaux : schéma, lignes par fenêtre, `row_label` et `regression` (issue #86)

- **Schéma** : `dataset_columns` (une ligne par colonne de la version) est remplie par le worker en même temps que
  `dataset_versions.columns`, et par la migration pour les versions déjà là. `GET/PUT /api/datasets/{owner}/{name}/schema`
  lit et édite la dernière version : seules les colonnes nommées changent (`value_type`, `formats`, `unit`,
  `description`, `role`, `is_row_key`), le nom et le `dtype` restent ceux des fichiers. Au plus une colonne clé.
  `dataset_versions.null_tokens` (par défaut `['', 'null', 'NaN', 'n/a']`) se change par le même `PUT`.
- **Tâches** : `row_label` (des labels, pas de colonne de texte) et `regression` (pas de labels, `scale` = `min`, `max`,
  `step`, `unit`, `min_label`, `max_label`, rangés à plat dans `config`). `PATCH` change l'échelle : les valeurs déjà
  données restent, même hors de la nouvelle échelle.
- **Réponses** : `row_label` réutilise `label_id` et `reason` ; `regression` écrit `annotations.value` (`NUMERIC(20, 6)`),
  refusée hors de `[min, max]` (422), arrondie à 6 décimales, sans exiger un multiple du pas. Si le dataset a une colonne
  clé, `annotations.row_key` garde la clé de la ligne ; l'empreinte `text_sha256` est celle de la ligne entière.
- **Lignes** : `GET /api/tasks/{id}/rows` renvoie, pour un tableau, `columns` et les `values` de chaque ligne, par
  fenêtres de 200 lignes au plus. `filter` (`all`, `todo`, `done`: mes réponses envoyées, un brouillon ne compte pas) et
  `sort` + `descending` (valeurs absentes en dernier, nombres avant texte). Sans tri, on lit seulement la fenêtre ;
  avec un tri, le split est lu en entier, donc refusé au-delà de 20 000 lignes (DuckDB viendra pour les gros fichiers).
- Le frontend remplace la grille simulée par `TableWorkspace` pour ces deux types ; `cell_review` et `column_schema`
  restent à faire.

### Revue de cellules et description des colonnes (issues #87 et #88)

- **`cell_review`** : les labels sont les types de problème. `PUT …/annotation` prend `cells` (`column`,
  `issue_label_id`, `corrected_value`, `reason`) et remplace les cellules signalées de la ligne ; une cellule sans
  problème n'a pas de ligne. Table `annotation_cells`, unique par `(annotation_id, column_name)`. Les colonnes sont
  trouvées par leur nom ; `original_value` est copiée de la ligne par le serveur, jamais lue du client. Une revue
  envoyée ne peut pas être vide (un brouillon le peut) : on retire sa réponse à la place.
- **Formats** : une valeur corrigée qui ne suit pas les `formats` de sa colonne dans `dataset_columns` est gardée telle
  qu'écrite et renvoyée dans `cell_warnings` (`code: format_mismatch`) ; un avertissement, jamais une erreur. Même
  syntaxe que le frontend (`value_formats.py`).
- **Lignes** : `filter=flagged` rend les lignes où j'ai signalé une cellule. L'avancement compte, par type de problème,
  les réponses qui ont au moins une cellule de ce type.
- **`column_schema`** : les labels sont les rôles. Aucune ligne à répondre (`GET …/rows` refuse) : `GET
  /api/tasks/{id}/columns` (les miennes), `PUT/DELETE …/columns/{column}` (ma description : rôle, type de valeur,
  formats, unité, description), table `column_annotations` unique par `(task_id, annotator, column_name)`. Le nombre de
  colonnes décrites tient lieu d'avancement.
- **Synthèse et application** (ceux qui éditent le dataset) : `GET …/columns/summary` donne, par colonne, le schéma
  actuel, chaque proposition et les champs où elles diffèrent (la même réponse de deux personnes n'est pas un
  désaccord) ; `POST …/columns/{column}/apply` (`{annotator}`) écrit la proposition choisie dans `dataset_columns` de la
  dernière version : le seul moyen pour une annotation de changer le schéma de référence.
- Frontend : `CellReviewDialog` (depuis la grille) et `ColumnsWorkspace`.


## Toutes les tâches, et où l'on en est (page « Annotations »)

`GET /api/tasks` liste les tâches d'annotation de **tous** les datasets que la personne voit (un dataset privé qu'elle ne voit pas ne montre jamais ses tâches, un admin voit tout). Chaque élément est la tâche telle que la donne `GET /api/datasets/{owner}/{name}/tasks`, avec `progress: { total, mine_submitted, annotators }`.

- Filtres: `q` (nom de la tâche ou adresse du dataset), `type`, `dataset` (`owner/name`), `mine` (les tâches que j'ai créées) et `status`.
- `status` est ce que la personne a fait: `closed` si la tâche l'est; sinon `todo` (rien de soumis), `done` (toutes les lignes soumises) ou `doing` entre les deux. La base tranche `closed` et `todo`; pour `doing` et `done`, seules les tâches où la personne a soumis quelque chose sont comptées contre leurs lignes (jamais les autres).
- Tri: `updated` (les dernières modifiées) ou `progress` (le moins de lignes soumises par moi d'abord, en nombre et non en pourcentage).
- Pagination comme ailleurs: `limit` (50 au plus), `offset`, `total`.

## Les notes d'un élément (issue #248)

Quatre types de tâche: `image_rating`, `audio_rating`, `video_rating`, `timeseries_rating`. Une personne donne **un nombre sur l'échelle de la tâche** à une image, un son, une vidéo ou une série entière (la qualité d'une voix, la netteté d'une image).

- **Création:** comme une régression, la tâche porte `scale` (`min`, `max`, `step`, `unit`, `min_label`, `max_label`), obligatoire; elle n'a pas de labels. `PATCH` change l'échelle, les notes déjà données restent. Les lignes sont les éléments du dataset (une image, un son, une vidéo ou une série par ligne), comme pour les autres tâches sur éléments.
- **Réponse:** `{ "value": 4 }`, dans l'échelle (refusée sinon), arrondie à six décimales; le champ est libre, pas seulement les multiples du pas. Une réponse soumise sans nombre est refusée. Rien d'autre (label, légende, paire) n'est accepté.
- **Proposition d'un modèle:** même charge `{ "value": 4 }`; le préannotateur déclare le type dans `task_types`. L'effort de correction est la distance sur l'échelle, divisée par sa largeur.
- **Accord entre annotateurs:** alpha de Krippendorff avec la distance entre deux nombres (et non un accord sur des labels).
- **Export:** `jsonl` (par défaut) ou `csv`, une ligne par élément noté: `split`, `row_index`, `path`, `value`, `annotator`, `reason`. Une réponse donnée à un élément qui a changé depuis n'est pas exportée.
- La migration `a3d9e7f16c28` ajoute les quatre types à la contrainte de `annotation_tasks.type`. Les modèles ne peuvent pas encore déclarer ces tâches: c'est #246.

## Texte vers texte (issue #240)

Un type de tâche, `text_to_text`: pour chaque ligne, la personne **écrit le texte que la ligne devrait donner** (traduction, résumé, réécriture, réponse à une consigne) ou corrige celui qu'un modèle a proposé.

- **Création:** `text_column` est la source (obligatoire, comme `qa`). Facultatifs: `reference_column` (une autre colonne, montrée à côté de la source pour comparer; ce n'est pas une réponse), `instruction` (1000 caractères au plus, montrée au-dessus de chaque ligne) et `max_answers` (de 1 à 5, 1 par défaut: combien de textes une ligne prend). Pas de labels. Ces trois champs sont refusés aux autres types. Ils sont rangés dans `config`. `PATCH` change `instruction`.
- **Lignes:** `GET /api/tasks/{id}/rows` donne la source dans `text` et, quand la tâche a une colonne de références, `reference`.
- **Réponse:** `{ "captions": ["...", "..."] }` — la liste de textes, comme pour une description d'image (c'est le même stockage, `annotation_captions`). Chaque texte est nettoyé, aucun n'est vide, 20 000 caractères au plus, `max_answers` au plus. Un brouillon peut être vide. Rien d'autre (label, nombre, passages, paires) n'est accepté. La première est la **cible**; les suivantes sont d'autres réponses acceptables.
- **Proposition d'un modèle:** même charge `{ "captions": [...] }`; le préannotateur déclare `text_to_text` dans `task_types`. L'effort de correction est la distance d'édition **sur les mots** (sur la longueur du texte le plus long), texte par texte dans l'ordre; un texte ajouté ou retiré compte 1.
- **Accord entre annotateurs:** `text_similarity`, une **similarité** de textes et non un accord sur des labels: pour deux personnes, 1 moins la distance d'édition sur les mots (sur le texte le plus long); quand une personne a écrit plusieurs textes, chacun est rapproché du plus proche de l'autre côté, dans les deux sens. La valeur de la tâche est la moyenne des lignes comparées. Le consensus d'une ligne est le texte le plus proche de tous les autres (`consensus.text`).
- **Export:** `jsonl` (par défaut) ou `csv`, une ligne par ligne répondue: `split`, `row_index`, `source`, `reference` (jsonl: seulement si la tâche a une colonne de références), `target`, `answers`, `annotator`, `reason`. Une réponse donnée à une source qui a changé depuis n'est pas exportée.
- **Hors périmètre:** noter les textes (BLEU, ROUGE, un modèle): plus tard, comme une évaluation.
- La migration `b4e0f8a27d39` ajoute le type à la contrainte de `annotation_tasks.type`. Les modèles ne peuvent pas encore le déclarer: c'est #246.

## Préférence (issue #244)

Un type de tâche, `preference`: pour chaque ligne, la personne voit une **consigne** et **deux réponses** (celles de deux modèles, par exemple) et dit **laquelle est la meilleure**, ou égalité. C'est la donnée des modèles de récompense et de l'optimisation de préférences (DPO).

- **Création:** `output_columns` (obligatoire): exactement deux colonnes différentes, qui portent les deux réponses, `A` puis `B`. Facultatifs: `prompt_column` (la consigne, une autre colonne), `criteria` (12 noms au plus, à cocher avec le choix: utile, exact, concis…) et `instruction` (1000 caractères au plus). Pas de `text_column` et pas de labels envoyés: la plateforme crée trois labels fixes, `A`, `B` et `tie`. Ces champs sont refusés aux autres types et rangés dans `config`. `PATCH` change `instruction`.
- **Lignes:** `GET /api/tasks/{id}/rows` donne la consigne dans `text`, les deux réponses dans `outputs` (dans l'ordre de la tâche) et `shown_first`: laquelle, `A` ou `B`, **est montrée en premier à cette personne**. L'ordre dépend de la ligne et de la personne (un hachage stable, donc le même d'une visite à l'autre) pour que la place ne décide pas du choix. L'écran montre les réponses sans dire de quelle colonne elles viennent.
- **Réponse:** `{ "label_id": "<A | B | tie>", "criteria": ["exact"] }` (et `reason`). Le label est obligatoire pour une réponse soumise; les critères sont ceux de la tâche, rangés dans son ordre. La réponse garde `shown_first`, pour pouvoir mesurer le biais de position.
- **Proposition d'un modèle:** `{ "label_id": ... }`; le préannotateur déclare `preference` dans `task_types` et reçoit chaque ligne entière (`columns` et `values`), comme pour un tableau. Dans le SDK: `task.prefer("A" | "B" | "tie", reason=...)` (exemple: `sdk/examples/judge_pairs.py`).
- **Accord entre annotateurs:** alpha de Krippendorff nominal sur `A`, `B` et `tie` (`A` et `B` sont des colonnes, pas des places: l'ordre montré ne compte pas).
- **Statistiques:** `GET /api/tasks/{id}/preferences` (ceux qui peuvent modifier le jeu): pour chaque colonne, victoires, égalités, défaites et taux de victoire (une égalité vaut une demi-victoire), la meilleure d'abord; `first_wins` et `second_wins` disent si la meilleure réponse était plutôt celle montrée en premier.
- **Export:** `jsonl` (par défaut): une ligne par préférence tranchée, `prompt`, `chosen`, `rejected`, `criteria`, `annotator`, `reason` (les égalités n'y sont pas, elles ne disent rien de plus); `csv`: toutes les réponses, avec `better` à `A`, `B` ou `tie`. Une réponse donnée à des réponses qui ont changé depuis n'est pas exportée.
- La migration `c5f1a9b38e40` ajoute le type à la contrainte de `annotation_tasks.type` et les colonnes `criteria` et `shown_first` à `annotations`.
