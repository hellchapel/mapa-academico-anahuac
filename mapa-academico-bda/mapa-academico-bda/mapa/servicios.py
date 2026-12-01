"""
Operaciones que tocan LAS DOS bases.

PostgreSQL y Neo4j no comparten transacciones, así que la app las coordina:

  1. Abre la transacción de PostgreSQL y hace sus cambios (sin commit).
  2. Ejecuta la transacción de Neo4j (todo o nada; hace commit al terminar).
  3. Si Neo4j falló, PostgreSQL hace ROLLBACK: no queda nada a medias.
  4. Si Neo4j salió bien, PostgreSQL hace COMMIT. Si ese COMMIT fallara
     (caso muy raro), se ejecuta una acción de compensación en Neo4j que
     deshace lo que se escribió ahí.

Las validaciones que necesitan datos de las dos bases (por ejemplo, revisar la
seriación en el grafo antes de inscribir en PostgreSQL) también viven aquí.
"""

from mapa import grafo, relacional
from mapa.conexion import ReglaNegocio


def _en_ambas(s, cambios_sql, cambios_grafo, compensar_grafo):
    """cambios_sql(conn) · cambios_grafo(tx) · compensar_grafo(tx)"""
    grafo_listo = False
    try:
        with s.transaccion_sql() as conn:
            cambios_sql(conn)                    # 1) PostgreSQL, sin commit todavía
            s.tx_grafo(cambios_grafo)            # 2) Neo4j, commit propio
            grafo_listo = True
        # 4) al salir del bloque PostgreSQL hace COMMIT
    except Exception:
        if grafo_listo:                          # falló el COMMIT de PostgreSQL
            s.tx_grafo(compensar_grafo)
        raise                                    # 3) si falló Neo4j, ya hubo ROLLBACK


# ---------------------------------------------------------------------------
# Materias (catálogo en PostgreSQL + nodo y seriación en Neo4j)
# ---------------------------------------------------------------------------


def crear_materia(s, carrera, clave, nombre, creditos, semestre, prerrequisitos):
    s.exigir("crear_materia")
    _en_ambas(
        s,
        lambda conn: conn.execute(
            "INSERT INTO materia (clave, nombre, creditos) VALUES (%s, %s, %s)",
            (clave, nombre, creditos)),
        lambda tx: grafo.tx_crear_materia(tx, carrera, clave, nombre, creditos, semestre,
                                          prerrequisitos),
        lambda tx: grafo.tx_eliminar_materia(tx, clave),
    )


def actualizar_materia(s, carrera, clave, nombre, creditos, semestre, version):
    s.exigir("editar_materia")
    anterior = s.sql("SELECT nombre, creditos FROM materia WHERE clave = %s", (clave,))[0]
    _en_ambas(
        s,
        lambda conn: conn.execute("UPDATE materia SET nombre = %s, creditos = %s WHERE clave = %s",
                                  (nombre, creditos, clave)),
        lambda tx: grafo.tx_actualizar_materia(tx, carrera, clave, nombre, creditos, semestre,
                                               version),
        lambda tx: tx.run("MATCH (m:Materia {clave: $clave}) "
                          "SET m.nombre = $nombre, m.creditos = $creditos",
                          clave=clave, nombre=anterior["nombre"],
                          creditos=float(anterior["creditos"])),
    )


def eliminar_materia(s, clave):
    """Solo el admin tiene permiso en ambas bases. PostgreSQL la rechaza si ya
    tiene grupos o calificaciones (llaves foráneas). Primero decide PostgreSQL
    (su permiso real); el permiso del grafo se revisa al llegar a Neo4j."""
    respaldo = s.leer("""
        MATCH (c:Carrera)-[i:INCLUYE]->(m:Materia {clave: $clave})
        OPTIONAL MATCH (m)-[:REQUIERE]->(pre:Materia)
        OPTIONAL MATCH (dep:Materia)-[:REQUIERE]->(m)
        OPTIONAL MATCH (p:Profesor)-[:PUEDE_IMPARTIR]->(m)
        RETURN c.clave AS carrera, m.nombre AS nombre, m.creditos AS creditos,
               i.semestre AS semestre, collect(DISTINCT pre.clave) AS pres,
               collect(DISTINCT dep.clave) AS deps, collect(DISTINCT p.id) AS profs
    """, dict(clave=clave))[0]

    def restaurar(tx):
        grafo.tx_crear_materia(tx, respaldo["carrera"], clave, respaldo["nombre"],
                               respaldo["creditos"], respaldo["semestre"], respaldo["pres"])
        tx.run("""MATCH (m:Materia {clave: $clave})
                  UNWIND $deps AS d MATCH (dep:Materia {clave: d}) MERGE (dep)-[:REQUIERE]->(m)""",
               clave=clave, deps=respaldo["deps"])
        tx.run("""MATCH (m:Materia {clave: $clave})
                  UNWIND $profs AS p MATCH (pr:Profesor {id: p}) MERGE (pr)-[:PUEDE_IMPARTIR]->(m)""",
               clave=clave, profs=respaldo["profs"])

    _en_ambas(
        s,
        lambda conn: conn.execute("DELETE FROM materia WHERE clave = %s", (clave,)),
        lambda tx: (s.exigir("borrar_materia"), grafo.tx_eliminar_materia(tx, clave)),
        restaurar,
    )


# ---------------------------------------------------------------------------
# Profesores (datos en PostgreSQL + nodo con PUEDE_IMPARTIR en Neo4j)
# ---------------------------------------------------------------------------


def crear_profesor(s, id, nombre, departamento, correo):
    s.exigir("crear_profesor")
    _en_ambas(
        s,
        lambda conn: conn.execute(
            "INSERT INTO profesor (id, nombre, departamento, correo) VALUES (%s, %s, %s, %s)",
            (id, nombre, departamento, correo or None)),
        lambda tx: grafo.tx_crear_profesor(tx, id),
        lambda tx: grafo.tx_eliminar_profesor(tx, id),
    )


def eliminar_profesor(s, id):
    s.exigir("borrar_profesor")
    materias = grafo.materias_por_profesor(s).get(id, [])

    def restaurar(tx):
        grafo.tx_crear_profesor(tx, id)
        tx.run("MATCH (p:Profesor {id: $id}) UNWIND $ms AS c MATCH (m:Materia {clave: c}) "
               "MERGE (p)-[:PUEDE_IMPARTIR]->(m)", id=id, ms=materias)

    _en_ambas(
        s,
        lambda conn: conn.execute("DELETE FROM profesor WHERE id = %s", (id,)),
        lambda tx: grafo.tx_eliminar_profesor(tx, id),
        restaurar,
    )


# ---------------------------------------------------------------------------
# Inscripción y calificaciones (validan con el grafo, escriben en PostgreSQL)
# ---------------------------------------------------------------------------


def validar_seriacion(s, matricula, clave):
    aprobadas = relacional.aprobadas(s, matricula)
    if clave in aprobadas:
        raise ReglaNegocio("El alumno ya aprobó esa materia.")
    faltan = grafo.prerrequisitos_faltantes(s, clave, aprobadas)
    if faltan:
        raise ReglaNegocio("Le faltan prerrequisitos: "
                           + ", ".join(f"{f['clave']} · {f['nombre']}" for f in faltan))


def inscribir(s, matricula, grupo_id):
    """1) Neo4j: ¿cumple la seriación?  2) PostgreSQL: inscribir_alumno(),
    que bloquea el grupo y revisa el cupo. Regresa los lugares que quedan."""
    g = relacional.grupo(s, grupo_id)
    if g is None:
        raise ReglaNegocio("Ese grupo no existe.")
    validar_seriacion(s, matricula, g["materia_clave"])
    return relacional.inscribir(s, matricula, grupo_id)


def registrar_calificacion(s, matricula, clave, periodo_id, calificacion):
    """Una calificación aprobatoria solo se acepta si la seriación se cumple."""
    if calificacion >= 6:
        faltan = grafo.prerrequisitos_faltantes(s, clave, relacional.aprobadas(s, matricula))
        if faltan:
            raise ReglaNegocio("No se puede aprobar: faltan prerrequisitos → "
                               + ", ".join(f["nombre"] for f in faltan))
    relacional.guardar_calificacion(s, matricula, clave, periodo_id, calificacion)


# ---------------------------------------------------------------------------
# Grupos (profesor validado con el grafo)
# ---------------------------------------------------------------------------


def _validar_profesor(s, profesor_id, clave):
    if profesor_id and profesor_id not in grafo.profesores_de_materia(s, clave):
        raise ReglaNegocio(f"Ese profesor no tiene registrada {clave} como materia que puede impartir.")


def crear_grupo(s, periodo_id, clave, numero, profesor_id, horario, salon, cupo_max):
    _validar_profesor(s, profesor_id, clave)
    relacional.crear_grupo(s, periodo_id, clave, numero, profesor_id, horario, salon, cupo_max)


def actualizar_grupo(s, grupo_id, profesor_id, horario, salon, cupo_max, version):
    g = relacional.grupo(s, grupo_id)
    _validar_profesor(s, profesor_id, g["materia_clave"])
    relacional.actualizar_grupo(s, grupo_id, profesor_id, horario, salon, cupo_max, version)
