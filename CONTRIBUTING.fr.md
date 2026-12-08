# Contribuer

Merci de votre aide. Cette page dit comment un changement va d'une idée à une pull request fusionnée : comment écrire
l'issue, la branche, les commits et la pull request, et ce qu'il faut lancer avant de pousser. [In English](CONTRIBUTING.md).

Les modèles d'issue et de pull request de GitHub répètent ce qui compte, pour que vous le rencontriez là où vous écrivez.

## Le chemin d'un changement

1. **Une issue** dit ce qu'on veut et pourquoi (voir plus bas). Un petit correctif peut aller directement en pull request.
2. **Une branche** depuis un `main` à jour, nommée `type/nom-court` : `feat/preannotation-queue`, `fix/image-os-updates`,
   `docs/readme`. Une branche pour un changement.
3. **Des commits** qui suivent les Conventional Commits (plus bas).
4. **Une pull request** vers `main`, avec un titre qui suit les mêmes règles, et `Closes #N` dans sa description.
5. **Les contrôles** tournent sur la pull request : un seul, `gate`, dit si tout est passé. On fusionne quand il l'est.
   Les fusions sont des **squash merges** : le titre de la pull request devient le commit sur `main`.

## Les commits

Chaque commit, et le titre de chaque pull request, est vérifié par la CI :

```
type(portée): ce qui change, au présent, en minuscules, sans point final

Un corps si le pourquoi n'est pas évident : ce qui n'allait pas, ce qu'on fait à la place, ce qu'on ne fait pas.
Des lignes de 100 caractères au plus.

Closes #123
```

- **Types** : `feat`, `fix`, `docs`, `style`, `refactor`, `perf`, `test`, `build`, `ci`, `chore`, `revert`.
- **Portée** (facultative, entre parenthèses) : la partie qui change, comme `annotation`, `preannotation`, `models`,
  `datasets`, `sdk`, `frontend`, `worker`, `docker`, `helm`. Plusieurs parties, ou tout le dépôt : pas de portée.
- **La première ligne** fait 100 caractères au plus, commence par une minuscule et n'a pas de point final. Le corps et le
  pied viennent après une ligne vide, chaque ligne de 100 caractères au plus (visez 90).
- **`Closes #N`** va dans le corps ou le pied, un par issue, pour que la fusion ferme l'issue.
- **Un changement incompatible** s'écrit `feat!:` ou porte un pied `BREAKING CHANGE:`.
- Ne modifiez ni les `CHANGELOG.md` ni les numéros de version : release-please les écrit à partir des commits. `feat` et
  `fix` (et `perf`, `refactor`, `build`, `revert`) figurent dans le changelog ; `docs`, `style`, `test`, `ci` et `chore`
  non, et ne montent pas une version à eux seuls.
- Un commit figure dans le changelog de chaque service dont il touche le dossier (`backend/`, `frontend/`, `worker/`), et
  toujours dans le global.

## Les issues

- **Le titre** s'écrit comme un commit : `feat(sdk): the interface to write a preannotator and run it`. Un bogue est
  `fix(portée): …`. Une **épopée**, un travail découpé en plusieurs issues, est `epic(portée): …` et les liste.
- **Le corps** a ces sections, dans cet ordre, et omet celles qui ne s'appliquent pas :

  | Section | Dit |
  |---|---|
  | `## What` | Ce qu'on veut, en une courte liste de choses qui existeront. Routes, tables, écrans, commandes : soyez concret |
  | `## Why` | Pour une épopée, ou quand la raison n'est pas évidente : le problème et qui l'a |
  | `## Depends on` | Les issues ou pull requests qui doivent passer avant (`#139`) |
  | `## Out of scope` ou `## Not here` | Ce qui est laissé de côté exprès, et où ça ira |
  | `## Done when` | Pour une épopée : à quoi on voit que c'est fini |

- Écrivez issues, commits, pull requests et code en **anglais**. Le produit a ses textes en anglais et en français
  (`frontend/src/i18n/locales`) : un nouveau texte va dans les deux. Les documents de la plateforme dans `docs/` qui sont
  en français restent en français.
- Une issue est un changement relisable d'un coup. Quand ce n'est pas possible, faites une épopée.

## Les pull requests

- Titre : comme un commit. Description : `Closes #N`, puis `## What`, `## Not here` (ce que l'issue demandait et qu'on a
  laissé, avec la raison) et `## Tests` (ce que vous avez lancé, avec les chiffres). Le modèle les contient.
- Un seul changement. Dites ce que vous n'avez **pas** fait.
- Ne commitez pas de secrets : clés, jetons, fichiers `.env` (gitleaks analyse chaque pull request).
- Un changement de l'API ou des modèles de la base vient avec ce qui en découle (plus bas).

## Avant de pousser

Lancez ce que lance la CI, pour les parties que vous avez changées. Les commandes sont dans
[CONTRIBUTING.md](CONTRIBUTING.md#before-you-push) ; en voici l'essentiel :

- **Backend** : `ruff format --check`, `ruff check`, `ty check app`, `pytest` (il faut la base de test :
  `docker compose -f docker-compose.test.yaml up -d --wait`).
- **Frontend** : `pnpm exec tsc -b --force`, `pnpm test`, `pnpm build`.
- **SDK** : `ruff format --check . README.md` (le code du README est vérifié aussi), `ruff check`, `ty check myhug`, `pytest`.
- **Worker** : `ruff check`, `pytest`.

Puis, quand cela s'applique :

- **Une route, un schéma ou une réponse de l'API a changé.** Régénérez les trois fichiers qui en découlent (la CI échoue
  pour chacun qui est périmé) : `openapi.json` (`backend/scripts/export_openapi.py`), les modèles du SDK
  (`sdk/scripts/generate.py`) et les types du frontend (`pnpm generate:api`).
- **Une table de la base a changé.** Ajoutez une migration, relisez-la (une contrainte `CHECK` n'est pas vue par
  l'autogénération), et lancez `alembic upgrade head`, `alembic downgrade -1` puis `alembic upgrade head`.
- **Un texte de l'application a changé.** Changez `en.json` et `fr.json` ensemble.
- **Un nouveau comportement.** Un test qui échoue sans lui. Pour le SDK, le même test tourne pour le client bloquant et
  pour le client asyncio.
- **Une façon de travailler a changé.** Mettez à jour la page de `docs/` qui en parle, dans sa langue.

## Où sont les choses

L'[index de la documentation](docs/README.md) dit où chaque partie est expliquée ; [getting-started](docs/getting-started.md)
(en anglais) dit comment lancer le projet.
