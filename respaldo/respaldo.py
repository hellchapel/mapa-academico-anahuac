"""
Programa de respaldo remoto del Mapa Académico (PostgreSQL en Neon + Neo4j AuraDB).

Lo ejecuta GitHub Actions todos los días (.github/workflows/respaldo.yml): una
máquina de GitHub se conecta por internet a las dos bases, hace la copia y la
guarda como "artifact" del repositorio. Así las copias no viven en el mismo
servicio que los datos. Cada respaldo es una carpeta con fecha y hora:

  respaldos/20261205_020000/
      postgres_neondb.dump            pg_dump del esquema academico, formato custom
      neo4j.json.gz                   exportación lógica del grafo (nodos y relaciones)
      manifiesto.json                 tamaños, conteos, versiones y huella SHA-256

Uso:
  python -m respaldo.respaldo respaldar            hace un respaldo nuevo
  python -m respaldo.respaldo listar               muestra los respaldos guardados
  python -m respaldo.respaldo verificar <carpeta>  revisa que no estén dañados (SHA-256)
  python -m respaldo.respaldo restaurar <carpeta>  restaura en las dos bases (pide admin)

Configuración: variables de entorno (secrets de GitHub Actions o un .env).
"""

import argparse
import getpass
import gzip
import hashlib
import json
import logging
import os
import platform
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase

load_dotenv()

RAIZ = Path(__file__).resolve().parent.parent


def cfg():
    return {
        "pg_host": os.getenv("PG_HOST", "localhost"),
        "pg_port": os.getenv("PG_PORT", "5432"),
        "pg_database": os.getenv("PG_DATABASE", "neondb"),
        "pg_usuario": os.getenv("RESPALDO_USUARIO", "respaldo_mapa"),
        "pg_clave": os.getenv("RESPALDO_CLAVE", ""),
        "neo4j_uri": os.getenv("NEO4J_URI", "bolt://localhost:7687"),
        "neo4j_database": os.getenv("NEO4J_DATABASE") or None,
        # AuraDB Free no tiene usuarios propios: se usa el de la instancia.
        "neo4j_usuario": os.getenv("NEO4J_USERNAME", "neo4j"),
        "neo4j_clave": os.getenv("NEO4J_PASSWORD", ""),
        "destino": Path(os.getenv("RESPALDO_DIR", RAIZ / "respaldos")),
        "copia": os.getenv("RESPALDO_COPIA_DIR"),            # p. ej. carpeta de OneDrive
        "retener": int(os.getenv("RESPALDO_RETENER", "7")),
        "pg_bin": os.getenv("PG_BIN", ""),                    # carpeta de pg_dump si no está en PATH
    }


def _log(destino):
    destino.mkdir(parents=True, exist_ok=True)
    log = logging.getLogger("respaldo")
    if not log.handlers:
        log.setLevel(logging.INFO)
        fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
        for h in (logging.FileHandler(destino / "respaldo.log", encoding="utf-8"),
                  logging.StreamHandler(sys.stdout)):
            h.setFormatter(fmt)
            log.addHandler(h)
    return log


def _sha256(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def _herramienta(c, nombre):
    """Ruta a pg_dump / pg_restore: de PG_BIN si se configuró, si no del PATH."""
    if c["pg_bin"]:
        for candidato in (Path(c["pg_bin"]) / nombre, Path(c["pg_bin"]) / f"{nombre}.exe"):
            if candidato.exists():
                return str(candidato)
    elif shutil.which(nombre):
        return shutil.which(nombre)
    raise RuntimeError(f"No encuentro {nombre}. Instala el cliente de PostgreSQL o pon "
                       f"PG_BIN=<carpeta bin de PostgreSQL> en el .env")


# ---------------------------------------------------------------------------
# PostgreSQL
# ---------------------------------------------------------------------------

def respaldar_postgres(c, carpeta, log):
    archivo = carpeta / f"postgres_{c['pg_database']}.dump"
    cmd = [_herramienta(c, "pg_dump"), "-h", c["pg_host"], "-p", str(c["pg_port"]),
           "-U", c["pg_usuario"], "-d", c["pg_database"],
           "--schema=academico", "--format=custom", "--compress=6", "--file", str(archivo)]
    entorno = {**os.environ, "PGPASSWORD": c["pg_clave"], "PGCONNECT_TIMEOUT": "10",
               "PGSSLMODE": os.getenv("PG_SSLMODE", "require")}
    log.info("PostgreSQL: pg_dump de %s en %s:%s", c["pg_database"], c["pg_host"], c["pg_port"])
    r = subprocess.run(cmd, env=entorno, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"pg_dump falló: {r.stderr.strip()}")
    # Conteo de filas por tabla, para comparar al restaurar.
    lista = subprocess.run([_herramienta(c, "pg_restore"), "--list", str(archivo)],
                           capture_output=True, text=True).stdout
    tablas = [l.split()[-2] for l in lista.splitlines() if " TABLE DATA " in l]
    return {"archivo": archivo.name, "bytes": archivo.stat().st_size,
            "sha256": _sha256(archivo), "tablas": tablas}


def restaurar_postgres(c, archivo, usuario, clave, log):
    """Borra y vuelve a crear el esquema con pg_restore (tablas, datos, funciones,
    triggers y permisos). Lo corre el dueño del proyecto de Neon (neondb_owner),
    que puede actuar como mapa_owner, el dueño de los objetos."""
    cmd = [_herramienta(c, "pg_restore"), "-h", c["pg_host"], "-p", str(c["pg_port"]),
           "-U", usuario, "-d", c["pg_database"], "--clean", "--if-exists",
           "--single-transaction", str(archivo)]
    log.info("PostgreSQL: pg_restore de %s", archivo.name)
    r = subprocess.run(cmd, env={**os.environ, "PGPASSWORD": clave,
                                 "PGSSLMODE": os.getenv("PG_SSLMODE", "require")},
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"pg_restore falló: {r.stderr.strip()}")


# ---------------------------------------------------------------------------
# Neo4j
# ---------------------------------------------------------------------------

def respaldar_neo4j(c, carpeta, log):
    """Respaldo lógico: lee todo el grafo por Bolt con un usuario de solo lectura
    y lo guarda como JSON comprimido. Funciona desde cualquier máquina de la red
    y con cualquier edición de Neo4j."""
    archivo = carpeta / f"neo4j{'_' + c['neo4j_database'] if c['neo4j_database'] else ''}.json.gz"
    log.info("Neo4j: exportación lógica de %s en %s", c["neo4j_database"], c["neo4j_uri"])
    with GraphDatabase.driver(c["neo4j_uri"], auth=(c["neo4j_usuario"], c["neo4j_clave"])) as d:
        with d.session(database=c["neo4j_database"], default_access_mode="READ") as s:
            # Una sola transacción de lectura: nodos y relaciones del mismo momento.
            def leer(tx):
                nodos = [r.data() for r in tx.run(
                    "MATCH (n) RETURN elementId(n) AS id, labels(n) AS etiquetas, "
                    "properties(n) AS props")]
                rels = [r.data() for r in tx.run(
                    "MATCH (a)-[r]->(b) RETURN elementId(a) AS desde, elementId(b) AS hasta, "
                    "type(r) AS tipo, properties(r) AS props")]
                return nodos, rels
            nodos, rels = s.execute_read(leer)
        version = d.get_server_info().agent
    datos = {"base": c["neo4j_database"], "servidor": version,
             "fecha": datetime.now().isoformat(timespec="seconds"),
             "nodos": nodos, "relaciones": rels}
    with gzip.open(archivo, "wt", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, default=str)
    resultado = {"archivo": archivo.name, "bytes": archivo.stat().st_size,
                 "sha256": _sha256(archivo), "nodos": len(nodos), "relaciones": len(rels),
                 "servidor": version}

    return resultado


def restaurar_neo4j(c, archivo, usuario, clave, log):
    with gzip.open(archivo, "rt", encoding="utf-8") as f:
        datos = json.load(f)
    log.info("Neo4j: restaurando %d nodos y %d relaciones",
             len(datos["nodos"]), len(datos["relaciones"]))

    def marca(texto):
        return "`" + texto.replace("`", "``") + "`"

    def cargar(tx):
        tx.run("MATCH (n) DETACH DELETE n")
        por_etiquetas = {}
        for n in datos["nodos"]:
            por_etiquetas.setdefault(tuple(n["etiquetas"]), []).append(
                {"rid": n["id"], "props": n["props"]})
        for etiquetas, filas in por_etiquetas.items():
            tx.run(f"UNWIND $filas AS f CREATE (n{''.join(':' + marca(e) for e in etiquetas)}) "
                   "SET n = f.props, n._rid = f.rid", filas=filas)
        por_tipo = {}
        for r in datos["relaciones"]:
            por_tipo.setdefault(r["tipo"], []).append(r)
        for tipo, filas in por_tipo.items():
            tx.run(f"UNWIND $filas AS f MATCH (a {{_rid: f.desde}}), (b {{_rid: f.hasta}}) "
                   f"CREATE (a)-[r:{marca(tipo)}]->(b) SET r = f.props", filas=filas)
        tx.run("MATCH (n) REMOVE n._rid")

    with GraphDatabase.driver(c["neo4j_uri"], auth=(usuario, clave)) as d:
        with d.session(database=c["neo4j_database"]) as s:
            s.execute_write(cargar)


# ---------------------------------------------------------------------------
# Comandos
# ---------------------------------------------------------------------------

def respaldar(c=None):
    c = c or cfg()
    log = _log(c["destino"])
    inicio = time.perf_counter()
    carpeta = c["destino"] / datetime.now().strftime("%Y%m%d_%H%M%S")
    carpeta.mkdir(parents=True)
    log.info("=== Respaldo %s ===", carpeta.name)
    try:
        manifiesto = {
            "fecha": datetime.now().isoformat(timespec="seconds"),
            "equipo": platform.node(),
            "postgres": respaldar_postgres(c, carpeta, log),
            "neo4j": respaldar_neo4j(c, carpeta, log),
        }
    except Exception:
        log.exception("El respaldo falló; se borra la carpeta incompleta %s", carpeta.name)
        shutil.rmtree(carpeta, ignore_errors=True)
        raise
    manifiesto["segundos"] = round(time.perf_counter() - inicio, 2)
    (carpeta / "manifiesto.json").write_text(json.dumps(manifiesto, indent=2, ensure_ascii=False),
                                             encoding="utf-8")
    log.info("Listo en %.1f s: %s (PostgreSQL %d KB, Neo4j %d nodos / %d relaciones)",
             manifiesto["segundos"], carpeta.name, manifiesto["postgres"]["bytes"] // 1024,
             manifiesto["neo4j"]["nodos"], manifiesto["neo4j"]["relaciones"])

    if c["copia"]:   # segunda copia, p. ej. una carpeta sincronizada con la nube
        shutil.copytree(carpeta, Path(c["copia"]) / carpeta.name)
        log.info("Copia adicional en %s", c["copia"])

    _rotar(c, log)
    return carpeta, manifiesto


def _rotar(c, log):
    """Conserva solo los N respaldos más recientes."""
    carpetas = sorted(p for p in c["destino"].iterdir() if p.is_dir() and p.name[:8].isdigit())
    for vieja in carpetas[:-c["retener"]]:
        shutil.rmtree(vieja)
        log.info("Rotación: se borró el respaldo viejo %s", vieja.name)


def listar(c=None):
    c = c or cfg()
    filas = []
    if not c["destino"].exists():
        return filas
    for p in sorted(c["destino"].iterdir(), reverse=True):
        m = p / "manifiesto.json"
        if m.exists():
            d = json.loads(m.read_text(encoding="utf-8"))
            filas.append({"carpeta": p.name, "fecha": d["fecha"], "segundos": d["segundos"],
                          "postgres_kb": d["postgres"]["bytes"] // 1024,
                          "neo4j_nodos": d["neo4j"]["nodos"],
                          "neo4j_relaciones": d["neo4j"]["relaciones"]})
    return filas


def verificar(carpeta, c=None):
    c = c or cfg()
    carpeta = c["destino"] / carpeta if not Path(carpeta).is_absolute() else Path(carpeta)
    m = json.loads((carpeta / "manifiesto.json").read_text(encoding="utf-8"))
    errores = []
    for parte in ("postgres", "neo4j"):
        archivo = carpeta / m[parte]["archivo"]
        if not archivo.exists():
            errores.append(f"falta {archivo.name}")
        elif _sha256(archivo) != m[parte]["sha256"]:
            errores.append(f"{archivo.name} no coincide con su huella SHA-256")
    return errores


def restaurar(carpeta, c=None, pg_usuario=None, pg_clave=None, neo_usuario=None, neo_clave=None):
    c = c or cfg()
    log = _log(c["destino"])
    carpeta = c["destino"] / carpeta if not Path(carpeta).is_absolute() else Path(carpeta)
    errores = verificar(carpeta, c)
    if errores:
        raise RuntimeError("El respaldo está dañado: " + "; ".join(errores))
    m = json.loads((carpeta / "manifiesto.json").read_text(encoding="utf-8"))
    restaurar_postgres(c, carpeta / m["postgres"]["archivo"], pg_usuario, pg_clave, log)
    restaurar_neo4j(c, carpeta / m["neo4j"]["archivo"], neo_usuario, neo_clave, log)
    log.info("Restauración de %s terminada", carpeta.name)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="comando", required=True)
    sub.add_parser("respaldar")
    sub.add_parser("listar")
    v = sub.add_parser("verificar")
    v.add_argument("carpeta")
    r = sub.add_parser("restaurar")
    r.add_argument("carpeta")
    r.add_argument("--pg-usuario", default=os.getenv("PG_ADMIN_USUARIO", "neondb_owner"))
    r.add_argument("--neo4j-usuario", default=os.getenv("NEO4J_USERNAME", "neo4j"))
    r.add_argument("--si", action="store_true",
                   help="no preguntar (GitHub Actions); contraseñas de PG_ADMIN_CLAVE y NEO4J_PASSWORD")
    a = p.parse_args()

    if a.comando == "respaldar":
        respaldar()
    elif a.comando == "listar":
        for f in listar():
            print(f"{f['carpeta']}  {f['fecha']}  {f['segundos']:>5} s  "
                  f"PG {f['postgres_kb']} KB  Neo4j {f['neo4j_nodos']} nodos/"
                  f"{f['neo4j_relaciones']} rel.")
    elif a.comando == "verificar":
        errores = verificar(a.carpeta)
        print("OK: el respaldo está completo." if not errores else "\n".join(errores))
        sys.exit(1 if errores else 0)
    elif a.comando == "restaurar":
        print(f"Esto REEMPLAZA los datos actuales con el respaldo {a.carpeta}.")
        if a.si:
            pg_clave, neo_clave = os.getenv("PG_ADMIN_CLAVE", ""), os.getenv("NEO4J_PASSWORD", "")
        else:
            if input("Escribe RESTAURAR para continuar: ") != "RESTAURAR":
                sys.exit("Cancelado.")
            pg_clave = getpass.getpass(f"Contraseña de {a.pg_usuario} en PostgreSQL: ")
            neo_clave = getpass.getpass(f"Contraseña de {a.neo4j_usuario} en Neo4j: ")
        restaurar(a.carpeta, pg_usuario=a.pg_usuario, pg_clave=pg_clave,
                  neo_usuario=a.neo4j_usuario, neo_clave=neo_clave)


if __name__ == "__main__":
    main()
