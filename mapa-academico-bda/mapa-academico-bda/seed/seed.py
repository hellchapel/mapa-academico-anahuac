"""
Alternativa a pegar los scripts en Query de AuraDB: ejecuta los .cypher de la
carpeta neo4j/ desde Python (por ejemplo, en un Codespace).

  python -m seed.seed                 01 (restricciones e índices) + 03 (datos)
  python -m seed.seed --solo 03       solo un script

Usa NEO4J_URI, NEO4J_USERNAME y NEO4J_PASSWORD de las variables de entorno.
El 02 (roles) no corre en AuraDB Free; ver el encabezado de ese script.
"""

import argparse
import getpass
import os
import re
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase

load_dotenv()
CARPETA = Path(__file__).resolve().parent.parent / "neo4j"


def sentencias(texto):
    """Divide un script en (base, sentencia) respetando las líneas ':use base'."""
    base = None
    actual = []
    for linea in texto.splitlines():
        limpia = linea.strip()
        if limpia.startswith("//") or not limpia:
            continue
        if limpia.startswith(":use"):
            base = limpia.split()[1].rstrip(";")
            continue
        actual.append(linea)
        if limpia.endswith(";"):
            yield base, "\n".join(actual).rstrip().rstrip(";")
            actual = []
    if actual:
        yield base, "\n".join(actual)


def ejecutar(driver, archivo):
    print(f"--- {archivo.name}")
    for base, s in sentencias(archivo.read_text(encoding="utf-8")):
        registros, resumen, _ = driver.execute_query(s, database_=base)
        resumen_corto = re.sub(r"\s+", " ", s)[:70]
        cambios = {k: v for k, v in resumen.counters.__dict__.items() if v and not k.startswith("_")}
        print(f"[{base}] {resumen_corto}...  {cambios or ''}")
        for r in registros[:12]:
            print("     ", dict(r))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--solo", help="número del script a correr: 01, 02 o 03")
    a = p.parse_args()

    uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    usuario = os.getenv("NEO4J_USERNAME", "neo4j")
    clave = os.getenv("NEO4J_PASSWORD") or getpass.getpass(f"Contraseña de {usuario} en {uri}: ")
    numeros = [a.solo] if a.solo else ["01", "03"]
    with GraphDatabase.driver(uri, auth=(usuario, clave)) as driver:
        driver.verify_connectivity()
        for n in numeros:
            ejecutar(driver, next(CARPETA.glob(f"{n}_*.cypher")))
    print("Listo.")


if __name__ == "__main__":
    main()
