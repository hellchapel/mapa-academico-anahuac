"""
Consultas SQL (PostgreSQL): alumnos, profesores, catálogo de materias,
periodos, grupos, inscripciones, calificaciones y bitácora.

Todas usan parámetros (%s): psycopg los envía aparte del texto de la consulta,
así que no hay inyección de SQL.
"""

from mapa.conexion import ConflictoConcurrencia

# ---------------------------------------------------------------------------
# Alumnos (control optimista con la columna version)
# ---------------------------------------------------------------------------


def puede_ver_correos(s):
    return s.sql("SELECT has_column_privilege('academico.alumno', 'correo', 'SELECT') AS ok")[0]["ok"]


def listar_alumnos(s):
    columnas = "matricula, nombre, correo, carrera_clave, version" if puede_ver_correos(s) \
        else "matricula, nombre, NULL::text AS correo, carrera_clave, version"
    return s.sql(f"SELECT {columnas} FROM alumno ORDER BY nombre")


def crear_alumno(s, matricula, nombre, correo, carrera):
    s.sql("INSERT INTO alumno (matricula, nombre, correo, carrera_clave) VALUES (%s, %s, %s, %s)",
          (matricula, nombre, correo, carrera))


def actualizar_alumno(s, matricula, nombre, correo, version):
    n = s.sql("""UPDATE alumno SET nombre = %s, correo = %s, version = version + 1
                 WHERE matricula = %s AND version = %s""", (nombre, correo, matricula, version))
    if n == 0:
        raise ConflictoConcurrencia("Otro usuario modificó a este alumno mientras lo editabas. "
                                    "Recarga y vuelve a intentar.")


def eliminar_alumno(s, matricula):
    s.sql("DELETE FROM alumno WHERE matricula = %s", (matricula,))


# ---------------------------------------------------------------------------
# Profesores y materias (parte relacional; la parte de grafo está en grafo.py)
# ---------------------------------------------------------------------------


def listar_profesores(s):
    return s.sql("SELECT id, nombre, departamento, correo, version FROM profesor ORDER BY nombre")


def actualizar_profesor(s, id, nombre, departamento, correo, version):
    n = s.sql("""UPDATE profesor SET nombre = %s, departamento = %s, correo = %s,
                        version = version + 1
                 WHERE id = %s AND version = %s""",
              (nombre, departamento, correo or None, id, version))
    if n == 0:
        raise ConflictoConcurrencia("Otro usuario modificó a este profesor. Recarga y vuelve a intentar.")


def nombres_profesores(s):
    return {f["id"]: f["nombre"] for f in s.sql("SELECT id, nombre FROM profesor")}


# ---------------------------------------------------------------------------
# Periodos
# ---------------------------------------------------------------------------


def listar_periodos(s):
    return s.sql("SELECT id, nombre, fecha_inicio, fecha_fin, inscripciones_abiertas "
                 "FROM periodo ORDER BY fecha_inicio")


def periodo_actual(s):
    """El periodo con inscripciones abiertas; si no hay, el más reciente."""
    filas = s.sql("SELECT id, nombre, inscripciones_abiertas FROM periodo "
                  "ORDER BY inscripciones_abiertas DESC, fecha_inicio DESC LIMIT 1")
    return filas[0] if filas else None


def abrir_cerrar_periodo(s, periodo_id, abiertas):
    s.sql("UPDATE periodo SET inscripciones_abiertas = %s WHERE id = %s", (abiertas, periodo_id))


# ---------------------------------------------------------------------------
# Historial (calificaciones)
# ---------------------------------------------------------------------------


def aprobadas(s, matricula):
    """Usa el índice parcial ix_calificacion_aprobadas."""
    return [f["clave"] for f in s.sql("SELECT clave FROM materias_aprobadas(%s)", (matricula,))]


def kardex(s, matricula):
    return s.sql("""SELECT clave, materia, creditos, calificacion, aprobada, periodo, registrada_por
                    FROM v_kardex WHERE matricula = %s ORDER BY fecha, clave""", (matricula,))


def resumen_alumno(s, matricula):
    filas = s.sql("SELECT * FROM v_resumen_alumno WHERE matricula = %s", (matricula,))
    return filas[0] if filas else None


def guardar_calificacion(s, matricula, clave, periodo_id, calificacion):
    s.sql("""INSERT INTO calificacion (alumno_matricula, materia_clave, periodo_id, calificacion)
             VALUES (%s, %s, %s, %s)
             ON CONFLICT (alumno_matricula, materia_clave, periodo_id)
             DO UPDATE SET calificacion = EXCLUDED.calificacion,
                           registrada_por = session_user, fecha = now()""",
          (matricula, clave, periodo_id, calificacion))


def borrar_calificacion(s, matricula, clave, periodo_id):
    s.sql("DELETE FROM calificacion WHERE alumno_matricula = %s AND materia_clave = %s "
          "AND periodo_id = %s", (matricula, clave, periodo_id))


# ---------------------------------------------------------------------------
# Grupos e inscripciones
# ---------------------------------------------------------------------------


def grupos(s, periodo_id, materias=None):
    if materias is not None:
        return s.sql("""SELECT * FROM v_ocupacion_grupos
                        WHERE periodo = (SELECT nombre FROM periodo WHERE id = %s)
                          AND materia_clave = ANY(%s)
                        ORDER BY materia_clave, numero""", (periodo_id, list(materias)))
    return s.sql("""SELECT * FROM v_ocupacion_grupos
                    WHERE periodo = (SELECT nombre FROM periodo WHERE id = %s)
                    ORDER BY materia_clave, numero""", (periodo_id,))


def grupo(s, grupo_id):
    filas = s.sql("SELECT * FROM v_ocupacion_grupos WHERE id = %s", (grupo_id,))
    return filas[0] if filas else None


def actualizar_grupo(s, grupo_id, profesor_id, horario, salon, cupo_max, version):
    """Control optimista: si otro usuario guardó primero, version ya no coincide."""
    n = s.sql("""UPDATE grupo SET profesor_id = %s, horario = %s, salon = %s, cupo_max = %s,
                        version = version + 1
                 WHERE id = %s AND version = %s""",
              (profesor_id, horario, salon, cupo_max, grupo_id, version))
    if n == 0:
        raise ConflictoConcurrencia("Otro usuario modificó este grupo (o alguien se inscribió) "
                                    "mientras lo editabas. Recarga y vuelve a intentar.")


def crear_grupo(s, periodo_id, clave, numero, profesor_id, horario, salon, cupo_max):
    s.sql("""INSERT INTO grupo (periodo_id, materia_clave, numero, profesor_id, horario, salon, cupo_max)
             VALUES (%s, %s, %s, %s, %s, %s, %s)""",
          (periodo_id, clave, numero, profesor_id, horario, salon, cupo_max))


def inscripciones_alumno(s, matricula, periodo_id):
    return s.sql("""SELECT g.id AS grupo_id, g.materia_clave AS clave, m.nombre AS materia, g.numero,
                           g.horario, g.salon, i.fecha
                    FROM inscripcion i
                    JOIN grupo g   ON g.id = i.grupo_id
                    JOIN materia m ON m.clave = g.materia_clave
                    WHERE i.alumno_matricula = %s AND i.periodo_id = %s
                    ORDER BY g.materia_clave""", (matricula, periodo_id))


def alumnos_de_grupo(s, grupo_id):
    return s.sql("""SELECT a.matricula, a.nombre, i.fecha FROM inscripcion i
                    JOIN alumno a ON a.matricula = i.alumno_matricula
                    WHERE i.grupo_id = %s ORDER BY i.fecha""", (grupo_id,))


def inscribir(s, matricula, grupo_id):
    """Llama a la función del servidor, que bloquea la fila del grupo (FOR UPDATE)."""
    return s.sql("SELECT inscribir_alumno(%s, %s) AS libres", (matricula, grupo_id))[0]["libres"]


def dar_baja(s, matricula, grupo_id):
    s.sql("SELECT dar_baja(%s, %s)", (matricula, grupo_id))


# ---------------------------------------------------------------------------
# Bitácora
# ---------------------------------------------------------------------------


def bitacora(s, limite=50):
    return s.sql("""SELECT id, fecha, usuario, tabla, operacion,
                           coalesce(datos_despues, datos_antes) AS datos
                    FROM bitacora ORDER BY id DESC LIMIT %s""", (limite,))
