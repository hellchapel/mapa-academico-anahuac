"""
Genera los scripts de datos iniciales de ambas bases a partir de seed/datos.py:

  sql/03_postgres_datos_iniciales.sql
  neo4j/03_neo4j_datos_iniciales.cypher

  python -m seed.generar_scripts

Solo hace falta volver a correrlo si cambias seed/datos.py.
"""

import json
from pathlib import Path

from seed import datos as d

RAIZ = Path(__file__).resolve().parent.parent


def q(valor):
    """Literal SQL."""
    if valor is None:
        return "NULL"
    if isinstance(valor, bool):
        return "TRUE" if valor else "FALSE"
    if isinstance(valor, (int, float)):
        return f"{valor:g}"
    return "'" + str(valor).replace("'", "''") + "'"


def filas(tuplas):
    return ",\n".join("    (" + ", ".join(q(v) for v in t) + ")" for t in tuplas)


def sql():
    nombre = {c: n for c, n, _, _, _ in d.MATERIAS}
    partes = [
        "-- =============================================================================",
        "-- Mapa Académico · PostgreSQL",
        "-- 03_postgres_datos_iniciales.sql — datos de prueba (generado por",
        "-- seed/generar_scripts.py a partir de seed/datos.py; no editar a mano).",
        "--",
        "-- Se corre en el SQL Editor de Neon (base neondb), después del 01 y el 02.",
        "-- =============================================================================",
        "",
        "SET search_path = academico;",
        "BEGIN;",
        "",
        "TRUNCATE academico.inscripcion, academico.calificacion, academico.grupo, academico.alumno,",
        "         academico.profesor, academico.periodo, academico.materia, academico.carrera,",
        "         academico.bitacora RESTART IDENTITY CASCADE;",
        "",
        "INSERT INTO academico.carrera (clave, nombre, campus) VALUES",
        filas([(d.CARRERA["clave"], d.CARRERA["nombre"], d.CARRERA["campus"])]) + ";",
        "",
        "INSERT INTO academico.materia (clave, nombre, creditos) VALUES",
        filas([(c, n, float(cr)) for c, n, cr, _, _ in d.MATERIAS]) + ";",
        "",
        "INSERT INTO academico.periodo (nombre, fecha_inicio, fecha_fin, inscripciones_abiertas) VALUES",
        filas(d.PERIODOS) + ";",
        "",
        "INSERT INTO academico.profesor (id, nombre, departamento, correo) VALUES",
        filas([(i, n, dep, c) for i, n, dep, c, _ in d.PROFESORES]) + ";",
        "",
        "INSERT INTO academico.alumno (matricula, nombre, correo, carrera_clave) VALUES",
        filas([(m, n, c, d.CARRERA["clave"]) for m, n, c, _ in d.ALUMNOS]) + ";",
        "",
        "-- Historial académico",
        "INSERT INTO academico.calificacion (alumno_matricula, materia_clave, periodo_id, calificacion)",
        "SELECT v.matricula, v.clave, p.id, v.calificacion",
        "FROM (VALUES",
        filas([(m, c, float(cal), per) for m, _, _, h in d.ALUMNOS for c, cal, per in h]),
        ") AS v(matricula, clave, calificacion, periodo)",
        "JOIN academico.periodo p ON p.nombre = v.periodo;",
        "",
        f"-- Grupos del periodo {d.PERIODO_ACTUAL}",
        "INSERT INTO academico.grupo (periodo_id, materia_clave, numero, profesor_id, horario, salon, cupo_max)",
        "SELECT p.id, v.clave, v.numero, v.profesor, v.horario, v.salon, v.cupo",
        "FROM (VALUES",
        filas(d.GRUPOS),
        ") AS v(clave, numero, profesor, horario, salon, cupo)",
        f"JOIN academico.periodo p ON p.nombre = {q(d.PERIODO_ACTUAL)};",
        "",
        f"-- Grupo de demostración de concurrencia: {nombre[d.GRUPO_DEMO[0]]},",
        f"-- grupo {d.GRUPO_DEMO[1]}, con cupo de {d.GRUPO_DEMO[5]} lugar.",
        "",
        "-- Algunas inscripciones ya hechas (por la función, igual que en la app).",
        "SELECT academico.inscribir_alumno('00420002', g.id)",
        "FROM academico.grupo g JOIN academico.periodo p ON p.id = g.periodo_id",
        f"WHERE p.nombre = {q(d.PERIODO_ACTUAL)} AND g.numero = 1",
        "  AND g.materia_clave IN (SELECT clave FROM academico.materia WHERE nombre IN",
        "      ('Lenguajes orientados a objetos', 'Probabilidad y estadística', 'Cálculo diferencial'));",
        "",
        "COMMIT;",
        "",
        "SELECT 'materias' AS tabla, count(*) FROM academico.materia UNION ALL",
        "SELECT 'profesores', count(*) FROM academico.profesor UNION ALL",
        "SELECT 'alumnos', count(*) FROM academico.alumno UNION ALL",
        "SELECT 'periodos', count(*) FROM academico.periodo UNION ALL",
        "SELECT 'calificaciones', count(*) FROM academico.calificacion UNION ALL",
        "SELECT 'grupos', count(*) FROM academico.grupo UNION ALL",
        "SELECT 'inscripciones', count(*) FROM academico.inscripcion;",
        "",
    ]
    return "\n".join(partes)


def cy(valor):
    """Literal Cypher: cadenas, números, listas y mapas {llave: valor}."""
    if isinstance(valor, dict):
        return "{" + ", ".join(f"{k}: {cy(v)}" for k, v in valor.items()) + "}"
    if isinstance(valor, list):
        return "[" + ", ".join(cy(v) for v in valor) + "]"
    return json.dumps(valor, ensure_ascii=False)


def cypher():
    materias = [dict(clave=c, nombre=n, creditos=float(cr), semestre=s)
                for c, n, cr, s, _ in d.MATERIAS]
    pares = [[c, p] for c, _, _, _, pres in d.MATERIAS for p in pres]
    profesores = [dict(id=i, materias=ms) for i, _, _, _, ms in d.PROFESORES]
    carrera = d.CARRERA
    return f"""// =============================================================================
// Mapa Académico · Neo4j
// 03_neo4j_datos_iniciales.cypher — plan de estudios y seriación (generado por
// seed/generar_scripts.py a partir de seed/datos.py; no editar a mano).
//
//   Se pega completo en Query de AuraDB (console.neo4j.io) y se ejecuta.
// =============================================================================

// Borra lo que hubiera en la instancia (por ejemplo, los datos del parcial 2).
MATCH (n) DETACH DELETE n;

MERGE (c:Carrera {{clave: {cy(carrera['clave'])}}})
SET c.nombre = {cy(carrera['nombre'])}, c.campus = {cy(carrera['campus'])};

MATCH (c:Carrera {{clave: {cy(carrera['clave'])}}})
UNWIND {cy(materias)} AS fila
MERGE (m:Materia {{clave: fila.clave}})
SET m.nombre = fila.nombre, m.creditos = fila.creditos, m.version = 0
MERGE (c)-[i:INCLUYE]->(m)
SET i.semestre = fila.semestre;

UNWIND {cy(pares)} AS par
MATCH (m:Materia {{clave: par[0]}}), (pre:Materia {{clave: par[1]}})
MERGE (m)-[:REQUIERE]->(pre);

UNWIND {cy(profesores)} AS fila
MERGE (p:Profesor {{id: fila.id}})
WITH p, fila
UNWIND fila.materias AS clave
MATCH (m:Materia {{clave: clave}})
MERGE (p)-[:PUEDE_IMPARTIR]->(m);

MATCH (n) RETURN labels(n)[0] AS etiqueta, count(*) AS total ORDER BY etiqueta;
"""


def main():
    (RAIZ / "sql" / "03_postgres_datos_iniciales.sql").write_text(sql(), encoding="utf-8")
    (RAIZ / "neo4j" / "03_neo4j_datos_iniciales.cypher").write_text(cypher(), encoding="utf-8")
    print("Generados sql/03_postgres_datos_iniciales.sql y neo4j/03_neo4j_datos_iniciales.cypher")


if __name__ == "__main__":
    main()
