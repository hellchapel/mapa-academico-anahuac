"""
Puente entre la app y el respaldo de GitHub Actions: lanzar un respaldo y ver
los últimos, usando la API de GitHub.

Variables (secrets de Streamlit Cloud):
  GH_REPO   p. ej. hellchapel/mapa-academico-anahuac
  GH_TOKEN  token "fine-grained" con permiso Actions: Read and write sobre ese repositorio
"""

import json
import os
import urllib.error
import urllib.request

FLUJO = "respaldo.yml"


def configurado():
    return bool(os.getenv("GH_REPO") and os.getenv("GH_TOKEN"))


def repo():
    return os.getenv("GH_REPO", "")


def _api(ruta, metodo="GET", cuerpo=None):
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo()}{ruta}",
        data=json.dumps(cuerpo).encode() if cuerpo is not None else None,
        method=metodo,
        headers={"Authorization": f"Bearer {os.getenv('GH_TOKEN', '')}",
                 "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            texto = r.read()
            return json.loads(texto) if texto else {}
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"GitHub respondió {e.code}: {e.read().decode(errors='ignore')[:200]}") from e


def lanzar_respaldo(rama="main"):
    _api(f"/actions/workflows/{FLUJO}/dispatches", "POST", {"ref": rama})


def ultimos_respaldos(n=10):
    datos = _api(f"/actions/workflows/{FLUJO}/runs?per_page={n}")
    filas = []
    for r in datos.get("workflow_runs", []):
        estado = {"success": "✅ Completo", "failure": "⛔ Falló", "cancelled": "Cancelado"}.get(
            r.get("conclusion"), "⏳ En curso" if r.get("status") != "completed" else r.get("conclusion"))
        filas.append({"ejecucion": r["id"], "numero": r["run_number"],
                      "fecha": r["created_at"].replace("T", " ").rstrip("Z") + " UTC",
                      "origen": {"schedule": "programado", "workflow_dispatch": "manual"}.get(
                          r["event"], r["event"]),
                      "estado": estado, "enlace": r["html_url"]})
    return filas
