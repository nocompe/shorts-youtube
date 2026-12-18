"""Autoriza una sola vez la subida a tu canal de YouTube y guarda las credenciales como secrets de GitHub.

Uso (en tu PC, desde la carpeta del repo):
    python tools/get_token.py                 # abre el navegador, inicias sesión con la cuenta del canal
    python tools/get_token.py --set-secrets   # además guarda YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN en el repo

Necesita client_secret.json (cliente OAuth tipo "App de escritorio" de Google Cloud) en la raíz del repo.
El token se guarda en youtube_token.json (ignorado por git). No lo compartas.
"""
import argparse
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--client-secret", default=os.path.join(ROOT, "client_secret.json"))
    ap.add_argument("--set-secrets", action="store_true", help="guardar las credenciales como secrets del repo con gh")
    args = ap.parse_args()
    if not os.path.exists(args.client_secret):
        sys.exit(f"No encuentro {args.client_secret}. Descárgalo de Google Cloud (Clientes > App de escritorio).")

    from google_auth_oauthlib.flow import InstalledAppFlow
    flow = InstalledAppFlow.from_client_secrets_file(args.client_secret, SCOPES)
    creds = flow.run_local_server(port=0, access_type="offline", prompt="consent",
                                  authorization_prompt_message="Abriendo el navegador para autorizar YouTube. Si no se abre, entra a:\n{url}",
                                  success_message="Listo, ya puedes cerrar esta pestaña.")
    if not creds.refresh_token:
        sys.exit("Google no devolvió refresh token. Quita el acceso de la app en myaccount.google.com/permissions y repite.")
    data = {"YT_CLIENT_ID": creds.client_id, "YT_CLIENT_SECRET": creds.client_secret,
            "YT_REFRESH_TOKEN": creds.refresh_token}
    out = os.path.join(ROOT, "youtube_token.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    print(f"Credenciales guardadas en {out}")

    if args.set_secrets:
        for name, value in data.items():
            subprocess.run(["gh", "secret", "set", name], input=value.encode(), check=True, cwd=ROOT)
        print("Secrets YT_CLIENT_ID, YT_CLIENT_SECRET y YT_REFRESH_TOKEN guardados en el repo.")


if __name__ == "__main__":
    main()
