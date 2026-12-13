"""Publie un short sur YouTube depuis un dossier Montés/short-<nom>/ (vidéo + miniature + post.md).

Usage :
  python yt_upload.py auth                      # connexion Google (une seule fois)
  python yt_upload.py publish <dossier> [--privacy public|unlisted|private] [--at 2026-12-20T18:00]
                                        [--category 28] [--dry-run]

Le dossier doit contenir : une vidéo *.mp4 (la version -vN la plus haute), une image *-miniature.jpg
et un post.md au format habituel (sections « Titre », « Texte TikTok et YouTube », « Tags YouTube »).
"""
import argparse, datetime, glob, json, os, re, sys, time

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
CLIENT = os.path.join(HERE, "client_secret.json")   # téléchargé depuis Google Cloud Console
TOKEN = os.path.join(HERE, "token.json")             # créé par « auth », ne jamais partager
LOG = os.path.join(HERE, "uploads.log")
SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube"]


def creds():
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from google_auth_oauthlib.flow import InstalledAppFlow
    c = Credentials.from_authorized_user_file(TOKEN, SCOPES) if os.path.exists(TOKEN) else None
    if c and c.expired and c.refresh_token:
        try:
            c.refresh(Request())
        except Exception:  # appli en mode Test : le jeton expire au bout de 7 jours, on se reconnecte
            print("Connexion expirée, une fenêtre Google va s'ouvrir pour te reconnecter.")
            c = None
    if not c or not c.valid:
        if not os.path.exists(CLIENT):
            sys.exit(f"client_secret.json introuvable dans {HERE} (voir README.md)")
        c = InstalledAppFlow.from_client_secrets_file(CLIENT, SCOPES).run_local_server(port=0)
    open(TOKEN, "w").write(c.to_json())
    return c


def yt():
    from googleapiclient.discovery import build
    return build("youtube", "v3", credentials=creds())


def sections(md):
    out, cur = {}, None
    for line in md.splitlines():
        m = re.match(r"^##\s+(.*)", line)
        if m:
            cur = m.group(1).strip().lower(); out[cur] = []
        elif cur:
            out[cur].append(line)
    return {k: "\n".join(v).strip() for k, v in out.items()}


def find(sec, *keys):
    for k, v in sec.items():
        if all(x in k for x in keys):
            return v
    return ""


def load(folder):
    sec = sections(open(os.path.join(folder, "post.md"), encoding="utf-8").read())
    title = find(sec, "titre").splitlines()[0].strip()
    desc = find(sec, "texte", "youtube")
    tags = [t.strip() for t in find(sec, "tags", "youtube").replace("\n", ",").split(",") if t.strip()]
    vids = sorted(glob.glob(os.path.join(folder, "*-v*.mp4")), key=lambda p: int(re.search(r"-v(\d+)\.mp4$", p).group(1)) if re.search(r"-v(\d+)\.mp4$", p) else 0)
    thumbs = glob.glob(os.path.join(folder, "*miniature*.jpg")) or glob.glob(os.path.join(folder, "*miniature*.png"))
    if not title or not desc or not vids:
        sys.exit(f"post.md incomplet ou vidéo absente : titre={bool(title)} description={bool(desc)} vidéo={bool(vids)}")
    # Limites YouTube : titre 100 caractères, tags 500 au total (un tag avec espace compte ses guillemets)
    if len(title) > 100:
        sys.exit(f"Titre trop long ({len(title)} > 100)")
    if any(c in desc for c in "<>"):
        sys.exit("La description contient < ou >, refusés par YouTube")
    kept, size = [], 0
    for t in tags:
        cost = len(t) + (2 if " " in t else 0) + (1 if kept else 0)
        if size + cost > 500:
            print(f"! tag ignoré (limite 500 caractères) : {t}"); continue
        kept.append(t); size += cost
    return dict(title=title, desc=desc, tags=kept, video=vids[-1], thumb=thumbs[0] if thumbs else None)


def add_to_playlist(y, vid, name):
    """Ajoute la vidéo à une playlist de la chaîne, trouvée par son nom (ou son id PL...)."""
    pl, tok = None, None
    while not pl:
        r = y.playlists().list(part="snippet", mine=True, maxResults=50, pageToken=tok).execute()
        pl = next((i["id"] for i in r["items"] if name in (i["id"], i["snippet"]["title"])), None)
        tok = r.get("nextPageToken")
        if not tok: break
    if not pl:
        print(f"! Playlist « {name} » introuvable sur la chaîne : vidéo non ajoutée."); return
    y.playlistItems().insert(part="snippet", body={"snippet": {"playlistId": pl, "resourceId": {"kind": "youtube#video", "videoId": vid}}}).execute()
    print(f"Ajoutée à la playlist « {name} ».")


def publish(a):
    p = load(a.folder)
    status = {"privacyStatus": a.privacy, "selfDeclaredMadeForKids": False, "embeddable": True,
              "containsSyntheticMedia": a.ai}  # « Utilisation de l'IA » (contenu réaliste modifié ou généré)
    if a.at:
        local = datetime.datetime.fromisoformat(a.at)
        if local.tzinfo is None:
            local = local.astimezone()  # heure locale du PC
        status.update(privacyStatus="private", publishAt=local.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"))
    body = {"snippet": {"title": p["title"], "description": p["desc"], "tags": p["tags"], "categoryId": a.category,
                        "defaultLanguage": "fr", "defaultAudioLanguage": "fr"},
            "status": status,
            "paidProductPlacementDetails": {"hasPaidProductPlacement": a.paid}}  # « Promotion rémunérée »
    print(json.dumps({**body, "video": p["video"], "thumbnail": p["thumb"]}, ensure_ascii=False, indent=2))
    if a.dry_run:
        print("--dry-run : rien n'a été envoyé."); return

    from googleapiclient.http import MediaFileUpload
    from googleapiclient.errors import HttpError
    y = yt()
    req = y.videos().insert(part="snippet,status,paidProductPlacementDetails", body=body, notifySubscribers=True,
                            media_body=MediaFileUpload(p["video"], mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True))
    resp = None
    while resp is None:
        st, resp = req.next_chunk()
        if st:
            print(f"envoi {int(st.progress() * 100)} %")
    vid = resp["id"]
    print(f"Vidéo envoyée : https://youtube.com/shorts/{vid}  (statut {resp['status'].get('privacyStatus')}"
          f"{', uploadStatus ' + resp['status'].get('uploadStatus', '') if resp['status'].get('uploadStatus') else ''})")

    if p["thumb"]:
        # La doc recommande d'attendre la fin du traitement pour que la miniature s'applique aux Shorts
        for _ in range(60):
            s = y.videos().list(part="processingDetails,status", id=vid).execute()["items"][0]
            ps = s.get("processingDetails", {}).get("processingStatus")
            if ps in ("succeeded", "failed", "terminated") or s["status"].get("uploadStatus") == "processed":
                break
            time.sleep(10)
        try:
            y.thumbnails().set(videoId=vid, media_body=MediaFileUpload(p["thumb"])).execute()
            print("Miniature appliquée.")
        except HttpError as e:
            print(f"! Miniature refusée : {e} (chaîne non vérifiée par téléphone ?)")

    if a.playlist:
        add_to_playlist(y, vid, a.playlist)

    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{datetime.datetime.now().isoformat(timespec='seconds')}\t{vid}\t{status.get('privacyStatus')}\t{status.get('publishAt', '')}\t{p['title']}\t{a.folder}\n")
    with open(os.path.join(a.folder, "post.md"), "a", encoding="utf-8") as f:
        f.write(f"\n## YouTube (API)\nPublié le {datetime.date.today():%d/%m/%Y} : https://youtube.com/shorts/{vid}"
                f"{' (programmé ' + a.at + ')' if a.at else ''}\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("auth")
    sp.add_parser("playlists")
    pb = sp.add_parser("publish")
    pb.add_argument("folder")
    pb.add_argument("--privacy", default="public", choices=["public", "unlisted", "private"])
    pb.add_argument("--at", help="publication programmée, heure locale, ex. 2026-12-20T18:00")
    pb.add_argument("--category", default="28", help="28 = Science et technologie, 22 = Blog")
    pb.add_argument("--playlist", help="nom (ou id) d'une playlist de la chaîne")
    pb.add_argument("--ai", action="store_true", help="déclarer un contenu réaliste modifié/généré par IA (non par défaut)")
    pb.add_argument("--paid", action="store_true", help="déclarer une promotion rémunérée (non par défaut)")
    pb.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if a.cmd == "playlists":
        r = yt().playlists().list(part="snippet,contentDetails", mine=True, maxResults=50).execute()
        for i in r["items"]: print(f'{i["id"]}  {i["snippet"]["title"]}  ({i["contentDetails"]["itemCount"]} vidéos)')
        sys.exit()
    if a.cmd == "auth":
        r = yt().channels().list(part="snippet", mine=True).execute()
        print("Connecté à la chaîne :", r["items"][0]["snippet"]["title"] if r.get("items") else "(aucune chaîne)")
    else:
        publish(a)
