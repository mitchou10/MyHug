# Les modèles: tables

Le même découpage que les datasets (`datasets`, `dataset_members`, `dataset_versions`, `dataset_files`), pour que les deux
espaces se comportent pareil. Ce document décrit les **tables** (issue #14); les routes et le reste
viennent ensuite (voir l'épique #21).

Un modèle est **un artefact, une référence de code, ou les deux**. Les poids seuls peuvent suffire (une architecture
standard); sinon une version pointe vers le code qui les fait tourner (GitHub ou
GitLab). **La plateforme ne clone ni n'exécute jamais ce code**: elle garde un lien.

| Table | Contient |
|---|---|
| `models` | le modèle: adresse `owner/name` (unique), description, `tasks` et `inputs` (jamais changés après la création), bibliothèque, langues, licence, tags, visibilité, fiche (markdown), lien `code_url` (la maison du code, pour la page), nombre de paramètres, jeux d'entraînement (`owner/name`, dits par l'auteur), compteurs, `version` et `size_bytes` de la dernière version |
| `model_members` | les accès en plus du créateur: `reader` ou `maintainer` |
| `model_likes` | un « j'aime » par personne |
| `model_versions` | un instantané: numéro, état, référence de code |
| `model_files` | les fichiers d'une version (chemin, taille, empreinte, clé de stockage) |

## Ce qu'il faut savoir

- **Le propriétaire et les admins de la plateforme ne sont pas des membres**: ils se déduisent (créateur du modèle, ou
  `is_admin`), comme pour les datasets. Les rôles stockés sont donc `reader` et `maintainer` (il n'y a pas d'`annotator`:
  l'annotation est une affaire de dataset). Éditent: le propriétaire, les admins, les mainteneurs.
- **`tasks` et `inputs`** (les types de tâches d'annotation que le modèle sait faire, les types de données qu'il prend) sont
  des listes, comme dans le frontend. `inputs` est borné aux modalités des datasets par une contrainte; `tasks` ne l'est pas
  en base (la liste des tâches évolue): c'est l'API qui la validera. Ils ne changent plus après la création, ce que fera
  respecter le service.
- **Le code d'une version** est un lien validé par le service (https, hôtes autorisés), jamais lu depuis ici:
  `code_url`, `code_ref` (ce que l'auteur a écrit, tel quel), `code_ref_kind` (`commit`, `tag`, `branch`, `unknown`),
  `code_path`, `entrypoint`, et ce que le worker en tire (#27): `code_sha`, `code_state`, `code_error`.

| `code_state` | Veut dire |
|---|---|
| `none` | pas de code (et alors `code_url` est vide) |
| `unresolved` | un lien, pas encore regardé par le worker |
| `resolving` | le worker s'en occupe |
| `pinned` | résolu en un commit, `code_sha` (jamais changé ensuite: une version est un instantané) |
| `unverified` | introuvable ou privé: le lien est gardé tel qu'écrit |
| `failed` | la résolution a échoué (`code_error` dit pourquoi) |

Les règles sont **dans la base** (contraintes écrites à la main, que l'autogénération n'écrit pas): valeurs des états,
`code_state = 'none'` exactement quand `code_url` est vide, `code_sha` renseigné exactement quand l'état est `pinned`, un
commit fait 40 (SHA-1) ou 64 (SHA-256) caractères hexadécimaux en minuscules, compteurs positifs, numéro de version à partir
de 1.
- **Qu'une version ait au moins un artefact ou un lien de code** n'est pas une contrainte de la base (les fichiers sont dans
  une autre table): c'est le service qui crée la version qui le vérifie (#17).
- **Un fichier gardé d'une version à la suivante garde sa clé de stockage** (stocké une fois), comme pour les datasets. Le
  ramasse-miettes (section 6 quater de [backend-datasets.md](backend-datasets.md)) ne parcourt pas encore les clés des
  fichiers de modèles: il faudra les ajouter à ses références avant de les stocker (#17).
- Supprimer un modèle supprime en cascade ses membres, ses « j'aime », ses versions et leurs fichiers.
- Les index partiels pour le worker: versions en attente, et versions dont le code reste à résoudre.

## Les routes (issue #16)

Même découpage que les datasets: `routers/models.py` → `ModelService` / `ModelMemberService` → `ModelRepository`, les droits
dans `ModelAccess` (comme `DatasetAccess`). Les erreurs sont traduites dans `routers/errors.py`.

| Route | Rôle |
|---|---|
| `GET /api/models` | la liste (`Page`): filtres `q`, `owner`, `task`, `modality` (un des `inputs`), `library`, `language`, `license`, `tags` (tous), tri `downloads`, `likes` ou `updated` |
| `POST /api/models` | créer, dans son propre espace de noms |
| `GET / PATCH / DELETE /api/models/{owner}/{name}` | lire, modifier, supprimer |
| `PUT / DELETE …/like` | « j'aime » (le refaire ne change rien) |
| `GET …/members`, `PUT / DELETE …/members/{user_id}` | qui a accès en plus du créateur (`reader` ou `maintainer`) |

`tasks` et `inputs` se choisissent à la création et ne changent plus (`PATCH` refuse tout champ inconnu: `name`, `owner`,
`tasks`, `inputs` donnent 422). `code_url` et `parameters` peuvent être remis à `null`; les autres champs envoyés ne le
peuvent pas.

### Permissions

| Action | Qui |
|---|---|
| Lire un modèle public, l'aimer | tout utilisateur connecté |
| Lire un modèle privé, l'aimer | créateur, membres (`reader`, `maintainer`), admin |
| Créer un modèle | tout utilisateur connecté (dans son espace de noms) |
| Modifier, supprimer, gérer les membres | créateur, `maintainer`, admin |

Un modèle privé qu'on ne peut pas voir répond **404** à toutes les routes (jamais 403): impossible de savoir s'il existe. Un
lecteur d'un modèle qu'il voit reçoit **403** pour ce qu'il n'a pas le droit de faire. Les membres ne sont visibles que de
ceux qui peuvent éditer; ils sont désignés par leur `sub` (il n'y a pas de table des utilisateurs). Le créateur n'est jamais
membre (422).

- `code_url` doit être en `https` sur un hôte de `MODEL_CODE_HOSTS` (`github.com`, `gitlab.com` par défaut), sans identifiants
  dans l'adresse. Elle n'est jamais lue.

## Les versions et l'envoi des fichiers (issue #17)

### Où sont les fichiers

**Les poids sont dans notre stockage**, sous `models/{model_id}/files/{file_id}`: une clé par fichier envoyé, partagée
par les versions qui le gardent (un fichier qui ne change pas d'une version à la suivante est stocké **une fois**). Le reste
d'une version (numéro, message, fichiers, lien vers le code) est dans la base. Il n'y a pas d'autre système: MLflow a été
retiré (#196). `servable` n'est mis par rien pour l'instant.

### Routes

| Route | Rôle |
|---|---|
| `POST /api/models/{o}/{n}/uploads` | annonce les fichiers (`files`, `remove`, `message`, `code`): les parties partent directement vers le stockage |
| `GET /api/model-uploads/{id}` (`?parts=true`) | l'état, et ce qui est arrivé (pour reprendre) |
| `POST /api/model-uploads/{id}/parts` | adresses signées des parties |
| `POST /api/model-uploads/{id}/complete` | assemble et crée la version (rejouer rend la même version) |
| `DELETE /api/model-uploads/{id}` | abandonner |
| `POST /api/models/{o}/{n}/versions` | une version qui n'est qu'un lien vers le code (aucun envoi) |
| `GET …/versions`, `GET / DELETE …/versions/{number}` | historique, détail avec ses fichiers, suppression |
| `GET …/files`, `GET …/files/{path}` | les fichiers d'une version; le second redirige (302) vers une adresse signée et compte un téléchargement |

Seuls les éditeurs envoient et suppriment; tout lecteur du modèle liste et télécharge; un modèle privé est invisible (404).

### Ordre des appels

`complete`: les parties sont vérifiées (toutes là, bonne taille), assemblées, puis la version est écrite dans la base. Si la
base échoue, les objets assemblés sont supprimés, les parties non assemblées sont abandonnées et l'envoi est terminé
(`aborted`): il faut le refaire. Les numéros se suivent: une version à la fois par modèle (verrou sur la ligne du modèle).
Supprimer une version: la base, puis les objets que **aucune autre
version** ne garde. `model.version` et `size_bytes` suivent la dernière version restante.

### Le code d'une version

Une version est **des fichiers, un lien vers le code, ou les deux**; ni l'un ni l'autre: 422. Le code est écrit **sur la
version** et n'est pas hérité de la précédente. Règles (`services/code_reference.py`), vérifiées avant tout envoi: `https`
seulement, pas d'identifiants, hôte de `MODEL_CODE_HOSTS` (donc ni IP ni nom interne), port par défaut, chemin exactement
`/{owner}/{dépôt}` (pas de `..`, de requête ni de fragment), `ref` sans `..`, `path` et `entrypoint` relatifs. Un commit
(40 ou 64 caractères hexadécimaux) est reconnu; une branche et un tag ne se distinguent pas (`unknown`). L'adresse est gardée
**telle qu'écrite**, en état `unresolved`; le worker l'épinglera à un commit (#27), et ce commit ne change plus. **L'API ne
lit ni ne clone jamais** cette adresse.

### Pourquoi `model_uploads` et pas une généralisation de `dataset_uploads`

Même contrat, mais ce qui entoure l'envoi diffère (ici le lien vers le code, là le README et
la lecture des lignes): un service commun aurait une condition par cas dans chaque méthode. Le service est donc une copie
adaptée, et ce qui est vraiment commun est importé (`part_size_for`, `PlannedFile`, `clean_path` déplacé dans
`services/paths.py`). L'expiration des envois abandonnés passe par la même route interne que les datasets
(`POST /api/internal/dataset-uploads/expire` expire aussi ceux des modèles).

### Ramasse-miettes

Il connaît maintenant `models/`: une clé que pointe un `model_files`, ou un envoi de modèle encore ouvert, n'est pas du
déchet; un envoi en parties que possède un envoi ouvert de modèle n'est pas abandonné; l'échantillon de vérification inclut
les fichiers de modèles.

### Limites

`MODEL_FILE_MAX_BYTES` (50 Gio), `MODEL_VERSION_MAX_FILES` (500), les parties et la durée d'une session comme les datasets.

### La vérification des fichiers par le worker

Un fichier envoyé en parties n'a pas d'empreinte: la version est `pending` et `POST /api/internal/model-versions/{id}/…`
(`claim`, `result`, `failure`, `release`, `waiting`, même schéma que pour les datasets) laisse le worker la vérifier. La tâche
`models.process_version` (même file `datasets`) télécharge chaque fichier **sans le garder** (on ne lit rien dedans: un
poids peut faire des dizaines de Gio) et renvoie sa taille et son sha256. L'API:

- compare la taille à celle annoncée, et l'empreinte à celle que le navigateur avait annoncée: un écart met la version en
  `failed` avec **le fichier nommé** dans `error`, sans rien garder des empreintes écrites; une version `failed` ne se
  télécharge pas (409) et peut être revérifiée;
- écrit les empreintes, et si le même contenu est déjà dans le modèle sous une autre clé, fait pointer le fichier vers
  l'objet existant et supprime le doublon (**un contenu n'est stocké qu'une fois**);
- passe la version à `ready`.

Reprise: un worker mort est remplacé au bout de `PROCESSING_STALE_MINUTES`, le balayage (`datasets.process_waiting`) remet en
file les versions oubliées, trois essais au plus. Un fichier dont l'empreinte est connue n'est plus renvoyé
(`already_stored`), et une version dont tous les fichiers sont connus est `ready` d'emblée.

### Vérifié à la main

Un fichier de 300 Mio (5 parties de 64 Mio) contre le vrai compose (RustFS, worker): envoi en 7 s, version `ready`
après la vérification du worker, empreinte égale à celle calculée à l'envoi, téléchargement par adresse signée identique,
puis suppression du modèle (base et stockage).

## Épingler le code d'une version (issue #27)

### Les trois cas

| Cas | Ce que la version a | `code_state` |
|---|---|---|
| **Artefact seul** (une architecture standard) | des fichiers, pas de lien | `none` |
| **Artefact + code** (le cas courant d'un modèle qui a besoin de code) | des fichiers et un lien | `unresolved`, puis l'un des états ci-dessous |
| **Code seul** | un lien, pas de fichier à soi | idem; la version est `ready` d'emblée |

Le code est écrit **sur la version** (un état du code va avec un jeu de poids) et n'est pas hérité de la précédente. Une
version a au moins l'un des deux, sinon 422.

### Ce que veut dire « épinglé »

Une branche et un tag bougent; un commit non. L'auteur écrit ce qu'il veut (`ref`: un commit, un tag, une branche, ou rien =
la branche par défaut), la plateforme le garde **tel quel** et le worker cherche **le commit** vers lequel ça pointe:

| `code_state` | Veut dire |
|---|---|
| `unresolved` | pas encore regardé: la page dit « non épinglé » |
| `resolving` | un worker s'en occupe |
| `pinned` | le commit est dans `code_sha` (40 ou 64 caractères hexadécimaux, minuscules) et **ne change plus jamais**: un autre commit est une autre version. `tree_url` donne la page de l'arbre à ce commit (et au dossier `path`), construite par la plateforme |
| `unverified` | dépôt ou référence introuvable, ou dépôt privé: le lien reste tel qu'écrit, `code_error` dit pourquoi. **Ce n'est pas un échec de la version** |
| `failed` | l'hôte a répondu quelque chose d'inutilisable, ou le travail a été interrompu trop de fois (`code_error`) |

Un dépôt privé n'est jamais résolu et aucun identifiant n'est demandé ni gardé. Un dépôt peut disparaître ou être réécrit
après coup: le commit reste dans la fiche, le lien peut casser, et la page doit le dire plutôt que le cacher.

### Les règles de l'adresse

Vérifiées par l'API avant tout (`services/code_reference.py`) **et revérifiées par le worker** avant d'appeler quoi que ce
soit (`worker/code.py`): `https` seulement, pas d'identifiants, hôte de la liste (`MODEL_CODE_HOSTS` côté API, `CODE_HOSTS`
côté worker; une entrée `hôte:port` autorise ce port, sinon 443), donc ni IP, ni `localhost`, ni nom terminé par un point;
chemin `/{propriétaire}/{dépôt}` (GitHub), ou avec des groupes dans des groupes pour un GitLab (6 niveaux au plus); pas de
`..`, `//`, requête ni fragment; un segment ne commence pas par `-` (c'est le marqueur des pages de GitLab). `code_path` et
`entrypoint` sont relatifs, sans `..`.

### Ce que fait le worker

La tâche `models.resolve_code` (file `datasets`, 30 appels par minute et par worker) demande **seulement** le commit:
GitHub `GET api.github.com/repos/{o}/{r}/commits/{ref}`, GitLab `GET /api/v4/projects/{chemin}/repository/commits/{ref}`
(`HEAD` quand il n'y a pas de référence). Rien n'est cloné ni téléchargé. L'adresse appelée est **reconstruite** à partir
des parties vérifiées, jamais prise telle qu'elle a été envoyée.

| Réponse | Résultat |
|---|---|
| 200 | `pinned` (si la référence était un commit, la réponse doit être le même) |
| 404, 422, 401, 403 simple | `unverified` |
| 429, ou 403 avec limite atteinte | l'API reprend la main (`release`), nouvel essai après le délai que l'hôte donne, sinon un délai croissant (8 essais) |
| 5xx, réseau, nom introuvable | idem, délai croissant |
| autre, corps illisible, trop gros | `failed` avec la raison |

Protections contre le SSRF (l'adresse vient des utilisateurs): liste d'hôtes; **aucune redirection suivie** hors du même hôte
(même schéma, même port: un 302 vers `http://169.254.169.254` n'est jamais suivi); hôte qui se résout vers une adresse privée
(boucle locale, `169.254.x.x`, réseaux privés…) **refusé avant de se connecter**, sauf s'il est nommé dans
`CODE_PRIVATE_HOSTS` (un GitLab dans le réseau de l'entreprise); délai court (`CODE_TIMEOUT_SECONDS`); réponse limitée
(`CODE_MAX_ANSWER_BYTES`, par l'en-tête puis en lisant). Limite connue: le nom est résolu pour la vérification puis résolu
encore par la connexion; un attaquant qui contrôle le DNS d'un hôte de la liste pourrait changer la réponse entre les deux.
Les hôtes de la liste sont des services publics connus, et le worker n'a ni base de données ni clé du stockage: c'est
acceptable, mais à savoir si on ajoute un hôte qu'on ne contrôle pas.

Jetons: `CODE_TOKENS` (JSON, `{"github.com": "…"}`) relève la limite de débit des recherches publiques. Un jeton ne part que
vers son hôte (jamais vers la cible d'une redirection, qui est de toute façon refusée), et n'est écrit dans aucun journal ni
message d'erreur.

### Reprise

Le code d'une version a ses propres compteurs (`code_attempts`, `code_started_at`), distincts de ceux de la vérification des
fichiers: les deux travaux sont indépendants. Un worker mort est remplacé au bout de `PROCESSING_STALE_MINUTES`, le balayage
remet en file le code oublié (`GET /api/internal/model-code/waiting`), trois prises au plus. Le travail est mis en file par
nom (`models.resolve_code`) quand la version est enregistrée.

### Pas fait ici

La licence et la branche par défaut du dépôt, que l'issue mentionne comme « informatives », ne sont pas gardées: aucune colonne
ne les attend et rien ne s'en sert pour l'instant.

## Essayer un modèle: le serving (issue #18)

**La plateforme n'exécute jamais un modèle.** Elle garde où il est servi, et relaie. Un modèle n'est servi **que si
quelqu'un dit où**: sans serveur déclaré, il n'y a rien à essayer (`POST …/predict` répond 409). Deux sources:

| `kind` | C'est | Ce qu'on vérifie |
|---|---|---|
| `mlflow` | un serveur de modèle MLflow (`mlflow models serve`, ou un déploiement) | qu'il **répond** (`GET {url}/ping`) au moment de le déclarer: un serveur qui ne répond pas n'est pas enregistré (503). La requête est `POST {url}/invocations` avec `{"inputs": …}` et la réponse est ce qu'il y a dans `predictions` |
| `custom` | un service à soi | rien de sa réponse (on ne sait rien de son API), mais l'éditeur **décrit son API**: `path` (`/classify`), `input_field` (le champ du JSON envoyé: `{"text": …}`), `output_path` (où lire la sortie dans la réponse, `result.0.label`; vide = tout) |

L'éditeur dit aussi ce que le modèle prend (`input_kind`: une des modalités des datasets) et ce qu'il rend (`output_kind`:
`labels`, `boxes`, `text`, `values`, `json`), un alias (`production`, pour la page) et, si le service en veut un, un en-tête
d'authentification (`auth_header` + `auth_value`).

| Route | Qui |
|---|---|
| `PUT / GET / DELETE /api/models/{o}/{n}/endpoint` | les éditeurs (créateur, `maintainer`, admin). `GET` dit aussi si un serveur MLflow répond **maintenant** (`available`) |
| `POST /api/models/{o}/{n}/predict` | tout lecteur du modèle, `{"input": …}` → `{"output": …, "took_ms": …}` |
| `GET /api/models/{o}/{n}` | tout lecteur: `serving: {kind, input, output}` (ce qu'on peut essayer, jamais où), ou `null` |

### Ce que le relais ne donne jamais

L'adresse, l'alias, l'API décrite et le secret ne sont **dans aucune réponse à un lecteur** (testé), ni dans les listes. Le
secret (`auth_value`) n'est même **jamais relu**, par personne: les éditeurs voient `has_auth`; envoyer l'en-tête sans valeur
garde celle qui existe. Il est gardé tel quel en base (il n'y a pas de clé pour le chiffrer ici): qui lit la base le lit.
Ce que dit le serveur de lui-même (ses erreurs, ses en-têtes) n'est jamais transmis: un lecteur reçoit les mêmes phrases
quoi qu'il se soit passé.

| Code | Quand |
|---|---|
| 409 | le modèle n'a pas de serveur déclaré |
| 503 | le serveur ne répond pas, redirige (jamais suivi), refuse la plateforme (401/403), répond 404, 429 ou 5xx |
| 504 | le serveur a dépassé `SERVING_TIMEOUT_SECONDS` (30 s) |
| 502 | la réponse n'est pas du JSON, dépasse `SERVING_MAX_RESPONSE_BYTES` (5 Mio), ou n'a pas la sortie décrite |
| 422 | le modèle refuse l'entrée (400/415/422 du serveur), ou le corps n'est pas `{"input": …}` |
| 413 | l'entrée dépasse `SERVING_MAX_BODY_BYTES` (1 Mio): le corps est lu au fil de l'eau et refusé dès qu'il dépasse, jamais gardé en entier |
| 429 | plus de `SERVING_RATE_PER_MINUTE` essais (30) par personne et par minute, tous modèles confondus (compté dans Redis, donc commun à tous les processus; si Redis ne répond pas, l'essai passe) |

### Le SSRF

Le backend appelle ce que les éditeurs écrivent. La défense est une **liste d'origines** (`MODEL_SERVING_ORIGINS`, une liste
JSON d'origines `schéma://hôte[:port]`): seule une origine **exactement** listée est acceptée (ni autre port, ni autre
schéma, ni `hôte.evil`, ni identifiants, ni `..`, requête ou fragment dans l'adresse), à la déclaration **et à chaque appel**
(la liste peut changer). Liste vide: rien n'est servi. Les administrateurs choisissent donc ce qui est joignable, y compris un
serveur interne comme `http://mlflow-serving:5001`; un éditeur ne peut pas viser autre chose. Une redirection n'est jamais
suivie. L'en-tête d'authentification ne peut pas être `Host`, `Content-Length` ni ceux qui changeraient où va la requête.

### Servir un modèle

La plateforme n'exécute aucun modèle et n'en garde plus de registre: elle appelle un serveur que quelqu'un fait tourner.
Pour un serveur qui parle le protocole des modèles MLflow (`mlflow models serve`, ou tout service qui répond à `/ping` et
`/invocations`), il suffit d'**ajouter son origine à `MODEL_SERVING_ORIGINS`** (`["http://mlflow-serving:5001"]`) et de le
déclarer: `PUT …/endpoint` avec `kind: "mlflow"`. MLflow n'est pas installé avec la plateforme. Un tel serveur n'a pas de
login: il ne doit jamais être publié, seulement joignable par le backend.

## Le frontend des modèles (issue #20)

Les pages `/models` et `/models/:owner/:name` lisent l'API: plus aucune donnée en dur. Le code est dans
`frontend/src/features/models/` (`api/` pour les appels, `components/` et `pages/` pour l'écran).

- **Liste**: la recherche, le type de donnée, la tâche et le tri sont **ceux du serveur** (`q`, `modality`, `task`,
  `sort`); la liste se lit par pages de 12 (« Afficher N de plus »). La recherche part une fois la frappe posée.
- **Modèle privé qui n'est pas à soi**: l'API répond 404, la page dit « introuvable ». Elle ne dit jamais « interdit »
  (un 403 sur la lecture est traité de la même façon).
- **Détails des exécutions, des métriques et des paramètres**: pas disponibles pour le moment. Les personnes qui peuvent
  modifier le modèle voient un message qui le dit; les autres ne voient rien.
- **Version**: `pending`/`processing` s'affichent « vérification » (la liste se relit toutes les 3 s tant qu'une version
  attend un worker), `failed` donne la raison. La référence de code est un lien vers l'arbre exact
  (`tree_url`) **seulement une fois épinglée**; avant, un badge « non épinglé » ou « non vérifié » et la branche écrite en
  texte, jamais un lien qui ferait croire à une version fixe.
- **« Essayer »**: l'onglet n'existe que si l'API donne `serving`. Un texte part tel quel; pour les autres types
  de données l'entrée est un JSON écrit à la main (aucun fichier n'est envoyé d'ici). Chaque code d'erreur du relais (409,
  413, 422, 429, 502, 503, 504) a sa phrase.
- **Envoi d'une version** (`api/upload.ts`, `api/useUpload.ts`, `components/UploadDialog.tsx`): annoncer les fichiers, puis
  envoyer chaque partie **directement à son adresse signée** (3 à la fois, une nouvelle adresse à chaque essai, 3 essais
  par partie), puis `complete`. La progression se compte en octets arrivés. **Reprise**: l'identifiant de l'envoi est gardé
  dans le navigateur (`localStorage`, par modèle) tant qu'il est ouvert; après un rechargement, la boîte le retrouve
  (`GET /api/model-uploads/{id}?parts=true`), on **rechoisit les mêmes fichiers** (le navigateur ne garde pas leur contenu)
  et seules les parties absentes ou de mauvaise taille sont renvoyées. Un fichier d'une autre taille que celui annoncé est
  refusé avant tout envoi. « Annuler » arrête l'envoi et l'abandonne côté serveur. Une version peut n'être qu'un lien vers du
  code.
- **Stockage**: le navigateur parle au stockage, donc le bucket doit autoriser l'origine du frontend en CORS
  (`RUSTFS_CORS_ALLOWED_ORIGINS`, voir [backend-datasets.md](backend-datasets.md)).
- **Évaluations** (`api/evaluations.ts`, `components/EvaluationsSection.tsx`, `EvaluationDialog.tsx`): l'onglet lit
  `GET …/evaluations` et les métriques de `GET /api/metrics` (le frontend n'en garde plus la liste). Le tableau est par
  tâche; ses colonnes sont les métriques que l'un des résultats montre; chaque ligne dit l'**origine des prédictions**
  (« Prédictions envoyées », « Modèle appelé », « Modèle exécuté », avec l'explication en infobulle: la plateforme a
  calculé les métriques dans les trois cas), et une évaluation qui n'est pas finie dit son état (réception des
  prédictions, en attente d'un worker). Un lecteur voit
  « +N masquées »; ceux qui peuvent modifier le modèle ouvrent le résultat, voient toutes les métriques, cochent celles que
  les autres voient (`PUT …/shown`) et le suppriment (second clic). L'adresse d'un dataset qu'on ne peut pas lire n'est pas
  donnée: la cellule est vide. Plus de bouton « Lancer une évaluation »: mesurer, c'est #19.
- **Pas encore branché**: la pré-annotation affiche encore le nom des modèles du catalogue sans lien vers leur page (#67).
- Les types de l'API sont écrits à la main (`api/wire.ts`) à côté du client: le projet ne génère pas de types depuis OpenAPI.


## Le contrat d'une version (issue #197)

Une version dit **ce qu'elle prend, ce qu'elle donne et ce qui se règle**, dans une forme que la plateforme lit, au lieu
des seules étiquettes `inputs` et `tasks` du modèle. Tout est donné **à la création de la version** (`POST .../uploads`
ou `POST .../versions` pour une version qui n'est qu'un lien vers le code) et **figé avec elle**: il n'y a pas de route
pour le changer, un autre contrat est une autre version. Il se lit dans `GET .../versions/{n}`, l'unique endroit.

- **`input`**: des champs nommés, chacun avec un `kind` (`text`, `image`, `audio`, `video`, `table`, `number`,
  `series`), une `shape` facultative (`[null, 224, 224, 3]`), pour une `table` ses `columns` (nom, type de valeur) et une
  `note` libre.
- **`output`**: des champs de la même forme, et pour un modèle qui répond à une tâche, la `task` (une de la liste de la
  plateforme, pour pouvoir rapprocher une version d'une tâche sans deviner) et ses `labels` (les classes), ou sa `value`
  pour une régression. La tâche doit être une de celles que le modèle dit faire.
- **`params`**: ce qu'une personne peut régler en l'appelant (nom, type, défaut, bornes, description): le même petit
  schéma que les paramètres d'un préannotateur ou d'un entraîneur, vérifié par le même code. C'est un contrat.
- **`hyperparameters`**: ce avec quoi la version a été faite, des scalaires (100 au plus, 10 000 octets). C'est un
  enregistrement, pas un contrat.
- **`label`**: le nom que l'auteur lui donne (`1.2.0`, `rc1`), unique dans le modèle, jamais un nombre. Le numéro reste
  celui de la plateforme.

Refusé avant d'envoyer quoi que ce soit (422, 409 pour un label pris): un genre inconnu, une tâche inconnue (le message
donne la liste) ou que le modèle ne fait pas, des champs ou des classes qui se répètent, des colonnes sur autre chose
qu'une table, une dimension à 0, un paramètre hors de ses bornes. Une version faite par un entraînement (#158) reçoit
son contrat de la plateforme, d'après la tâche apprise, et ses hyperparamètres sont ceux que la personne a donnés.

La liste des modèles se filtre déjà par tâche et par genre de donnée (`task`, `input`).

## Les jeux de données d'une version (issue #198)

Une version dit sur quoi elle a été entraînée, sous forme de liens (table `model_version_datasets`).

- **À la création** (`trained_on` dans `ModelUploadIn` et `CodeVersionIn`): `[{dataset: "owner/name", version, split, task, rows, role}]`.
  La plateforme vérifie que le jeu et sa version existent et que l'auteur peut les lire; sinon `422`.
  Les rôles: `train`, `validation`, `pretrain`, `fine-tune`.
- **Ce qui est gardé**: `dataset_id` (mis à `NULL` si le jeu est supprimé), l'adresse `owner/name`, la version, le split,
  la tâche, les lignes, et un instantané `private`. Le lien survit donc au jeu.
- **Visibilité**: un lecteur du jeu voit le lien; les autres voient `dataset: null, private: true`. Un jeu supprimé reste
  nommé s'il était public quand il a été lié. Un admin voit tout.
- **Un entraînement** (#158) écrit ses liens lui-même (jeu, version du plan, lignes d'entraînement).
- **Côté jeu**: `GET /api/datasets/{owner}/{name}/models` liste les versions entraînées dessus, filtrées par ce que le lecteur peut voir.
- **Sur le modèle**: `trained_on` (liste de `owner/name`) est calculé depuis les versions, selon le lecteur.
  Rupture: `trained_on` n'est plus accepté à la création ni à la modification d'un modèle, et la colonne `models.trained_on` disparaît.
  La migration garde les anciennes valeurs comme liens sans version, sur la dernière version du modèle; un modèle sans version les perd.

## Les métriques déclarées et le titre d'une version (issue #199)

- `POST /api/models/{owner}/{name}/versions/{n}/evaluations` enregistre une évaluation faite ailleurs: la tâche, les
  métriques (`{id: valeur}`), et en option le jeu (adresse, version, split), le nombre d'items, une note, le matériel.
  Réservé à ceux qui peuvent éditer le modèle. Sa `source` est `declared`, son statut `done` d'emblée: aucun worker.
- **Validation**: la tâche doit être une de celles du modèle; les métriques doivent être celles de la tâche
  (`GET /api/metrics`) ou des métriques libres dont le nom commence par `x_`; sinon `422` avec la liste des bonnes.
  Les valeurs sont de vrais nombres finis (ni booléen, ni texte), 50 métriques au plus, 100 évaluations déclarées au plus par version.
  Un jeu qui n'est pas lisible est refusé comme un jeu qui n'existe pas. Un jeu supprimé laisse l'évaluation (l'adresse est du texte).
- **Une évaluation déclarée ne remplace jamais une évaluation calculée**: la `source` est dite partout (badge « Déclaré »),
  et une comparaison doit se faire sur les évaluations calculées (`predictions`, `endpoint`, `inference`).
- **Le titre (headline)**: `PUT …/versions/{n}/headline` `{evaluation, metric}` choisit une métrique d'une évaluation de la
  version (une seule par version; le choix précédent est remplacé), `DELETE` l'enlève. La métrique est ajoutée aux
  métriques montrées aux autres. La version la sert dans `headline: {evaluation, metric, value, task, source}`.
  Supprimer l'évaluation emporte le titre.
- Migration: `model_evaluations.headline`, index unique partiel par version, contrainte `source` élargie à `declared`.

## Publier une version en un appel (issue #200)

Le SDK fait en un appel ce qui prenait cinq étapes: `model.publish(files=…, version=…, input=…, output=…, params=…,
hyperparameters=…, trained_on=[Trained(…)], metrics=[Declared(…)])` (voir le README du SDK).

- Le SDK vérifie tout **avant d'envoyer quoi que ce soit** et dit tous les problèmes ensemble (`InvalidPublish.problems`):
  le contrat (mêmes règles que `ModelContract`), les hyperparamètres, les liens `trained_on`, les noms de métriques
  (`GET /api/metrics`), et l'existence des jeux et de leurs versions. `dry_run=True` s'arrête là.
- L'envoi des fichiers est celui des versions (en parties, repris si interrompu); le contrat, l'étiquette, les
  hyperparamètres et `trained_on` voyagent dans la même annonce que les fichiers (`POST …/uploads`, ou `POST …/versions`
  pour une version qui n'est que du code); les métriques sont ensuite enregistrées avec
  `POST …/versions/{n}/evaluations` (source `declared`).
- **Rejouer l'appel ne fait pas deux versions** quand une étiquette est donnée: la version qui porte l'étiquette est
  gardée, et seules les évaluations déclarées qui manquent sont ajoutées. Sans étiquette, un appel fini rejoué fait
  une nouvelle version (rien ne dit que c'est la même).
- Même corps en bloquant (`Model.publish`) et en asyncio (`AsyncModel.publish`). `Models.get_or_create` complète.
- Non fait ici: le trainer (#159) remet encore son résultat par son propre chemin.

## Les alias d'une version (issue #271)

Un alias est un nom qui pointe vers une version: `latest`, `production`, ou ce que choisit l'auteur. Un client appelle
`ada/mood@production`; déplacer l'alias ne déplace aucun client.

- `GET /api/models/{owner}/{name}/aliases` liste les alias (`latest` d'abord, `automatic: true`), `PUT …/aliases/{alias}`
  `{version}` fait pointer (la version se dit par son numéro ou par un autre alias), `DELETE` retire.
  `GET …/aliases/moves?alias=` donne l'historique: qui, quand, de quelle version à laquelle (`set` ou `removed`).
  Écriture réservée à ceux qui peuvent éditer le modèle; lecture à ceux qui peuvent le lire.
- **Règles**: un nom fait 1 à 50 caractères (minuscules, chiffres, `.` `_` `-`), ne commence pas par un séparateur et
  n'est pas un nombre. `latest` est la version au plus haut numéro, tenue par la plateforme: on ne la déplace ni ne la retire.
  Une version qui n'est pas `ready` ne peut pas être visée (409). Une version visée par un alias ne peut pas être supprimée:
  l'erreur (409) dit quels alias la visent. 50 alias au plus par modèle. Pointer un alias là où il est déjà ne change rien
  et n'écrit rien dans l'historique.
- **Où un alias est accepté, à la place d'un numéro**: `GET`/`DELETE` `…/versions/{ref}`, `…/files?version=`,
  `…/files/{path}?version=`, `…/evaluations?version=`, le champ `version` de la création d'une évaluation, et
  `…/versions/{ref}/evaluations` et `…/headline`. Un alias inconnu est un 404, comme un numéro inconnu.
  Pas encore: `predict` (qui prend toujours la dernière version), et la pré-annotation d'un run (`trained`).
- Un entraînement (#158) ne déplace jamais `production`: c'est une personne, après avoir lu le score.
- Tables `model_aliases` (un alias par nom et par modèle; supprimé avec sa version ou son modèle) et `model_alias_moves`
  (l'historique garde les numéros: il survit à la version).
- SDK: `model.version("production")`, `model.download(version="production")`, `model.aliases()`,
  `set_alias`, `delete_alias`, `alias_moves`. Front: les alias et leur historique en haut de l'onglet Versions.
- Reste pour le chantier (#270, #272): « la version utilisée est écrite sur l'appel » quand la file d'appels existera.

## La présence d'un modèle (issue #269)

Un modèle dit **qu'il est là** et quelles versions il sert. C'est le registre des entraîneurs (#156) et des
pré-annotateurs (#144) pour un troisième genre de programme: un **runtime** d'un modèle. La plateforme n'exécute rien:
un programme se déclare, envoie un signe de vie, et sera celui qui prend les appels (#270).

- `PUT /api/models/{owner}/{name}/runtimes/{runtime}` déclare un runtime: `versions` (des numéros de ce modèle, ou
  `latest`; chacune doit exister), `hardware` (le même que celui d'un entraîneur), `max_calls`, `max_input_bytes`,
  `code_version`. Le même appel deux fois ne change rien; un appel après un changement remplace ce qui était dit et
  ramène un runtime parti. Réservé à ceux qui peuvent éditer le modèle; un runtime est à celui qui l'a déclaré (un autre
  éditeur reçoit 403 pour le nom, 404 pour le signe de vie et le départ).
- `POST …/{runtime}/heartbeat` dit qu'il est toujours là (409 s'il est parti), `DELETE` dit qu'il part (sans effet la
  deuxième fois). Après quelques signes manqués il est hors ligne (`TRAINER_ONLINE_AFTER_SECONDS`, le même délai que les
  autres registres); un runtime parti reste listé, hors ligne. `GET …/runtimes?online=` les liste; ce qu'il fait tourner et
  ses limites ne sont montrés qu'à ceux qui éditent. `MODEL_RUNTIMES_MAX` (20) par modèle.
- **Le modèle** dit `online` (au moins un runtime est là) et `served_versions` (les numéros que les runtimes qui sont là
  servent: `latest` est résolu à chaque lecture, une version supprimée n'est plus servie). `GET /api/models?online=`
  filtre la liste.
- **Une version sans fichier**: `POST …/versions` avec `stands_on: "endpoint" | "served"`, sans `code`, et un `contract`
  (qui dit comment l'appeler). Elle ne garde aucun fichier de la version d'avant. Chaque version dit sur quoi elle repose:
  `weights` (des fichiers chez nous), `code` (un dépôt), `endpoint` ou `served`. Un runtime peut servir une version de
  n'importe lequel de ces genres.
- Ne change pas l'endpoint de #18. La préférence « un runtime en ligne d'abord, sinon l'endpoint » viendra avec la file
  d'appels (#270).
- Table `model_runtimes`; `model_versions.stands_on` (la migration met `code` aux versions qui n'ont qu'un dépôt).
- Front: un badge En ligne / Hors ligne sur la page du modèle (les versions servies en info-bulle), « servie » et le
  genre sans fichier sur les versions.

## Les appels à un modèle (issue #270)

Un appel à un modèle attend dans une **file**; un runtime (#269) le prend, le fait tourner et rend la réponse. La
plateforme n'exécute rien. Même mécanique que les pré-annotateurs: l'attente est une lecture répétée de la base.

- `POST /api/models/{owner}/{name}/predict` (la route de #18) va à un runtime en ligne qui sert la version demandée
  quand il y en a un. Le corps prend `input`, `params` (ce que la version laisse régler; les défauts complètent) et
  `version` (un numéro, un alias, `latest`; absent = la dernière). L'entrée et les paramètres sont vérifiés contre le
  contrat de la version (#197) **avant** la mise en file: un objet avec une valeur par champ d'entrée (un seul champ
  accepte la valeur seule), toutes les erreurs d'un coup (422), 413 si aucun runtime ne prend cette taille.
- `?wait=` (secondes, 0 à `MODEL_CALL_WAIT_MAX_SECONDS`; défaut `MODEL_CALL_WAIT_SECONDS`): on attend la réponse, sinon
  **202** avec l'appel, à relire sur `GET …/calls/{id}` (celui qui a demandé, ou un éditeur). `wait=0` donne toujours
  l'identifiant. Un appel qui a échoué donne 502 avec la raison.
- Aucun runtime en ligne pour cette version: **409** tout de suite («ce modèle n'est pas là»); s'il a un endpoint (#18),
  c'est lui qui répond comme avant. La file est bornée (`MODEL_CALL_QUEUE_MAX`, 429).
- Côté runtime: `POST …/runtimes/{runtime}/calls/claim` (tenu `MODEL_CALL_CLAIM_SECONDS` si la file est vide) donne
  jusqu'à `max_calls` appels sous un bail (`MODEL_CALL_LEASE_SECONDS`) que le signe de vie renouvelle;
  `…/calls/{id}/result` rend la sortie, `…/calls/{id}/fail` la raison de l'échec. La sortie est vérifiée contre le contrat:
  une sortie qui ne le suit pas fait échouer l'appel (422 pour le runtime) et n'est jamais donnée à l'appelant.
- Un bail expiré rend l'appel au prochain `claim`; après `MODEL_CALL_MAX_TRIES` essais il échoue avec une raison lisible;
  un appel qu'aucun runtime n'a pris en `MODEL_CALL_QUEUE_SECONDS` aussi.
- Table `model_calls`: une ligne par appel (version, runtime, état `queued|running|done|failed`, qui a demandé, quand,
  `took_ms` mesuré par la plateforme de l'appel à la réponse, `ran_ms` du dernier `claim` à la réponse). L'entrée et la
  sortie ne sont gardées que `MODEL_CALL_KEEP_SECONDS` après la fin, jamais écrites dans les journaux; la ligne reste.
  Le balayage (`/internal/expire-uploads`) fait aussi ce ménage.
- Les appels interactifs des pré-annotateurs ne changent pas.

### L'app (issue #273)

- **Présence**: un badge en ligne / hors ligne sur les cartes et la page d'un modèle **qui a un programme enregistré**
  (`has_runtimes`): un modèle sans programme n'affiche rien. Le filtre « En ligne » de la liste envoie `online=true`.
- **Les programmes** (page du modèle, onglet fiche): pour chacun, les versions qu'il sert, depuis quand il est là (ou quand
  on l'a vu pour la dernière fois), et, pour ceux qui peuvent éditer le modèle, le matériel déclaré, la version du code et le
  nombre d'appels pris (`calls` de `RuntimeOut`, compté sur `model_calls.runtime_id`: un appel repris après son bail n'est
  plus compté pour lui). Tout ce que le programme dit de lui est donné comme **déclaré**. L'interrupteur
  `allow_external_runtimes` est ici, avec l'avertissement que les entrées partent chez l'autre personne.
- **Les versions** disent sur quoi elles reposent (fichiers, dépôt, endpoint, servie seulement) et par quel programme en ligne
  elles sont servies.
- **Essayer**: un modèle servi par un programme est appelé par la file. Le formulaire vient du contrat de la version choisie
  (un champ par entrée, les réglages avec leurs défauts); l'appel affiche « en attente d'un programme », « un programme
  répond », puis la réponse avec la version qui l'a donnée et le temps mesuré (la page relit `GET …/calls/{id}` chaque
  seconde). Un modèle dont tous les programmes sont hors ligne le dit et ne met rien en file; sans contrat, la saisie reste un
  texte ou du JSON; un modèle qui n'a qu'un endpoint se comporte comme avant.

### La confiance, les limites (issue #274)

Un runtime reçoit les entrées de ceux qui appellent le modèle et fait tourner du code que la plateforme ne contrôle pas.

- **Un jeton `model`** n'atteint que `/api/models/{owner}/{name}/runtimes…` (enregistrer, signe de vie, `claim`, `result`,
  `fail`) et, **en lecture seulement**, `…/versions…` et `…/files…` pour télécharger les poids. Ni les appels, ni les
  datasets, ni les tâches, ni les jetons. Il agit comme son propriétaire: un runtime ne reçoit jamais que les appels de sa
  file. Limite connue: la lecture des versions et des fichiers vaut pour tous les modèles que le propriétaire peut lire (la
  portée est une règle de chemin, elle ne connaît pas le modèle servi).
- **Qui fait tourner**: un éditeur du modèle, ou n'importe qui qui peut le lire quand le modèle l'autorise
  (`allow_external_runtimes`, **faux par défaut**, changé par un éditeur avec `PATCH`): les entrées partent chez cette
  personne. Un modèle privé n'est jamais servi par quelqu'un qui ne le voit pas (404). Couper l'interrupteur refuse tout de
  suite `claim`, `result`, `fail` et le signe de vie de ces programmes (403); ils passent hors ligne après le délai habituel.
- **Qui appelle**: ceux qui lisent le modèle (privé: ceux qui y ont accès); un appel se relit par celui qui l'a fait et par
  les éditeurs. Les entrées ne sont jamais écrites dans les journaux et ne sont gardées que `MODEL_CALL_KEEP_SECONDS` après
  la fin.
- **Limites** (réglages, avec des défauts): taille de l'entrée (`SERVING_MAX_BODY_BYTES`) et de la réponse
  (`SERVING_MAX_RESPONSE_BYTES`), file (`MODEL_CALL_QUEUE_MAX`), runtimes par modèle (`MODEL_RUNTIMES_MAX`), appels à la fois
  par runtime (`max_calls`), bail et essais, et le débit: par personne toutes sources confondues (`SERVING_RATE_PER_MINUTE`),
  par personne et par modèle par jour (`MODEL_CALLS_PERSON_PER_DAY`), par modèle par minute et par jour
  (`MODEL_CALLS_PER_MINUTE`, `MODEL_CALLS_PER_DAY`). Au-delà: **429** avec `Retry-After` (une indication: 60 s pour une
  minute, 3600 s pour un jour, 5 s pour une file pleine).
- **Ce qu'un runtime dit de lui est déclaré**: ses versions, son matériel, la version de son code. La plateforme n'en
  vérifie rien; seul le temps entre l'appel et la réponse (`took_ms`) est mesuré par elle.
- Pas encore: l'interrupteur sur la page du modèle et l'avertissement « les entrées partent chez cette personne » (#273).

### Le SDK d'un runtime (issue #272)

`myhug.ModelRuntime` + `serve_model(runtime)` (`await aserve_model(runtime)` en asyncio) sont le contrat côté programme, comme
pour un pré-annotateur ou un entraîneur: `predict(version, inputs, params)` à écrire, `load(version, directory)` en option.

- `serve_model` enregistre (`PUT …/runtimes/{runtime}`, le nom est `runtime_name`, sinon la classe et la machine), envoie le
  signe de vie, fait `claim` en boucle (le serveur tient la question quelques secondes: pas d'attente de plus côté SDK quand
  la file est vide), lance `predict` pour chaque appel dans un fil à lui (`max_calls` à la fois; en asyncio, `predict` et
  `load` tournent dans des threads pour que le signe de vie continue), puis envoie `result` ou `fail` et part par `DELETE`.
- Les fichiers d'une version sont téléchargés (`Model.download`, repris, vérifiés) au premier appel qui la demande, si
  `load` est écrit; il est appelé une fois par version. Une réponse qui n'est pas du JSON fait échouer l'appel avec la raison.
- Une réponse refusée par la plateforme (422) compte `failed`; un appel repris après la fin de son bail (404) compte `lost`;
  un 409 (le runtime est parti) fait un nouvel enregistrement.
- `dry_run(version, inputs, contract=…)` appelle `predict` une fois sans serveur, sur un exemple de l'entrée du contrat si
  aucune n'est donnée, et vérifie la réponse avec les mêmes règles que `check_answer` du backend (`InvalidAnswer`, tous les
  problèmes d'un coup).
- Choix: un entraîneur ne sert pas son modèle (#162). Entraîner et servir sont deux programmes qui n'ont pas besoin des
  mêmes ressources: un modèle entraîné est servi par un `ModelRuntime` comme un autre. Le `load` d'un entraîneur ne nourrit
  que son pré-annotateur.

## Les évaluations (issues #49 et #74)

Une **évaluation** dit comment une version d'un modèle se comporte sur une partie d'un dataset, pour une de ses tâches.
Table `model_evaluations`; elle part avec sa version et son modèle (cascade), et reste lisible si le dataset est supprimé
(son adresse est gardée).

**La plateforme ne publie aucun chiffre qu'elle n'a pas calculé.** Une personne qui peut modifier le modèle le fait
tourner où elle veut et envoie ses **prédictions**; un worker (#19) calcule les métriques face à la vérité terrain du
dataset. Il n'existe aucune route qui prenne des valeurs: un corps qui en porte (`results`, `shown`, `status`, `source`)
n'est pas lu, et la base refuse ce qui n'a pas de sens (`done` sans résultat, une source inconnue, `uploading` sans envoi).

- **Les métriques sont définies à un seul endroit**, `app/metrics.py`, et listées par `GET /api/metrics` (connecté): pour
  chaque tâche, ses métriques (`id`, nom, `higher`: plus haut = mieux, `primary`: la principale) et celles montrées par
  défaut. Le frontend et le SDK la lisent: pas de liste en double. Un test vérifie que chaque tâche d'un modèle en a.
- **Les tâches mesurées** (`MEASURABLE`): celles dont la vérité est **une colonne** du dataset. S'y ajoutent `preference` (un
  juge de paires: la colonne cible vaut `A`, `B` ou `tie` et les prédictions aussi; on mesure s'il dit ce que les gens ont
  dit, comme une classification: exactitude, précision, rappel, F1 macro) et les notes (`image_rating`, `audio_rating`,
  `video_rating`, `timeseries_rating`: un nombre sur l'échelle, comme une régression). `text_to_text` (BLEU, ROUGE) et
  les autres ne sont **pas** calculées: une évaluation en est refusée, on ne peut que les **déclarer**.
  Le taux de victoire d'un modèle qui a *écrit* les réponses d'une paire n'est pas là: il demande de dire quelle colonne
  vient de quel modèle.
- Une évaluation garde **toutes** les métriques de sa tâche (`results`); `shown` est la liste de celles que son auteur
  montre aux autres. Un lecteur du modèle ne voit que celles-là (`hidden` dit combien manquent); ceux qui peuvent
  modifier le modèle voient tout.
- **`source`**: d'où viennent les prédictions. `predictions` (une personne les a envoyées), `endpoint` (la plateforme a
  appelé le modèle servi, #75), `inference` (elle l'a exécuté elle-même, #76). Dans les trois cas c'est elle qui calcule.
  Elle ne prouve donc pas que des prédictions envoyées viennent du modèle: quelqu'un qui lit les étiquettes d'un split
  pourrait envoyer les bonnes réponses. Le résultat qu'on ne peut pas tricher est celui où la plateforme a fait tourner le
  modèle, d'où l'étiquette d'origine, toujours affichée.
- **`status`**: `uploading` (les prédictions arrivent), `pending` (un worker doit calculer), `running`, `done`, `failed`
  (avec sa raison), `stopped`.

**Entraîné sur une annotation.** Un lien « entraîné sur » (`trained_on`) d'une version peut dire en plus `annotation`: le nom
de la tâche d'annotation du dataset dont les réponses ont servi (`Trained("ada/reviews", annotation="sentiment")` dans le SDK).
Elle doit exister dans ce dataset, et si `task` est donné il doit être de son type (sinon il en est tiré). Un modèle entraîné
par la plateforme (#entraînement) le dit lui-même. `GET /api/datasets/{owner}/{name}/models?annotation=…` ne garde que les
modèles entraînés sur cette annotation; la page d'une annotation les liste, et celle d'une version dit sur quelle annotation
elle a appris. Le lien suit la tâche (clé étrangère, `SET NULL` si elle est supprimée) mais son nom est gardé.

**Le parcours**
1. `POST …/evaluations` (qui peut modifier le modèle): la version, la tâche, le dataset (`owner/name`, qu'on peut lire),
   son split, la colonne cible, éventuellement une colonne clé (qui dit de quel élément parle une ligne; sinon c'est la
   position de la ligne dans le split), le format du fichier (`jsonl`, `csv`, `parquet`) et sa taille. Tout ce qui peut
   être faux est dit **avant** que rien ne soit stocké: version, tâche, dataset, version du dataset, split, colonnes.
   L'évaluation est créée `uploading`, avec un envoi en parties sous `evaluations/{id}/predictions.{format}`.
2. `GET …/{id}/upload?parts=true`, `POST …/{id}/upload/parts` (adresses signées), les parties vont **directement au
   stockage**, `POST …/{id}/upload/complete` assemble, vérifie la taille, passe à `pending` et met le job
   `models.evaluate` dans Redis (le worker qui le lit est #19). Rejouer `complete` ne change rien.
3. Les envois abandonnés sont rendus après `UPLOAD_SESSION_HOURS` (la route de balayage `dataset-uploads/expire` du
   worker), avec leurs parties; le ramasse-miettes connaît le préfixe `evaluations/`. `DELETE …/{id}` supprime
   l'évaluation et ce qu'elle gardait (les prédictions, ou les parties reçues).

| Route | Qui |
|---|---|
| `GET /api/models/{owner}/{name}/evaluations?task=&version=` | qui lit le modèle (une page, les plus récentes d'abord) |
| `GET …/evaluations/{id}` | idem |
| `POST …/evaluations`, `…/{id}/upload[/parts\|/complete]`, `PUT …/{id}/shown`, `DELETE …/{id}` | **qui peut modifier le modèle** (créateur, mainteneurs, admins) |

`EVALUATION_PREDICTIONS_MAX_BYTES` (2 Gio) borne le fichier, `EVALUATIONS_MAX_OPEN` (20) les évaluations d'un modèle qui
attendent ou tournent (409 au-delà).

**Le temps et le matériel** (`inference`, facultatif au départ): combien de temps le modèle a mis pour toutes les
prédictions (`seconds`) et sur quoi il a tourné (`hardware`: `device` `cpu`/`gpu`/`tpu`/`other`, le processeur et ses
cœurs, la mémoire, les cartes graphiques avec leur mémoire, le système, ce qui a fait tourner le modèle). Les valeurs sont
bornées et un champ inconnu est refusé. La réponse dit aussi `ms_per_item` (le temps d'un élément, dès que le worker a
compté les éléments) et surtout l'**origine**: `declared` pour des prédictions envoyées (ce que dit la personne, la
plateforme ne peut pas le vérifier) et `measured` quand c'est la plateforme qui a exécuté le modèle (#76, qui y ajoutera la
consommation d'énergie mesurée par CodeCarbon). Un lecteur le voit, comme le reste de l'évaluation.

**Le dataset**: son adresse n'est dite qu'à ceux qui peuvent le lire (les autres voient le reste de l'évaluation: split,
tâche, résultats choisis). Un dataset qu'on ne peut pas lire est refusé comme un dataset qui n'existe pas, pour qu'on ne
s'en serve pas pour savoir quels datasets privés existent. Un dataset supprimé laisse l'évaluation, et son adresse n'est
plus dite qu'à ceux qui peuvent modifier le modèle (les autres n'ont peut-être jamais eu le droit de le lire).

Une requête qui n'est pas valide répond `422` avec `type`, `loc` et `msg` de chaque problème, **sans la valeur envoyée**
(FastAPI la renvoyait; un `nan` ne se laisse pas écrire en JSON et faisait une erreur 500).

**Le calcul des métriques (issue #19)**

Le job `models.evaluate` est pris par le worker du service `worker/`, qui n'a ni base ni clé du stockage. Le parcours
est celui des versions: l'API **donne** l'évaluation à un seul worker (`claim`: elle passe `running`, la tentative est
comptée, un worker mort la perd après `PROCESSING_STALE_MINUTES`, trop de tentatives la font échouer), le worker lit et
calcule, l'API **écrit** (`result`) ou note l'échec (`failure`, à qui la faute: aux données) ou la remet en attente
(`release`, la faute n'est pas aux données: le stockage était tombé). Un balayage (`GET /api/internal/model-evaluations/waiting`,
lu avec les autres) remet en file ce que personne ne calcule. Le worker n'est pas plus cru qu'un client: l'API refuse une
métrique que la tâche n'a pas, une valeur qui n'est pas un nombre fini, et un résultat pour une évaluation qui n'est pas
la sienne.

- **Qui est mesuré**: ce qu'une colonne peut porter et que du Python pur calcule. `classification` (et `row_label`,
  `image|audio|video|timeseries_classification`), `regression`, `qa`. Les autres tâches (NER, détection, transcription...)
  sont **refusées au démarrage** avec une phrase: elles demandent plus qu'une colonne. Le worker peut porter plus de
  métriques (leurs bibliothèques iront dans un groupe de dépendances optionnel), mais il n'y en a pas encore.
- **Les définitions** (`worker/worker/metrics.py`, une valeur ne dépend que de ce fichier): classification, `accuracy`
  est la part de lignes dont le label est prédit; `precision`, `recall`, `f1` sont des moyennes **macro** (chaque classe
  compte autant) sur les labels de la vérité et des prédictions, une classe sans dénominateur valant 0 (comme
  scikit-learn avec `zero_division=0`); `1`, `1.0` et `"1"` sont le même label. Régression: `mae`, `rmse`, `r2` (absent
  si la vérité ne varie pas), `mape` (en %, sur les lignes dont la vérité n'est pas 0, absente s'il n'y en a pas). QA:
  `exact_match` et `f1` sur les mots après le nettoyage de SQuAD. L'`auc` n'est pas calculée (il faudrait des scores).
- **Joindre les prédictions et la vérité**: sans `key_column`, la ligne i des prédictions est l'élément i du split, dans
  l'ordre des fichiers du split (par chemin, comme l'aperçu). Avec une clé, les prédictions sont retrouvées par la valeur
  de cette colonne (tenues en mémoire, au plus `EVALUATION_MAX_KEYS`). Une ligne sans vérité (cellule vide) n'est pas
  comparée mais garde sa ligne. **Tout désaccord fait échouer l'évaluation avec une phrase qui dit où**: « Row 10 of test has
  no prediction: the file has only 10 lines », « The predictions have more lines than test has rows », « the item 2 has two
  predictions », « 1 predictions are about items that are not in test », « Row 3 of test: the prediction 'abc' is not a
  number ». Les fichiers sont lus au fil de l'eau sur disque, jamais en entier en mémoire.
- Au résultat, `items` est le nombre de lignes comparées, `shown` les deux premières métriques calculées, et `ms_per_item`
  de l'inférence devient calculable.

**Pas ici**: arrêter un calcul (il est borné et court; l'arrêt a un sens pour une exécution qui appelle un modèle, #75 et #76), l'appel du modèle déclaré (#75), l'exécution du modèle sur CPU avec
la consommation d'énergie (#76). Les pré-annotations: #67, après le backend d'annotation.
