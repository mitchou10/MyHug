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
