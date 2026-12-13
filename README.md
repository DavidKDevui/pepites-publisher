# Pépites Publisher

Outil personnel (non public) qui publie les Shorts de la chaîne « David | Freelance Developer » via l'API YouTube Data v3. Utilise les **Services API YouTube** ([Conditions d'utilisation de YouTube](https://www.youtube.com/t/terms), [Règles de confidentialité de Google](https://policies.google.com/privacy)).

**[Règles de confidentialité](PRIVACY.md)** · **[Conditions d'utilisation](TERMS.md)**

Publie un short sur YouTube directement par l'API Data v3 (pas d'intermédiaire, fichier d'origine),
avec titre, description, **tous les tags**, **miniature**, catégorie, langue, « pas pour les enfants », date programmée.
Tout est lu dans un dossier `Shorts/Montés/short-<nom>/` (vidéo `-vN.mp4`, `*-miniature.jpg`, `post.md`).

## Commandes
```
.venv\Scripts\python yt_upload.py auth
.venv\Scripts\python yt_upload.py publish "<dossier>" --dry-run          # affiche ce qui sera envoyé
.venv\Scripts\python yt_upload.py publish "<dossier>"                    # public tout de suite
.venv\Scripts\python yt_upload.py publish "<dossier>" --at 2026-12-20T18:00   # programmé (heure locale)
.venv\Scripts\python yt_upload.py publish "<dossier>" --privacy unlisted
.venv\Scripts\python yt_upload.py publish "<dossier>" --playlist Shorts      # ajoute à la playlist
.venv\Scripts\python yt_upload.py playlists                               # liste les playlists
```
Par défaut : « Promotion rémunérée » = Non, « Utilisation de l'IA » (contenu réaliste modifié) = Non. `--paid` / `--ai` pour dire Oui.
Pas possible par l'API : la « vidéo associée » d'un Short (à régler dans YouTube Studio).
```
```
Après envoi : lien ajouté à la fin du `post.md`, ligne ajoutée dans `uploads.log`.

## Mise en place (une fois)
1. https://console.cloud.google.com → nouveau projet « lespepites-youtube ».
2. « API et services » → Bibliothèque → **YouTube Data API v3** → Activer.
3. « Écran de consentement OAuth » → type **Externe** → nom de l'appli, e-mail d'assistance → scopes : `youtube.upload` et `youtube` → ajouter son propre compte Google dans **Utilisateurs test** → puis **Publier l'appli** (passer en production) pour que le jeton ne expire pas tous les 7 jours.
4. « Identifiants » → Créer → **ID client OAuth** → type **Application de bureau** → télécharger le JSON → le renommer `client_secret.json` et le mettre dans ce dossier.
5. `.venv\Scripts\python yt_upload.py auth` → choisir le compte de la chaîne.
6. Audit : tant que le projet n'est pas audité par Google, les vidéos envoyées par l'API sont **verrouillées en privé**.
   Formulaire : https://support.google.com/youtube/contact/yt_api_form (« API Services Audit and Quota Extension »).

## Limites
- Quota par défaut : 10 000 unités/jour ; un upload = 1 600 → ~6 vidéos/jour.
- Miniature personnalisée : chaîne vérifiée par téléphone requise ; le script attend la fin du traitement avant de l'envoyer.
- Tags : 500 caractères au total (le script coupe et prévient).
- `client_secret.json` et `token.json` sont des secrets : jamais partagés, ignorés par git.
