# shorts-youtube

Sube Shorts a YouTube automáticamente con GitHub Actions.

1. Cada video se hace en tu PC (proyecto `animated-shorts`) y se **encola** con `tools/queue_video.py`: el MP4 se guarda como Release de este repo y sus datos (título, descripción, etiquetas...) en `queue/<id>.json`.
2. Todos los días a las **22:00 UTC** (17:00 Perú) el workflow `Subir Short a YouTube` sube el siguiente video pendiente y marca su JSON como `uploaded` con el enlace.
3. Para subir uno ya: pestaña **Actions → Subir Short a YouTube → Run workflow** (opcionalmente con su `id`), o `gh workflow run upload.yml -f id=<id>`.

## Configuración única (Google Cloud)

1. Entra a <https://console.cloud.google.com/> con la cuenta dueña del canal y crea un proyecto (p. ej. `shorts-uploader`).
2. **APIs y servicios → Biblioteca** → busca **YouTube Data API v3** → **Habilitar**.
3. **Google Auth Platform** (pantalla de consentimiento OAuth) → **Comenzar**:
   - nombre de la app y tu correo; público **Externo**;
   - en **Público**, agrega tu correo como usuario de prueba;
   - luego pulsa **Publicar app** (pasar a *En producción*). Si se queda en *Prueba*, la autorización caduca cada 7 días.
4. **Clientes → Crear cliente** → tipo **App de escritorio** → **Descargar JSON**. Guárdalo en la raíz de este repo como `client_secret.json` (git lo ignora).
5. En la carpeta del repo: `python tools/get_token.py --set-secrets`. Se abre el navegador; elige la cuenta del canal. Si sale "Google no verificó esta app": **Avanzado → Ir a (nombre de la app) → Continuar**. Esto guarda los secrets `YT_CLIENT_ID`, `YT_CLIENT_SECRET` y `YT_REFRESH_TOKEN` en el repo.

## Encolar un video

```bash
pip install -r requirements.txt
python tools/queue_video.py ruta/al/video.mp4 --id 0002-mi-historia \
  --title "Título corto #Shorts" --description-file descripcion.txt \
  --tags "historia,ciencia,curiosidades" --privacy public
```

Opciones: `--publish-after 2026-12-20T22:00:00Z` (no subir antes de esa fecha), `--privacy unlisted|private`, `--synthetic-media` (si el video tiene contenido realista generado con IA), `--made-for-kids`.

## Límites

- YouTube: 100 subidas por día por proyecto. Un Short dura como máximo 3 minutos y debe ser vertical.
- GitHub: cada Release admite archivos de hasta 2 GB. Cada ejecución del workflow tarda unos 2 minutos de Actions.
- Si una subida falla, el item sigue `pending` y se reintenta al día siguiente; GitHub te avisa por correo cuando un workflow falla.
