"""
Demostraciones de concurrencia para el video.

Cada demo lanza varios hilos que hacen la misma operación AL MISMO TIEMPO
(arrancan juntos con una barrera). Cada hilo usa su propia conexión, igual que
si fueran usuarios distintos en computadoras distintas.
"""

import threading
import time
from concurrent.futures import ThreadPoolExecutor

from mapa import grafo, relacional, servicios
from mapa.conexion import ConflictoConcurrencia, PermisoDenegado, ReglaNegocio


def _en_paralelo(tareas):
    """tareas: lista de (etiqueta, función). Regresa una fila por tarea con el
    resultado y los tiempos medidos desde el arranque común."""
    barrera = threading.Barrier(len(tareas))
    inicio = {}

    def correr(etiqueta, funcion):
        barrera.wait()
        t0 = inicio.setdefault("t0", time.perf_counter())
        try:
            detalle = funcion()
            ok = True
        except Exception as e:  # noqa: BLE001 — queremos mostrar cualquier rechazo
            detalle, ok = mensaje(e), False
        return {"quien": etiqueta, "resultado": "✅ Aceptada" if ok else "⛔ Rechazada",
                "detalle": "" if detalle is None else str(detalle),
                "termino_en_ms": round((time.perf_counter() - t0) * 1000)}

    with ThreadPoolExecutor(max_workers=len(tareas)) as ex:
        futuros = [ex.submit(correr, e, f) for e, f in tareas]
        filas = [f.result() for f in futuros]
    return sorted(filas, key=lambda f: f["termino_en_ms"])


# ---------------------------------------------------------------------------
# 1) PostgreSQL · varios alumnos por el último lugar de un grupo
# ---------------------------------------------------------------------------

def ultimo_lugar(s, grupo_id, matriculas):
    """Cada alumno intenta inscribirse en el mismo grupo al mismo tiempo.
    inscribir_alumno() hace SELECT ... FOR UPDATE sobre el grupo: las
    transacciones pasan una por una, y solo entran tantas como lugares haya."""
    antes = relacional.grupo(s, grupo_id)
    filas = _en_paralelo([
        (m, lambda m=m: f"quedan {servicios.inscribir(s, m, grupo_id)} lugares")
        for m in matriculas
    ])
    despues = relacional.grupo(s, grupo_id)
    return antes, filas, despues


# ---------------------------------------------------------------------------
# 2) PostgreSQL · dos coordinadores editan el mismo grupo (control optimista)
# ---------------------------------------------------------------------------

def edicion_simultanea(s, grupo_id, salon_a, salon_b):
    """Los dos leen el grupo (misma versión) y luego guardan cambios distintos.
    Sin control, el segundo borraría el cambio del primero sin saberlo
    ("actualización perdida"). Con la columna version, el segundo es rechazado."""
    g = relacional.grupo(s, grupo_id)
    v = g["version"]
    profesor_id = s.sql("SELECT profesor_id FROM grupo WHERE id = %s", (grupo_id,))[0]["profesor_id"]

    def guardar(salon):
        relacional.actualizar_grupo(s, grupo_id, profesor_id, g["horario"], salon, g["cupo_max"], v)
        return f"salón → {salon}"

    filas = _en_paralelo([("Coordinador A", lambda: guardar(salon_a)),
                          ("Coordinador B", lambda: guardar(salon_b))])
    return g, filas, relacional.grupo(s, grupo_id)


# ---------------------------------------------------------------------------
# 3) Neo4j · dos usuarios crean seriaciones opuestas (A→B y B→A)
# ---------------------------------------------------------------------------

def seriacion_cruzada(s, a, b, con_control=True, pausa=1.0):
    """Usuario 1 agrega "a requiere b"; usuario 2, "b requiere a", al mismo tiempo.
    Sin control, los dos revisan, no ven ciclo y los dos escriben: queda una
    seriación circular. Con control (candados dentro de la transacción), el
    segundo espera, ve el cambio del primero y se rechaza."""
    agregar = grafo.agregar_prerrequisito if con_control else grafo.agregar_prerrequisito_sin_control
    filas = _en_paralelo([
        (f"Usuario 1: {a} requiere {b}", lambda: agregar(s, a, b, pausa)),
        (f"Usuario 2: {b} requiere {a}", lambda: agregar(s, b, a, pausa)),
    ])
    ciclo = grafo.hay_camino(s, a, b) and grafo.hay_camino(s, b, a)
    return filas, ciclo


def limpiar_seriacion_cruzada(s, a, b):
    grafo.quitar_prerrequisito(s, a, b)
    grafo.quitar_prerrequisito(s, b, a)


# ---------------------------------------------------------------------------

def mensaje(e):
    """Texto entendible para cualquier error que regresen las bases."""
    import psycopg
    from neo4j.exceptions import ConstraintError, Forbidden, Neo4jError

    if isinstance(e, (ReglaNegocio, ConflictoConcurrencia, PermisoDenegado)):
        return str(e)
    if isinstance(e, psycopg.errors.InsufficientPrivilege):
        return f"PostgreSQL negó el permiso: {e.diag.message_primary}"
    if isinstance(e, psycopg.errors.LockNotAvailable):
        return "PostgreSQL: el registro está bloqueado por otra transacción (se esperó 5 s)."
    if isinstance(e, psycopg.errors.UniqueViolation):
        return f"PostgreSQL: ya existe un registro con esos datos ({e.diag.constraint_name})."
    if isinstance(e, psycopg.errors.ForeignKeyViolation):
        return ("PostgreSQL: el registro está relacionado con otros datos "
                f"({e.diag.constraint_name}) y no se puede borrar o no existe.")
    if isinstance(e, psycopg.errors.CheckViolation):
        return f"PostgreSQL: dato fuera de las reglas ({e.diag.constraint_name})."
    if isinstance(e, psycopg.Error) and e.sqlstate and e.sqlstate.startswith("MA"):
        return e.diag.message_primary
    if isinstance(e, psycopg.Error):
        return f"PostgreSQL: {e.diag.message_primary or e}"
    if isinstance(e, Forbidden):
        return f"Neo4j negó el permiso: {e.message}"
    if isinstance(e, ConstraintError):
        return f"Neo4j: ya existe un nodo con esa clave ({e.message})."
    if isinstance(e, Neo4jError):
        return f"Neo4j: {e.message}"
    return str(e)
