# Déploiement sur un VPS

Chaque release de `main` peut être déployée automatiquement : GitHub Actions se connecte en SSH au serveur, y copie le dossier [`deploy/`](../deploy) et lance `docker compose` avec les images publiées sur ghcr (`ghcr.io/<owner>/<repo>-{backend,worker,frontend}`), à la version de la release.

## Ce qui tourne

| Service | Rôle |
|---|---|
| `caddy` | Seul service publié (80/443). HTTPS automatique (Let's Encrypt) pour trois domaines |
| `backend`, `worker`, `beat`, `migrate` | L'API, les tâches, la planification, les migrations (une fois par déploiement) |
| `frontend` | L'application |
| `postgres`, `redis` | Données et file de tâches |
| `rustfs` | Stockage objet (S3), joignable par les navigateurs via un domaine dédié (URLs signées) |
| `keycloak` | Connexion, en mode production derrière Caddy |

Domaines : `APP_DOMAIN` (`/api/*` vers le backend, le reste vers le frontend), `AUTH_DOMAIN` (Keycloak), `S3_DOMAIN` (RustFS).

**Pourquoi Caddy plutôt que Traefik** : un fichier de quelques lignes, certificats automatiques sans configuration, pas besoin de labels Docker ni du socket Docker. Traefik n'apporte rien ici : il n'y a qu'un serveur et des services fixes.

## Mise en place (une seule fois)

1. **DNS** : trois enregistrements A/AAAA vers le VPS (app, auth, s3). Ports 80 et 443 ouverts (inutile avec la [variante Cloudflare](#variante-cloudflare-tunnel)).
2. **VPS** : Docker + plugin compose installés ; un utilisateur (pas root) membre du groupe `docker`, avec une clé SSH dédiée au déploiement.
3. **Fichier `.env`** : dans `~/myhug/.env` sur le VPS (ou `VPS_PATH`), à partir de [`deploy/.env.example`](../deploy/.env.example). Les secrets restent sur le serveur et ne passent jamais par GitHub. Utilisez des mots de passe hexadécimaux (`openssl rand -hex 24`) : le mot de passe Postgres sert dans une URL.
4. **Images ghcr** : un paquet ghcr est privé par défaut, même pour un dépôt public. Passez chacun des trois paquets (backend, worker, frontend) en *Public* (Package settings), ou faites un `docker login ghcr.io` sur le VPS.
5. **GitHub** : créer l'environnement `production` (Settings > Environments) avec les secrets :
   - `VPS_HOST`, `VPS_USER`, `VPS_SSH_KEY` (clé privée)
   - `VPS_HOST_KEY` : résultat de `ssh-keyscan -t ed25519 <host>`, vérifié strictement (pour un port autre que 22, la forme `[host]:port ...`)
   - optionnels : `VPS_PORT`, `VPS_PATH` (défaut `myhug`)

   Dès lors, chaque release stable de `main` se déploie toute seule, une fois ses images construites et analysées, avec sa version. Pour l'arrêter (un fork sans les secrets du serveur, par exemple), mettez la variable de dépôt `DEPLOY_ENABLED=false` ; un déploiement à la main reste possible (Actions > Deploy).
6. **Connexion GitHub** : sur GitHub, Settings > Developer settings > OAuth Apps > *New OAuth App*. Homepage : `https://<APP_DOMAIN>` ; callback : `https://<AUTH_DOMAIN>/realms/app/broker/github/endpoint`. Copiez le client ID et un client secret dans `GITHUB_CLIENT_ID` et `GITHUB_CLIENT_SECRET` du `.env`. Le realm importé déclare le fournisseur GitHub ; le bouton apparaît sur la page de connexion et le compte est créé à la première connexion.
7. **Premier administrateur** : le realm importé ne contient aucun utilisateur. Connectez-vous une première fois avec GitHub, puis, dans la console `https://<AUTH_DOMAIN>` (compte `KEYCLOAK_ADMIN`), donnez à cet utilisateur le rôle de realm `admin`.

## Variante Cloudflare (Tunnel)

Avec `DEPLOY_MODE=cloudflare` dans le `.env`, le serveur **ne publie aucun port** : un conteneur `cloudflared` ouvre un tunnel sortant vers Cloudflare, qui fournit le HTTPS, les certificats et la protection DDoS. Caddy reste à l'intérieur comme simple routeur par nom d'hôte ([`Caddyfile.cloudflare`](../deploy/Caddyfile.cloudflare), sans certificats). Les fichiers sont [`docker-compose.cloudflare.yaml`](../deploy/docker-compose.cloudflare.yaml), ajouté automatiquement par `deploy.sh`.

1. Le domaine doit être géré par Cloudflare (DNS).
2. Zero Trust > Networks > Tunnels > *Create a tunnel* (type `cloudflared`) : copiez le token dans `CLOUDFLARE_TUNNEL_TOKEN` du `.env` du VPS.
3. Dans le tunnel, ajoutez trois *Public hostnames* (`APP_DOMAIN`, `AUTH_DOMAIN`, `S3_DOMAIN`), tous vers le service `HTTP` `caddy:80`. Cloudflare crée les enregistrements DNS.
4. `ACME_EMAIL` n'est pas utilisé ; les ports 80/443 n'ont pas besoin d'être ouverts (le pare-feu peut tout fermer sauf SSH).

À savoir : le plan gratuit limite un envoi à 100 Mo par requête, ce qui convient aux envois par parties du stockage tant que les parties restent plus petites. La console Keycloak peut être protégée avec Cloudflare Access sur `AUTH_DOMAIN/admin`. Pour passer d'un mode à l'autre, changez `DEPLOY_MODE` et relancez un déploiement.

## Déployer, revenir en arrière

- **Automatique** : à chaque release créée sur `main` (après build et scan des images), le job `deploy` de `release.yml` appelle `deploy.yml`.
- **Manuel** : Actions > *Deploy* > *Run workflow* avec `VERSION` (ex. `1.4.2`). Sert aussi à revenir à une version précédente.
- `deploy.sh` écrit la version dans `.version.env`, tire les images, relance, puis attend que backend, frontend et Keycloak soient sains (5 min). En cas d'échec, il affiche les logs et remet la version précédente.

## À savoir

- Les migrations n'avancent que dans un sens : revenir à une image plus ancienne n'annule pas la base.
- L'import du realm Keycloak n'a lieu qu'au premier démarrage : modifier ensuite le secret ou les URLs de redirection se fait dans la console d'administration.
- GitHub ne garantit pas que l'e-mail est vérifié : le fournisseur n'est pas marqué de confiance (`trustEmail` faux), donc un compte GitHub n'est jamais fusionné automatiquement avec un compte existant du même e-mail.
- Pendant un déploiement ou un redémarrage, `APP_DOMAIN` et `AUTH_DOMAIN` affichent [`maintenance.html`](../deploy/maintenance.html) (« On revient bientôt », avec les capacités du produit, en français et en anglais, rechargée toutes les 30 secondes) au lieu d'une erreur nue ; elle répond `503`, que Cloudflare laisse passer. `/api` garde ses erreurs brutes. Si Caddy ou `cloudflared` sont eux-mêmes arrêtés, c'est la page d'erreur de Cloudflare qui s'affiche : pour la remplacer, utilisez les pages d'erreur personnalisées du tableau de bord Cloudflare.
- La console d'administration Keycloak est atteignable sur `AUTH_DOMAIN` ; limitez-la si besoin (par IP dans le Caddyfile).
- Pas de sauvegarde automatique : prévoyez un `pg_dump` des bases (application, keycloak) et une copie du volume `rustfs-data`.
