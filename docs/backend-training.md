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

## 3. Le résultat: une version de modèle, notée par la plateforme (#158)

Un entraînement qui réussit donne **une nouvelle version d'un modèle** (`owner/name`), d'où elle vient, et un score que la
plateforme calcule. L'entraîneur n'envoie jamais de score.

| Route (entraîneur, sous bail) | Rôle |
|---|---|
| `POST /api/trainers/{o}/{n}/jobs/{id}/result/files` | Annonce les fichiers du modèle (201): même contrat que l'envoi d'une version (#17), parties et adresses signées. Le modèle est créé ici au premier résultat de son nom. |
| `POST …/result/parts` | Adresses signées pour envoyer des parties d'un fichier. |
| `POST …/result` | Termine: assemble la version, reçoit les prédictions sur les lignes tenues de côté, crée l'évaluation, le job passe `done`. |

- **Le modèle.** `model` au lancement (`TrainingIn.model`): un nom dans l'espace de la personne qui a lancé; par défaut
  `{jeu}-{tâche}`. Un modèle qui existe doit être modifiable par cette personne et faire ce type de tâche (422 au
  lancement sinon). Un modèle nouveau reçoit `tasks` (le type de la tâche), `inputs` (la modalité du jeu), la visibilité du
  jeu, et `trained_on` (`owner/name` du jeu, qui n'est plus seulement dit par l'auteur). Il est créé à l'annonce des
  fichiers: un entraînement qui n'aboutit pas laisse un modèle sans version.
- **Qui envoie.** L'entraîneur envoie **pour la personne qui a lancé**, qui doit encore pouvoir modifier le modèle; l'envoi
  passe par `ModelUploadService`, donc les mêmes contrôles que pour n'importe quelle version. Annoncer de nouveau abandonne
  la première annonce.
- **La provenance** (`ModelVersion.provenance`, `ModelUpload.provenance` la porte jusqu'à la version): le job, le jeu
  (`owner/name`) et sa version, la tâche, les lignes d'entraînement et tenues de côté, le tirage et la graine, les
  hyperparamètres, l'entraîneur et sa version. Sous `declared`: ce que **dit** l'entraîneur (durée, matériel, énergie
  mesurée par exemple avec CodeCarbon, ses métriques de suivi), que la plateforme ne peut pas voir. Le job garde les mêmes
  valeurs dans `result`.
- **Le score.** L'entraîneur envoie une prédiction par ligne du fichier `held_out` (`key` = `split:row_index`, et le label ou
  le nombre). La plateforme refuse (422, rien n'est créé, l'entraîneur corrige et renvoie) une ligne sans prédiction, en
  trop, en double, un label qui n'est pas de la tâche ou un nombre non fini. Elle crée alors une **évaluation** de la version
  (`source = predictions`, `training_job` renseigné, durée et matériel déclarés comme pour toute évaluation) et le worker
  calcule les métriques, les mêmes que pour toute évaluation (`app/metrics.py`).
- **La vérité figée.** Au lancement, les réponses des lignes tenues de côté sont écrites dans `training/{job}/truth.jsonl`
  (`key`, `answer`): ce fichier n'est donné à personne, seul le worker le lit. Une correction faite ensuite ne change donc
  pas un ancien score. Il est supprimé quand l'évaluation est finie (réussie ou non), ou tout de suite si le job n'aboutit
  pas. L'évaluation sait comparer à ce fichier au lieu d'une colonne d'un jeu (`truth_key`).
- **Un job `done`** renvoie `version` (le numéro) et `evaluation` (l'id). Le bail reste porté par le job `done`: un
  entraîneur qui n'a pas reçu la réponse peut renvoyer le résultat et obtient le même. Un job échoué garde sa raison et
  son dernier avancement. Il n'y a pas de suppression de job; supprimer plus tard un job ne supprimerait pas sa version.

Ce qui n'est pas encore fait est réuni dans [les limites](#limites).

## 4. Écrire un entraîneur (#159)

Le SDK (`sdk/myhug/trainer.py`, `atrainer.py`, `_trainer.py`) ne donne que le contrat: `Trainer` (ce qu'il déclare, et
`train(job)`), `serve_trainer` / `aserve_trainer` (inscription, battements pendant l'entraînement, `claim`, téléchargement
des lignes par les adresses signées, envoi des fichiers par `result/files` et `result/parts`, puis `result`, départ sur
signal). `job.train` et `job.validation` relisent leur fichier ligne à ligne; `job.report` appelle `progress` et lève
`Stopped` quand une personne a arrêté le job; un job qui lève échoue avec la raison. La durée, le matériel et l'énergie
(CodeCarbon si présent) sont lus et envoyés comme déclarés. `dry_run` essaie `train` sur quelques lignes en mémoire et
vérifie la forme du résultat. Un lien vers le code (`Artifact.code`) passe par `result/files`.

## 5. Suivre un entraînement dans l'app (#160)

Le bouton « Entraîner un modèle » est sur la carte d'une tâche, à côté de la pré-annotation. La fenêtre liste les
entraîneurs de ce type de tâche (version, matériel, en ligne ou non, jobs en parallèle); un entraîneur hors ligne est
montré mais ne se choisit pas. Sans entraîneur en ligne, elle renvoie vers le SDK. Les hyperparamètres déclarés
deviennent un formulaire, puis les nombres du plan (lignes d'entraînement, lignes écartées, étiquettes trop rares) sont
montrés **avant** le lancement; un problème du plan désactive le lancement.

Pour le suivi, le job porte trois champs de plus:

- `progress` (0 à 1, envoyé par `job.report(progress=...)`): sert à la barre et au temps restant, calculé dans l'app
  depuis `started_at`.
- `history`: un point `{at, step, metrics}` par rapport qui contient des métriques, borné par `TRAINING_MAX_HISTORY`
  (200). C'est la courbe (`loss` si elle existe, sinon la métrique la plus rapportée).
- `trainer_online`: pour un job ouvert, faux quand l'entraîneur a quitté ou ne bat plus; l'app l'écrit sur le job.

Les métriques, la durée, le matériel et l'énergie sont marqués « déclarés par l'entraîneur ». À la fin, le job mène à la
version et à son évaluation (calculée par la plateforme sur les lignes écartées) via `/models/{modèle}?tab=versions` et
`?tab=eval`. La page du modèle montre la provenance de la version (job, jeu et version, hyperparamètres, matériel).

## 6. Confiance, données et limites (#161)

Un entraîneur reçoit les réponses des personnes et fait tourner du code que la plateforme ne contrôle pas.

- **Qui peut lire.** Le jeu a un interrupteur à lui, `allow_external_trainers` (refusé par défaut; celui des préannotateurs
  ne le remplace pas, un entraîneur prend les réponses). Les lignes vont toujours à un entraîneur de la personne qui
  possède le jeu. À celui d'une autre personne, seulement si l'interrupteur est mis, et si le jeu est **privé** seulement
  à un entraîneur de la personne qui lance. Le lancement refuse en disant pourquoi (403); la fenêtre de l'app le dit et
  montre l'interrupteur. L'interrupteur est relu à la prise du job: s'il est retiré entre-temps, le job échoue avant
  qu'on donne quoi que ce soit.
- **Un jeton `trainer`** n'atteint que `/api/trainers` (inscription, battement, prise, avancement, résultat), pour son
  propriétaire; pas les tâches, jeux, modèles, ni la liste des entraîneurs d'un jeu (`?dataset=`). Il ne reçoit que les
  données du job qui lui est donné.
- **Ce que sont les données.** Seulement les lignes avec une réponse, par des adresses signées pour la durée du bail (et
  `TRAINING_DATA_URL_GRACE_SECONDS` après), jamais écrites dans un journal. Les lignes écartées sont remises sans réponse;
  leur vérité reste dans la plateforme (`truth.jsonl`, jamais signé).
- **Les limites** (réglages, avec leur valeur par défaut): lignes par job `TRAINING_MAX_ROWS` (100 000), octets des fichiers
  `TRAINING_MAX_BYTES` (500 Mio, refus 422), durée `TRAINING_MAX_RUNNING_SECONDS` (24 h), jobs par jour par tâche
  `TRAINING_MAX_JOBS_PER_DAY` (10) et par personne `TRAINING_MAX_JOBS_PER_PERSON_PER_DAY` (20), les deux avec un 429,
  jobs à la fois par entraîneur (`max_jobs`, au plus `TRAINER_MAX_JOBS`), avancement `TRAINING_MAX_PROGRESS_BYTES` et
  journal `TRAINING_MAX_LOG_LINES` lignes de `TRAINING_MAX_LOG_LINE`, et le modèle est borné comme toute version.
- **Qui a entraîné sur quoi.** La version dit le jeu et sa version (provenance). Rendre **public** un modèle dont une
  version vient d'un jeu aujourd'hui privé est refusé (409) tant que la requête ne porte pas
  `confirm_private_training: true`; le message nomme le jeu.

## 7. Fermer la boucle (#162)

Un modèle entraîné propose des réponses pour les lignes que personne n'a encore répondues, et ses versions se comparent.

- **Préannoter avec une version.** `POST /api/tasks/{id}/preannotations` accepte, avec `preannotator`, un champ
  `trained: {model, version}` (un modèle que la personne peut lire, une version qui existe). Le run est alors compté dans
  les statistiques de #84 sous ce **modèle** et cette **version**, pas sous le nom du programme, et le préannotateur reçoit
  `_model: {name, version}` dans les paramètres du run. Les lignes sont celles sans réponse (`unannotated`); une personne
  décide, rien ne compte avant.
- **Le programme qui a entraîné sert le modèle.** Dans le SDK, un `Trainer` qui écrit `load(directory)` s'inscrit aussi
  comme préannotateur **sous le même nom**; quand un run lui est donné pour une version, il télécharge ses fichiers, appelle
  `load` une fois (une version reste chargée) et répond avec la fonction rendue (`predict(task, items)`, comme un
  préannotateur). Dans la fenêtre d'entraînement, le bouton « Préannoter le reste avec ce modèle » est actif quand ce
  préannotateur est là, et la ligne dessous donne ce que les personnes ont décidé de ses propositions (gardées, corrigées,
  rejetées), à côté du lien vers son évaluation sur les lignes écartées.
- **Réentraîner.** Au lancement, `retrain_after` (nombre de lignes) demande à l'app de proposer un nouvel entraînement une
  fois autant de lignes répondues depuis: le job `done` porte `new_answers`. Le bouton « Entraîner à nouveau » lance avec
  les mêmes réglages et `holdout: {same_as: <job>}`: les **mêmes lignes écartées** (gardées dans le plan du job,
  `held_rows`), de sorte que les deux scores se comparent. Refusé (problème du plan) si le jeu a changé de version depuis,
  car ces lignes ne seraient plus les mêmes, ou si le job n'est pas de cette tâche.

## Limites

Ce que l'épique #163 ne fait pas (encore). Chaque point dit ce qui se passe à la place.

**Ce qui est noté**
- **NER et questions-réponses ne sont pas notées.** Elles s'apprennent (les lignes sont remises avec leur réponse), mais
  leur vérité n'est pas une colonne et le worker ne sait pas la comparer. Le job se termine avec une version et **sans
  évaluation**; l'entraîneur n'envoie pas de prédictions (le SDK n'en demande pas). Seules la classification, `row_label`
  et la régression sont notées.
- **Le consensus (#96) n'est pas utilisé.** Pour chaque ligne, c'est la **première** réponse donnée pour de bon qui sert,
  à l'entraînement comme de vérité. Une ligne sur laquelle des personnes divergent n'est donc pas arbitrée.
- **La vérité est figée au lancement, pas après.** Une correction faite ensuite ne change ni ce qui est appris ni le
  score; il faut relancer un entraînement pour en tenir compte. Le fichier de vérité est supprimé une fois le score
  calculé: on garde le score, pas la vérité qui l'a produit.

**Les données**
- **Fichiers faits pendant la requête de lancement.** La lecture des lignes et l'écriture des fichiers se font dans le
  `POST`, d'où la limite `TRAINING_MAX_ROWS` (100 000 lignes par défaut) et un lancement lent sur un gros jeu. Sortir cette
  préparation de la requête (par le worker) est à faire.
- **Seul `jsonl`.** Pas de `parquet` pour les fichiers remis à l'entraîneur ni pour ses prédictions.
- **Types de tâche acceptés**: classification, `row_label`, régression, NER, questions-réponses. Les autres (images,
  sons, vidéos, séries, cellules…) sont refusés au lancement.
- **Les prédictions tiennent en une requête** (`TRAINING_MAX_PREDICTIONS_BYTES`, 20 Mio par défaut; au-delà 413), pas en
  plusieurs parties comme les fichiers du modèle.

**Le résultat**
- **Un modèle sans version.** Il est créé quand l'entraîneur annonce ses fichiers; un entraînement qui n'aboutit pas
  laisse un modèle vide, que la personne peut supprimer.
- **Pas de suppression de job.** Il n'y a pas de route pour supprimer un job; la version qu'il a faite est de toute façon
  indépendante de lui.
- **L'envoi du modèle ne reprend pas.** Si l'envoi des parties échoue, le SDK fait échouer le job; rien n'est repris
  là où il s'était arrêté, contrairement à l'envoi d'une version par le client des modèles.
- **Le score est calculé après coup.** Le job est `done` dès que la version existe; l'évaluation passe de `pending` à `done`
  quand le worker l'a calculée (ou `failed`, avec la raison).

**La boucle** (#162)
- **Le SDK asynchrone ne sert un modèle que pour un entraîneur qui écrit `load`**, comme le synchrone; `load` s'exécute
  dans un fil, pas dans la boucle asyncio. Un seul modèle reste chargé à la fois.
- **Les lignes écartées gardées sont celles qui ont encore une réponse**: si une réponse a disparu, la ligne n'est plus
  écartée ni apprise. La vérité est relue au lancement: une correction entre les deux entraînements joue sur les deux scores.
- **Les propositions ne sont pas notées sur les lignes écartées**: l'évaluation (plateforme) et les décisions des personnes
  sont deux chiffres côte à côte, pas un seul score.

**La confiance** (#161)
- **Ce que dit l'entraîneur n'est pas vérifié**: durée, matériel, énergie, métriques de suivi, version. Ils sont affichés
  comme **déclarés**, jamais comme mesurés.
- **Les colonnes d'un tableau**: pour un jeu de tableaux, toutes les colonnes de la ligne sont remises (la tâche ne dit
  pas encore lesquelles elle utilise).
- **Un jeton `trainer` n'est lié à aucun entraîneur en particulier**: il atteint les routes de tous les entraîneurs de son
  propriétaire, pas ceux des autres.
- **La confirmation pour rendre public** n'est que dans l'API (`confirm_private_training`): l'app n'a pas encore d'écran
  pour changer la visibilité d'un modèle.
- **Les limites sont des réglages du serveur**, pas par jeu ni par personne.

**Le SDK**
- **Un entraîneur fait ses jobs un par un** dans `serve_trainer`, même si `max_jobs` est plus grand: l'entraînement est
  du code synchrone qui occupe le fil. Plusieurs jobs en parallèle demandent plusieurs processus.
- **Pas de reprise après un plantage**: le bail finit, le job retourne dans la file (`TRAINING_MAX_TRIES` essais) et
  recommence depuis le début.
- **Les tests du SDK tournent contre une fausse plateforme**, pas un serveur réel.
