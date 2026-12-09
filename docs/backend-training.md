# Backend de l'entraînement

Complète [backend-preannotation.md](backend-preannotation.md): mêmes conventions (couches, `Actor`, UUID, Alembic, pas
de table `users`). Un **entraîneur** (*trainer*) est un programme (un script, un worker, un job sur une machine GPU ou
dans un cluster) qui entraîne des modèles. La plateforme n'entraîne rien elle-même: l'entraîneur **vient chercher** les
travaux (pull, jamais push), si bien que rien n'a besoin d'atteindre une machine derrière un pare-feu.

Cette page décrit ce qui existe; elle grandit avec l'épique #163.

## 1. Le registre des entraîneurs (#156)

Un entraîneur **s'enregistre lui-même** et dit ce qu'il sait entraîner, comme un préannotateur.

| Route | Rôle |
|---|---|
| `PUT /api/trainers/{owner}/{name}` | S'enregistrer. Deux fois le même appel ne change rien; après un changement, remplace ce qui était dit et fait revenir un entraîneur parti. |
| `POST /api/trainers/{owner}/{name}/heartbeat` | Dire qu'il est encore là (toutes les 30 s environ). 409 s'il est parti. |
| `DELETE /api/trainers/{owner}/{name}` | Partir (le refaire ne change rien). Il reste listé, hors ligne. |
| `GET /api/trainers/{owner}/{name}` | Un des siens. |
| `GET /api/trainers?task_type=&dataset=&online=` | Les siens; avec `dataset` (un jeu que la personne peut modifier), aussi ceux que d'autres partagent et qui lisent ses données. |

Ce qu'il dit de lui: `version`, `description`, les types de tâche (`task_types`, contrôlés contre ceux que la plateforme
connaît: un type inconnu est refusé avec la liste des types connus), les modalités et langues, le **matériel**
(`hardware`: `cpu` ou `gpu`, mémoire, nombre et mémoire des cartes; la plateforme ne peut pas le vérifier), le nombre de
travaux à la fois (`max_jobs`), le plus grand jeu accepté en lignes (`max_rows`) et les **hyperparamètres** qu'il accepte
(`params`: le même petit schéma que les paramètres d'un préannotateur).

- **`online` n'est pas stocké**: il se déduit du dernier battement (`TRAINER_ONLINE_AFTER_SECONDS`, 90 s). Un entraîneur
  hors ligne reste listé.
- **Privé à son propriétaire** par défaut; `shared` le met à la disposition de ceux qui peuvent modifier le jeu.
- Une personne a au plus `TRAINERS_MAX` entraîneurs.
- Il se connecte avec un jeton d'accès de son propriétaire (portée `write`). Une portée réservée aux entraîneurs viendra
  avec la confiance et les limites (#161).

### Une table ou deux

**Deux tables** (`preannotators`, `trainers`) sur une base commune (`services/registry.py`: le nom, le schéma des
paramètres, la règle « en ligne »), pas une seule table avec un `kind`:

- Ce qu'un entraîneur dit (matériel, travaux à la fois, lignes) et ce que dit un préannotateur (lot, interactif) ont peu
  en commun; une table unique aurait la moitié de ses colonnes vides pour chaque ligne.
- Chacun s'enregistre, se liste et part indépendamment: partir comme entraîneur ne doit pas rendre un programme hors
  ligne comme préannotateur.
- Les exécutions et appels interactifs de la pré-annotation ont des clés vers `preannotators`; les migrer n'apporte rien.

Un programme qui fait les deux s'enregistre sous le **même nom** dans les deux listes; le SDK le fait en un appel
(#159). Une seule règle de présence, un seul code de contrôle des paramètres.

## 2. La file des entraînements (#157)

Une personne qui peut modifier le jeu de données **lance** un entraînement sur les réponses d'une tâche et choisit un
entraîneur; l'entraîneur vient prendre le travail (pull). La plateforme n'entraîne rien.

| Route | Rôle |
|---|---|
| `POST /api/tasks/{id}/trainings/plan` | Compte, avant de commencer: lignes d'entraînement, lignes tenues de côté, exemples par label, et `problems` (pourquoi ce serait refusé). |
| `POST /api/tasks/{id}/trainings` | Lance (201). 409 si un entraînement de la tâche attend ou tourne, 422 s'il n'y a pas assez à apprendre ou si l'entraîneur ne convient pas, 429 après trop de lancements dans la journée. |
| `GET /api/tasks/{id}/trainings`, `GET /api/trainings/{id}` | Les entraînements d'une tâche, et un entraînement avec son avancement. |
| `POST /api/trainings/{id}/stop` | Arrêter (refaire ne change rien). |
| `POST /api/trainers/{owner}/{name}/claim` | L'entraîneur prend le plus ancien travail qui l'attend, sous un **bail**. |
| `POST …/heartbeat` | Renouvelle le bail des travaux en cours, et répond `stop`: les travaux qu'une personne a arrêtés. |
| `POST …/jobs/{id}/progress`, `POST …/jobs/{id}/fail` | Dire où il en est; dire qu'il n'a pas pu. |

- **Les données comptées.** Les réponses données pour de bon (pas des brouillons) à la version courante du jeu, **une par
  ligne** (la première donnée). Le consensus (#96) n'est pas encore utilisé. Le job garde le numéro de version et une
  empreinte des réponses comptées.
- **Ce qui est tenu de côté.** Un split (`test` par défaut s'il existe) ou une fraction des lignes répondues tirée avec une
  graine (un cinquième par défaut). Ces lignes ne sont jamais entraînées; **leurs réponses ne sortent jamais**: la
  plateforme calculera le score elle-même (#158).
- **Refus.** Trop peu de lignes (`TRAINING_MIN_TRAIN_ROWS`, `TRAINING_MIN_HELD_OUT_ROWS`), un label avec moins de
  `TRAINING_MIN_LABEL_EXAMPLES` exemples (classification), trop de lignes (`TRAINING_MAX_ROWS` ou `max_rows` de
  l'entraîneur), un entraîneur d'une autre personne quand le jeu n'autorise pas d'envoyer ses lignes dehors (le même
  réglage que pour les préannotateurs).
- **Le bail.** `queued` → `running` à la prise. Le bail dure `TRAINING_LEASE_SECONDS` et chaque battement le renouvelle. Sans
  nouvelle, le travail retourne dans la file (`TRAINING_MAX_TRIES` essais), puis échoue avec la raison. Un entraînement qui
  dépasse `TRAINING_MAX_RUNNING_SECONDS` échoue; un travail qui attend un entraîneur parti depuis
  `TRAINING_ABANDON_AFTER_SECONDS` aussi. Le balayage est celui de `/api/internal/dataset-uploads/expire`.
- **Ce que dit l'entraîneur.** Une étape, des métriques (nombres finis, `TRAINING_MAX_METRICS`) et quelques lignes de log
  (les `TRAINING_MAX_LOG_LINES` dernières). Ce sont des chiffres **déclarés par l'entraîneur**, jamais des résultats de la
  plateforme. Au-delà de `TRAINING_MAX_PROGRESS_BYTES`: 413.
- **L'arrêt.** Un travail en attente s'arrête tout de suite. Pour un travail en cours, l'entraîneur l'apprend au battement
  suivant (`stop`) ou à son prochain `progress` (`stop: true`), qui lui retire le bail: il s'arrête proprement.

- **Les données remises à l'entraîneur.** Deux fichiers `jsonl` faits **au lancement**, à partir des réponses comptées (ce
  qui est appris est donc ce qui a été annoncé, même si une réponse change ensuite), dans le stockage sous
  `training/{job}/`: `train` (une ligne par ligne du jeu: `split`, `row_index`, son entrée et sa `answer`) et `held_out`
  (les entrées seulement: **aucune réponse**). L'entrée est `text`, ou `columns` et `values` pour un tableau. La réponse a
  la forme de la tâche: `{"label"}` (classification, `row_label`), `{"value"}` (régression), `{"entities": [{start, end,
  label, text}]}` (NER), `{"pairs": [{question, answer, start, end}]}` (questions-réponses). Les autres types de tâche
  sont refusés au lancement. Le claim donne, pour ce bail seulement, une **adresse signée** par fichier (valable
  `TRAINING_LEASE_SECONDS` + `TRAINING_DATA_URL_GRACE_SECONDS`). Les fichiers sont supprimés quand le job s'arrête, échoue
  ou se termine; le balayage retire ceux qu'un plantage aurait laissés.

**Pas encore là**: la fin d'un travail avec un modèle et son score calculé par la plateforme (#158), le format `parquet`
(seul `jsonl` pour l'instant), et la préparation des fichiers hors de la requête de lancement (elle se fait pendant le
`POST`, d'où la limite `TRAINING_MAX_ROWS`, 100 000 lignes par défaut).
