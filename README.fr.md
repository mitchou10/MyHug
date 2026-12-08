# MyHug

**Des datasets, des modèles et de l'annotation sur une plateforme que vous hébergez.** Partagez et versionnez des
données, gardez des modèles avec les preuves de leur comportement, et annotez avec l'aide de modèles, depuis une
application web ou depuis Python.

[English](README.md) · [SDK](sdk/README.md) · [Documentation](docs/README.md)

## Ce que fait MyHug

- **Datasets.** Des datasets versionnés de textes, tableaux, images, sons, vidéos et séries temporelles. Envois de gros
  fichiers qui reprennent après une coupure, copie Parquet pour des aperçus rapides, une fiche (README) par dataset,
  public ou privé, avec des rôles pour qui peut lire et qui peut modifier.
- **Modèles.** Versions et artefacts gardés dans [MLflow](https://mlflow.org), le code d'une version épinglé à un commit,
  un modèle qu'on peut essayer depuis sa page, et des **évaluations** : la plateforme calcule elle-même les métriques à
  partir des prédictions envoyées et de la vérité terrain d'un dataset, et dit d'où viennent les chiffres de temps et de
  matériel.
- **Annotation.** Des tâches sur du texte (classification, entités, questions et réponses), des tableaux (étiquette de
  ligne, régression, revue de cellules, schéma de colonnes), des images (étiquettes, légendes, boîtes, polygones, points
  clés), des sons, vidéos et séries (segments, transcription, suivi d'objets). Plusieurs annotateurs par ligne, **accord**
  entre eux, revue des désaccords, consensus, et exports (CSV, JSON, RTTM, WebVTT, SRT, MOT).
- **Préannotation.** Un modèle propose une réponse pour une ligne et une personne la garde, la corrige ou la rejette.
  N'importe qui peut écrire un **préannotateur** avec le SDK : un programme qui s'enregistre, dit ce qu'il sait faire et
  prend le travail que la plateforme distribue, si bien que rien n'a à atteindre sa machine. Les statistiques disent
  quelle version d'un modèle croire.
- **Un SDK Python** pour tout cela, bloquant et asyncio, avec des jetons d'accès qui agissent comme vous et jamais comme
  un administrateur.

Trois règles valent partout :

1. **La plateforme ne publie aucun chiffre qu'elle n'a pas calculé.** Ce qu'un programme dit de lui-même est montré, et
   marqué comme déclaré.
2. **Une proposition n'est jamais une réponse.** Rien ne compte avant qu'une personne décide, et seul le serveur dit si
   une proposition a été gardée ou corrigée.
3. **Les données ne sortent que là où leur propriétaire le permet.** Un préannotateur reçoit les lignes des runs lancés
   pour lui, sous bail, et les lignes d'un dataset ne vont au programme de quelqu'un d'autre que si le dataset le dit.

## Démarrage rapide

Il faut Docker avec Compose.

```bash
docker compose up --build
```

| Quoi | Où |
|---|---|
| L'application | http://localhost:5173 |
| L'API et sa documentation | http://localhost:8000/api/docs |
| Connexion (Keycloak) | http://localhost:8080 — utilisateur `dev`, mot de passe `dev` |
| Console du stockage d'objets | http://localhost:9001 |
| MLflow (cette machine seulement) | http://localhost:5000 |

Ouvrez l'application et connectez-vous avec `dev` / `dev`. Pour travailler sur le backend sans connexion, lancez-le avec
`AUTH_MODE=full-access` (un administrateur fixe : développement et tests seulement).

## Depuis Python

```bash
uv pip install ./sdk          # pas publié sur PyPI : installé depuis le dépôt
```

Créez un jeton d'accès sur la page *Jetons d'accès* de l'application, puis :

```python
from myhug import Client

with Client("http://localhost:8000", token="mh_...") as client:  # ou MYHUG_URL et MYHUG_TOKEN
    for dataset in client.datasets.list(q="sentiment"):
        print(dataset.owner, dataset.name, dataset.rows)
```

Un préannotateur, c'est une classe et un appel à `serve` :

```python
from myhug import Failed, Preannotator, serve


class Mood(Preannotator):
    name = "ada/mood"                      # propriétaire/nom
    task_types = ("classification",)

    def predict(self, task, items):
        return [
            task.label("pos" if "good" in item.text else "neg", confidence=0.9) if item.text else Failed("vide")
            for item in items
        ]


serve(Mood())                              # s'enregistre, prend des lots, envoie les résultats, part sur un signal
```

Ensuite, dans l'espace d'annotation d'une tâche, choisissez-le dans le dialogue de préannotation. Le README du SDK donne
tout le contrat et des exemples qui tournent dans [`sdk/examples`](sdk/examples) (en anglais).

## Comment c'est fait

```
backend/    FastAPI, asynchrone (SQLAlchemy 2, asyncpg), migrations Alembic, uv
frontend/   React, Vite, TanStack Query, Tailwind, shadcn/ui, i18next (anglais et français)
worker/     Celery : lit les fichiers des datasets, les convertit, calcule les métriques des évaluations
sdk/        le client Python, ses modèles générés depuis openapi.json
helm/       un chart Helm : backend, frontend, worker, PostgreSQL, Redis, RustFS, MLflow
docker/     realm et thème Keycloak, image MLflow
docs/       comment fonctionne chaque partie
```

PostgreSQL garde les enregistrements, RustFS (S3) les fichiers, Redis les jobs, MLflow les artefacts des modèles,
Keycloak les connexions. Le backend est le seul à décider : le worker n'a ni base de données ni clé de stockage.

## Documentation

| | |
|---|---|
| [docs/README.md](docs/README.md) | L'index de la documentation |
| [docs/getting-started.md](docs/getting-started.md) | L'organisation du dépôt, le lancement en local (en anglais) |
| [docs/backend.md](docs/backend.md) | Le backend : configuration, base de données, tests, schéma OpenAPI (en anglais) |
| [docs/frontend.md](docs/frontend.md) | Le frontend : structure, routage, traductions (en anglais) |
| [docs/authentication.md](docs/authentication.md) | Connexion et jetons d'accès (en anglais) |
| [docs/worker.md](docs/worker.md) | Le worker (en anglais) |
| [docs/mlflow.md](docs/mlflow.md) | Comment MLflow est utilisé |
| [docs/releases.md](docs/releases.md) | Commits, versions, images (en anglais) |
| [docs/backend-datasets.md](docs/backend-datasets.md) | Datasets, versions, envois |
| [docs/backend-models.md](docs/backend-models.md) | Modèles, versions, essai, évaluations |
| [docs/backend-tabular-annotation.md](docs/backend-tabular-annotation.md) | Annotation de textes et de tableaux |
| [docs/backend-timed-media.md](docs/backend-timed-media.md) | Sons, vidéos, séries, accord, suivi |
| [docs/backend-preannotation.md](docs/backend-preannotation.md) | Propositions, préannotateurs, la file, la confiance |
| [sdk/README.md](sdk/README.md) | Le SDK Python (en anglais) |
| [helm/README.md](helm/README.md) | Le chart et ses valeurs |

## Contribuer

Les conventions des issues, des commits et des pull requests sont dans [CONTRIBUTING.fr.md](CONTRIBUTING.fr.md). Pour lancer les tests :

```bash
cd backend && uv sync && uv run pytest     # il faut la base de test : docker compose -f docker-compose.test.yaml up -d --wait
cd frontend && pnpm install && pnpm test
cd sdk && uv sync && uv run pytest
```

Les commits suivent les [Conventional Commits](https://www.conventionalcommits.org/lang/fr/) ; release-please ouvre les
pull requests de version et les changelogs. Le changement d'une route régénère `openapi.json`, les types du frontend et
les modèles du SDK (la CI échoue pour chacun qui est périmé). Ouvrez une pull request : un seul contrôle, `gate`, dit si
elle peut être fusionnée.

## Licence

[Apache License 2.0](LICENSE).
