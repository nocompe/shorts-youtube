"""Sube a YouTube el siguiente Short pendiente de la cola (queue/*.json).

Lo ejecuta GitHub Actions (.github/workflows/upload.yml). Cada item de la cola apunta a un video guardado como
archivo de un Release de este repo. Tras subirlo, marca el item como "uploaded" con el id de YouTube; el workflow
hace commit de ese cambio, así nunca se sube dos veces.

Variables de entorno:
  YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN   credenciales OAuth (secrets del repo)
  GH_TOKEN                                           para descargar el video del Release (github.token)
  ONLY_ID      opcional: subir solo este id de la cola (ignora publish_after)
  MAX_PER_RUN  opcional: cuántos videos subir por ejecución (por defecto 1)
  DRY_RUN=1    opcional: valida la cola y muestra qué subiría, sin descargar ni subir
"""
import datetime as dt
import glob
import json
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUEUE = os.path.join(ROOT, "queue")
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
PRIVACY = {"public", "unlisted", "private"}


def now():
    return dt.datetime.now(dt.timezone.utc)


def parse_time(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def gh_notice(kind, msg):
    """Anotación visible en el resumen de GitHub Actions (y texto normal en local)."""
    print(f"::{kind}::{msg}" if os.environ.get("GITHUB_ACTIONS") else f"[{kind}] {msg}")


def validate(item, path):
    errs = []
    for k in ("id", "release_tag", "asset", "title", "description"):
        if not item.get(k):
            errs.append(f"falta '{k}'")
    if len(item.get("title", "")) > 100:
        errs.append(f"título de {len(item['title'])} caracteres (máximo 100)")
    if len(item.get("description", "")) > 5000:
        errs.append("descripción de más de 5000 caracteres")
    if any(c in item.get("title", "") + item.get("description", "") for c in "<>"):
        errs.append("YouTube no acepta '<' ni '>' en título o descripción")
    if sum(len(t) + 1 for t in item.get("tags", [])) > 500:
        errs.append("las etiquetas suman más de 500 caracteres")
    if item.get("privacy", "public") not in PRIVACY:
        errs.append(f"privacy debe ser una de {sorted(PRIVACY)}")
    if errs:
        sys.exit(f"{os.path.basename(path)}: " + "; ".join(errs))


def load_queue():
    items = []
    for path in sorted(glob.glob(os.path.join(QUEUE, "*.json"))):
        with open(path, encoding="utf-8") as f:
            item = json.load(f)
        validate(item, path)
        items.append((path, item))
    return items


def pick(items):
    only = os.environ.get("ONLY_ID", "").strip()
    if only:
        sel = [(p, it) for p, it in items if it["id"] == only and it.get("status") != "uploaded"]
        if not sel:
            sys.exit(f"No hay un item pendiente con id '{only}'.")
        return sel
    t = now()
    ready = [(p, it) for p, it in items
             if it.get("status", "pending") == "pending" and (parse_time(it.get("publish_after")) or t) <= t]
    return ready[: int(os.environ.get("MAX_PER_RUN", "1"))]


def credentials():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    cid, secret, refresh = (os.environ.get(k, "").strip() for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))
    if not (cid and secret and refresh):
        return None
    creds = Credentials(None, refresh_token=refresh, client_id=cid, client_secret=secret,
                        token_uri="https://oauth2.googleapis.com/token", scopes=SCOPES)
    creds.refresh(Request())
    return creds


def download(item, folder):
    subprocess.run(["gh", "release", "download", item["release_tag"], "--pattern", item["asset"], "--dir", folder,
                    "--clobber"], check=True, cwd=ROOT)
    path = os.path.join(folder, item["asset"])
    print(f"descargado {item['asset']} ({os.path.getsize(path) / 1e6:.1f} MB)")
    return path


def upload(youtube, item, path):
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload
    lang = item.get("language", "es")
    body = {
        "snippet": {
            "title": item["title"],
            "description": item["description"],
            "tags": item.get("tags", []),
            "categoryId": str(item.get("category_id", "27")),
            "defaultLanguage": lang,
            "defaultAudioLanguage": lang,
        },
        "status": {
            "privacyStatus": item.get("privacy", "public"),
            "selfDeclaredMadeForKids": bool(item.get("made_for_kids", False)),
            "containsSyntheticMedia": bool(item.get("synthetic_media", False)),
        },
    }
    media = MediaFileUpload(path, mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    req = youtube.videos().insert(part="snippet,status", body=body, media_body=media, notifySubscribers=True)
    resp, tries = None, 0
    while resp is None:
        try:
            status, resp = req.next_chunk()
            if status:
                print(f"  subiendo... {status.progress() * 100:.0f}%")
        except HttpError as e:
            if e.resp.status in (500, 502, 503, 504) and tries < 6:
                tries += 1
                wait = 2 ** tries
                print(f"  error {e.resp.status} de YouTube, reintento en {wait}s")
                time.sleep(wait)
                continue
            raise
    return resp["id"]


def main():
    items = load_queue()
    pending = sum(1 for _, it in items if it.get("status", "pending") == "pending")
    sel = pick(items)
    print(f"cola: {len(items)} items, {pending} pendientes, {len(sel)} para subir ahora")
    if not sel:
        gh_notice("notice", "Nada que subir ahora.")
        return
    if os.environ.get("DRY_RUN") == "1":
        for _, it in sel:
            print(f"[dry-run] subiría {it['id']}: {it['title']} ({it.get('privacy', 'public')})")
        return
    creds = credentials()
    if creds is None:
        gh_notice("warning", "Faltan los secrets YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN: no se subió nada.")
        return
    from googleapiclient.discovery import build
    youtube = build("youtube", "v3", credentials=creds, cache_discovery=False)
    with tempfile.TemporaryDirectory() as tmp:
        for path, item in sel:
            print(f"== {item['id']}: {item['title']}")
            video = download(item, tmp)
            vid = upload(youtube, item, video)
            item.update(status="uploaded", youtube_id=vid, url=f"https://youtube.com/shorts/{vid}",
                        uploaded_at=now().isoformat(timespec="seconds"))
            with open(path, "w", encoding="utf-8") as f:
                json.dump(item, f, ensure_ascii=False, indent=2)
                f.write("\n")
            os.remove(video)
            gh_notice("notice", f"Subido {item['id']}: https://youtube.com/shorts/{vid}")


if __name__ == "__main__":
    main()
