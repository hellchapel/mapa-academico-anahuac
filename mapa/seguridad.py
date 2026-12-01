"""
Prueba de permisos: intenta una lista de operaciones con el usuario conectado
y muestra cuáles acepta y cuáles rechaza cada base.

En PostgreSQL cada intento corre dentro de una transacción que SIEMPRE se
deshace (ROLLBACK), así que la prueba no cambia ningún dato: lo que se ve es la
decisión de PostgreSQL. En Neo4j (AuraDB Free, sin roles propios) se muestra la
decisión de la tabla de permisos del grafo que aplica la app.
"""

import psycopg
from neo4j.exceptions import Forbidden, Neo4jError

PRUEBAS_SQL = [
    ("Leer alumnos (matrícula y nombre)", "SELECT matricula, nombre FROM alumno LIMIT 1"),
    ("Leer correos de alumnos", "SELECT correo FROM alumno LIMIT 1"),
    ("Registrar un alumno",
     "INSERT INTO alumno (matricula, nombre, correo, carrera_clave) "
     "VALUES ('99999999', 'Prueba', 'prueba@ejemplo.edu.mx', (SELECT min(clave) FROM carrera))"),
    ("Registrar una calificación",
     "INSERT INTO calificacion (alumno_matricula, materia_clave, periodo_id, calificacion) "
     "SELECT (SELECT min(matricula) FROM alumno), (SELECT min(clave) FROM materia), "
     "(SELECT max(id) FROM periodo), 8 ON CONFLICT DO NOTHING"),
    ("Cambiar 'inscritos' de un grupo a mano",
     "UPDATE grupo SET inscritos = 0 WHERE id = (SELECT min(id) FROM grupo)"),
    ("Insertar una inscripción sin pasar por la función",
     "INSERT INTO inscripcion SELECT (SELECT min(matricula) FROM alumno), g.id, g.periodo_id, "
     "g.materia_clave FROM grupo g ORDER BY g.id DESC LIMIT 1"),
    ("Borrar calificaciones", "DELETE FROM calificacion WHERE false"),
    ("Borrar una materia", "DELETE FROM materia WHERE clave = (SELECT max(clave) FROM materia)"),
    ("Abrir o cerrar un periodo", "UPDATE periodo SET inscripciones_abiertas = inscripciones_abiertas"),
    ("Ver la bitácora", "SELECT * FROM bitacora LIMIT 1"),
    ("Borrar la bitácora", "DELETE FROM bitacora"),
]

# AuraDB Free no tiene roles propios: en Neo4j la decisión la toma la app con
# PERMISOS_GRAFO (mapa/conexion.py). La lectura sí se ejecuta de verdad.
PRUEBAS_GRAFO = [
    ("Leer materias y seriación", "leer"),
    ("Crear una materia (nodo)", "crear_materia"),
    ("Editar una materia", "editar_materia"),
    ("Agregar o quitar un prerrequisito (relación)", "seriacion"),
    ("Asignar materias a un profesor", "imparte"),
    ("Borrar un profesor", "borrar_profesor"),
    ("Borrar una materia", "borrar_materia"),
]

ACEPTADA = "✅ Permitida"
RECHAZADA = "⛔ Sin permiso"
OTRA = "⚠️ Permitida, pero la detuvo una regla de integridad"


def _probar_sql(s, sentencia):
    try:
        with s.pool.connection() as conn:
            with conn.transaction(force_rollback=True):
                conn.execute(sentencia)
        return ACEPTADA, ""
    except psycopg.errors.InsufficientPrivilege as e:
        return RECHAZADA, e.diag.message_primary
    except psycopg.Error as e:
        return OTRA, e.diag.message_primary or str(e)


def _probar_grafo(s, permiso):
    if permiso == "leer":
        try:
            s.leer("MATCH (m:Materia)-[:REQUIERE]->() RETURN m.clave LIMIT 1")
            return ACEPTADA, "consulta ejecutada en AuraDB"
        except (Forbidden, Neo4jError) as e:
            return RECHAZADA, e.message
    if s.puede(permiso):
        return ACEPTADA, "permitido por la tabla de permisos del grafo"
    return RECHAZADA, f"la app lo bloquea para {s.rol} (AuraDB Free no tiene roles propios)"


def matriz_permisos(s):
    filas = []
    for etiqueta, sentencia in PRUEBAS_SQL:
        resultado, detalle = _probar_sql(s, sentencia)
        filas.append({"base": "PostgreSQL", "operacion": etiqueta, "resultado": resultado,
                      "detalle": detalle})
    for etiqueta, permiso in PRUEBAS_GRAFO:
        resultado, detalle = _probar_grafo(s, permiso)
        filas.append({"base": "Neo4j", "operacion": etiqueta, "resultado": resultado,
                      "detalle": detalle})
    return filas
