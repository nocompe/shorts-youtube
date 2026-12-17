"""Añade un video a la cola de subida: lo sube como Release del repo y crea queue/<id>.json.

Uso (en tu PC, desde la carpeta del repo):
    python tools/queue_video.py VIDEO.mp4 --id 0002-mi-historia --title "Título #Shorts" \
        --description-file desc.txt --tags "historia,ciencia" [--privacy public|unlisted|private] \
        [--publish-after 2026-12-20T22:00:00Z] [--synthetic-media] [--made-for-kids]

GitHub Actions lo sube a YouTube en su siguiente ejecución diaria (o al lanzarlo a mano con su id).
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(*cmd):
    subprocess.run(cmd, check=True, cwd=ROOT)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--id", required=True, help="identificador corto, p. ej. 0002-columpio (letras, números y guiones)")
    ap.add_argument("--title", required=True)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--description")
    g.add_argument("--description-file")
    ap.add_argument("--tags", default="")
    ap.add_argument("--privacy", default="public", choices=["public", "unlisted", "private"])
    ap.add_argument("--publish-after", help="no subir antes de esta fecha ISO en UTC, p. ej. 2026-12-20T22:00:00Z")
    ap.add_argument("--category", default="27", help="27 = Educación, 1 = Cine y animación, 24 = Entretenimiento")
    ap.add_argument("--lang", default="es")
    ap.add_argument("--synthetic-media", action="store_true", help="declarar contenido sintético realista")
    ap.add_argument("--made-for-kids", action="store_true")
    args = ap.parse_args()

    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,60}", args.id):
        sys.exit("--id solo puede tener minúsculas, números y guiones.")
    qpath = os.path.join(ROOT, "queue", f"{args.id}.json")
    if os.path.exists(qpath):
        sys.exit(f"Ya existe {qpath}.")
    if not os.path.isfile(args.video):
        sys.exit(f"No encuentro {args.video}.")
    desc = args.description if args.description is not None else open(args.description_file, encoding="utf-8").read().strip()

    item = {
        "id": args.id,
        "release_tag": f"video-{args.id}",
        "asset": f"{args.id}.mp4",
        "title": args.title,
        "description": desc,
        "tags": [t.strip() for t in args.tags.split(",") if t.strip()],
        "category_id": args.category,
        "language": args.lang,
        "privacy": args.privacy,
        "made_for_kids": args.made_for_kids,
        "synthetic_media": args.synthetic_media,
        "publish_after": args.publish_after,
        "status": "pending",
    }
    sys.path.insert(0, os.path.join(ROOT, "uploader"))
    from upload import validate  # mismas reglas que usará GitHub Actions
    validate(item, qpath)

    with tempfile.TemporaryDirectory() as tmp:
        asset = os.path.join(tmp, item["asset"])
        shutil.copyfile(args.video, asset)
        print(f"Subiendo {os.path.getsize(asset) / 1e6:.0f} MB como Release {item['release_tag']}...")
        run("gh", "release", "create", item["release_tag"], asset, "--title", args.title,
            "--notes", "Video en cola para YouTube Shorts (lo sube GitHub Actions).")

    with open(qpath, "w", encoding="utf-8") as f:
        json.dump(item, f, ensure_ascii=False, indent=2)
        f.write("\n")
    run("git", "add", qpath)
    run("git", "commit", "-m", f"Encolar {args.id}")
    run("git", "push")
    print(f"Encolado {args.id}. Se sube en la próxima ejecución diaria, o ya con:\n"
          f"  gh workflow run upload.yml -f id={args.id}")


if __name__ == "__main__":
    main()
