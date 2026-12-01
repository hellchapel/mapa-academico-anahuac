"""
Consultas Cypher (Neo4j): plan de estudios, seriación y quién puede impartir qué.

Cambio respecto al proyecto del parcial 2: el historial del alumno ya no es la
relación APROBO del grafo; vive en PostgreSQL (tabla calificacion). Las
consultas que dependen de él reciben la lista de materias aprobadas como
parámetro ($aprobadas), que la app obtiene con una consulta SQL indexada.

Todas usan parámetros ($clave, $aprobadas, ...): el motor reutiliza el plan
de ejecución y no hay inyección de Cypher.
"""

import time

from mapa.conexion import ConflictoConcurrencia, ReglaNegocio

# ---------------------------------------------------------------------------
# Lecturas
# ---------------------------------------------------------------------------

LISTAR_MATERIAS = """
MATCH (:Carrera {clave: $carrera})-[i:INCLUYE]->(m:Materia)
OPTIONAL MATCH (m)-[:REQUIERE]->(pre:Materia)
RETURN m.clave AS clave, m.nombre AS nombre, m.creditos AS creditos,
       i.semestre AS semestre, collect(pre.clave) AS prerrequisitos,
       coalesce(m.version, 0) AS version
ORDER BY semestre, clave
"""

AVANCE = """
MATCH (:Carrera {clave: $carrera})-[i:INCLUYE]->(m:Materia)
WITH i.semestre AS semestre, m, m.clave IN $aprobadas AS ok
RETURN semestre,
       count(m) AS materias,
       sum(CASE WHEN ok THEN 1 ELSE 0 END) AS aprobadas,
       sum(m.creditos) AS creditos,
       sum(CASE WHEN ok THEN m.creditos ELSE 0 END) AS creditos_aprobados
ORDER BY semestre
"""

# ¿Qué puedo tomar? Materias no aprobadas cuyos prerrequisitos directos están
# todos en $aprobadas, con los profesores que las pueden impartir.
DISPONIBLES = """
MATCH (:Carrera {clave: $carrera})-[i:INCLUYE]->(m:Materia)
WHERE NOT m.clave IN $aprobadas
OPTIONAL MATCH (m)-[:REQUIERE]->(pre:Materia)
WITH m, i, collect(pre.clave) AS pres
WHERE all(p IN pres WHERE p IN $aprobadas)
OPTIONAL MATCH (prof:Profesor)-[:PUEDE_IMPARTIR]->(m)
RETURN m.clave AS clave, m.nombre AS nombre, m.creditos AS creditos,
       i.semestre AS semestre, collect(prof.id) AS profesores
ORDER BY semestre, clave
"""

PRERREQUISITOS_FALTANTES = """
MATCH (:Materia {clave: $clave})-[:REQUIERE]->(pre:Materia)
WHERE NOT pre.clave IN $aprobadas
RETURN pre.clave AS clave, pre.nombre AS nombre
"""

CADENA_PRERREQUISITOS = """
MATCH camino = (:Materia {clave: $clave})-[:REQUIERE*1..]->(pre:Materia)
WITH pre, min(length(camino)) AS nivel
RETURN pre.clave AS clave, pre.nombre AS nombre, nivel, pre.clave IN $aprobadas AS aprobada
ORDER BY nivel, clave
"""

# Ruta crítica: la cadena más larga de materias pendientes encadenadas por
# seriación. Su longitud es el mínimo de semestres que le faltan al alumno.
RUTA_CRITICA = """
MATCH (:Carrera {clave: $carrera})-[:INCLUYE]->(tope:Materia)
WHERE NOT tope.clave IN $aprobadas
MATCH camino = (tope)-[:REQUIERE*0..]->(:Materia)
WHERE all(n IN nodes(camino) WHERE NOT n.clave IN $aprobadas)
RETURN [n IN reverse(nodes(camino)) | n.nombre] AS cadena,
       length(camino) + 1 AS semestres_minimos
ORDER BY semestres_minimos DESC
LIMIT 1
"""

RUTA_ENTRE_MATERIAS = """
MATCH (meta:Materia {clave: $meta}), (origen:Materia {clave: $origen})
MATCH camino = shortestPath((meta)-[:REQUIERE*]->(origen))
RETURN [n IN reverse(nodes(camino)) | n.clave + ' · ' + n.nombre] AS ruta,
       length(camino) AS saltos
"""

PROFESORES_DE_MATERIA = """
MATCH (p:Profesor)-[:PUEDE_IMPARTIR]->(:Materia {clave: $clave})
RETURN p.id AS id ORDER BY id
"""

MATERIAS_POR_PROFESOR = """
MATCH (p:Profesor)
OPTIONAL MATCH (p)-[:PUEDE_IMPARTIR]->(m:Materia)
RETURN p.id AS id, collect(m.clave) AS materias
"""

HAY_CAMINO = """
MATCH (a:Materia {clave: $desde}), (b:Materia {clave: $hasta})
RETURN EXISTS { (a)-[:REQUIERE*1..]->(b) } AS hay
"""


def listar_materias(s, carrera):
    return s.leer(LISTAR_MATERIAS, dict(carrera=carrera))


def avance(s, carrera, aprobadas):
    filas = s.leer(AVANCE, dict(carrera=carrera, aprobadas=aprobadas))
    total = sum(f["creditos"] for f in filas)
    hechos = sum(f["creditos_aprobados"] for f in filas)
    return {
        "por_semestre": filas,
        "creditos_total": total,
        "creditos_aprobados": hechos,
        "porcentaje": round(100 * hechos / total, 1) if total else 0.0,
        "materias_total": sum(f["materias"] for f in filas),
        "materias_aprobadas": sum(f["aprobadas"] for f in filas),
    }


def disponibles(s, carrera, aprobadas):
    return s.leer(DISPONIBLES, dict(carrera=carrera, aprobadas=aprobadas))


def prerrequisitos_faltantes(s, clave, aprobadas):
    return s.leer(PRERREQUISITOS_FALTANTES, dict(clave=clave, aprobadas=aprobadas))


def cadena_prerrequisitos(s, clave, aprobadas):
    return s.leer(CADENA_PRERREQUISITOS, dict(clave=clave, aprobadas=aprobadas))


def ruta_critica(s, carrera, aprobadas):
    filas = s.leer(RUTA_CRITICA, dict(carrera=carrera, aprobadas=aprobadas))
    return filas[0] if filas else {"cadena": [], "semestres_minimos": 0}


def ruta_entre_materias(s, origen, meta):
    filas = s.leer(RUTA_ENTRE_MATERIAS, dict(origen=origen, meta=meta))
    return filas[0] if filas else None


def profesores_de_materia(s, clave):
    return [f["id"] for f in s.leer(PROFESORES_DE_MATERIA, dict(clave=clave))]


def materias_por_profesor(s):
    return {f["id"]: f["materias"] for f in s.leer(MATERIAS_POR_PROFESOR)}


def hay_camino(s, desde, hasta):
    return s.leer(HAY_CAMINO, dict(desde=desde, hasta=hasta))[0]["hay"]


# ---------------------------------------------------------------------------
# Escrituras (funciones de transacción: reciben `tx` y corren dentro de
# sesion.tx_grafo, todo o nada)
# ---------------------------------------------------------------------------

def tx_crear_materia(tx, carrera, clave, nombre, creditos, semestre, prerrequisitos):
    tx.run("""
        MATCH (c:Carrera {clave: $carrera})
        CREATE (m:Materia {clave: $clave, nombre: $nombre, creditos: $creditos, version: 0})
        CREATE (c)-[:INCLUYE {semestre: $semestre}]->(m)
    """, carrera=carrera, clave=clave, nombre=nombre, creditos=float(creditos),
           semestre=int(semestre))
    if prerrequisitos:
        tx.run("""
            MATCH (m:Materia {clave: $clave})
            UNWIND $prerrequisitos AS clave_pre
            MATCH (pre:Materia {clave: clave_pre})
            MERGE (m)-[:REQUIERE]->(pre)
        """, clave=clave, prerrequisitos=list(prerrequisitos))


def tx_actualizar_materia(tx, carrera, clave, nombre, creditos, semestre, version):
    """Control optimista: solo guarda si la versión no cambió desde que se leyó."""
    r = tx.run("""
        MATCH (:Carrera {clave: $carrera})-[i:INCLUYE]->(m:Materia {clave: $clave})
        WHERE coalesce(m.version, 0) = $version
        SET m.nombre = $nombre, m.creditos = $creditos, i.semestre = $semestre,
            m.version = coalesce(m.version, 0) + 1
        RETURN m.version AS version
    """, carrera=carrera, clave=clave, nombre=nombre, creditos=float(creditos),
               semestre=int(semestre), version=int(version)).single()
    if r is None:
        raise ConflictoConcurrencia(
            f"Otro usuario modificó {clave} mientras la editabas. Recarga y vuelve a intentar.")
    return r["version"]


def tx_eliminar_materia(tx, clave):
    tx.run("MATCH (m:Materia {clave: $clave}) DETACH DELETE m", clave=clave)


def tx_crear_profesor(tx, id):
    tx.run("CREATE (:Profesor {id: $id})", id=id)


def tx_eliminar_profesor(tx, id):
    tx.run("MATCH (p:Profesor {id: $id}) DETACH DELETE p", id=id)


def asignar_materia_profesor(s, id, clave):
    s.exigir("imparte")
    s.escribir("MATCH (p:Profesor {id: $id}), (m:Materia {clave: $clave}) "
               "MERGE (p)-[:PUEDE_IMPARTIR]->(m)", dict(id=id, clave=clave))


def quitar_materia_profesor(s, id, clave):
    s.exigir("imparte")
    s.escribir("MATCH (:Profesor {id: $id})-[r:PUEDE_IMPARTIR]->(:Materia {clave: $clave}) "
               "DELETE r", dict(id=id, clave=clave))


def quitar_prerrequisito(s, clave, pre):
    s.exigir("seriacion")
    s.escribir("MATCH (:Materia {clave: $clave})-[r:REQUIERE]->(:Materia {clave: $pre}) "
               "DELETE r", dict(clave=clave, pre=pre))


# --- Agregar prerrequisito sin riesgo de seriación circular -------------------
#
# Para agregar (m)-[:REQUIERE]->(pre) hay que revisar que NO exista ya un camino
# pre -> ... -> m. Si dos usuarios agregan al mismo tiempo A→B y B→A, cada uno
# revisa, ninguno ve un camino, y los dos escriben: queda un ciclo. Es el error
# clásico "revisar y luego escribir" (check-then-act).
#
# Solución: dentro de una sola transacción, primero se toma un candado de
# escritura sobre las DOS materias (escribir una propiedad bloquea el nodo hasta
# el commit) y después se revisa y se escribe. El segundo usuario se queda
# esperando el candado; cuando lo obtiene, el primero ya hizo commit y su
# revisión sí ve el camino nuevo. Los candados se toman siempre en orden de
# clave para que dos transacciones no se esperen en círculo (deadlock); si aun
# así Neo4j detectara uno, execute_write reintenta la transacción.

CREARIA_CICLO = """
MATCH (m:Materia {clave: $clave}), (pre:Materia {clave: $pre})
RETURN EXISTS { (pre)-[:REQUIERE*1..]->(m) } AS ciclo
"""


def tx_agregar_prerrequisito(tx, clave, pre, pausa=0.0):
    if clave == pre:
        raise ReglaNegocio("Una materia no puede ser prerrequisito de sí misma.")
    bloqueadas = tx.run("""
        MATCH (n:Materia) WHERE n.clave IN $claves
        WITH n ORDER BY n.clave
        SET n._candado = true
        RETURN count(n) AS total
    """, claves=[clave, pre]).single()["total"]
    if bloqueadas < 2:
        raise ReglaNegocio("Alguna de las dos materias no existe.")
    if pausa:
        time.sleep(pausa)   # solo en la demostración: hace más probable el choque
    if tx.run(CREARIA_CICLO, clave=clave, pre=pre).single()["ciclo"]:
        raise ReglaNegocio(f"No se agregó {pre} como prerrequisito de {clave}: "
                           "la seriación quedaría circular.")
    tx.run("""
        MATCH (m:Materia {clave: $clave}), (pre:Materia {clave: $pre})
        MERGE (m)-[:REQUIERE]->(pre)
        REMOVE m._candado, pre._candado
    """, clave=clave, pre=pre)


def agregar_prerrequisito(s, clave, pre, pausa=0.0):
    s.exigir("seriacion")
    s.tx_grafo(tx_agregar_prerrequisito, clave, pre, pausa)


def agregar_prerrequisito_sin_control(s, clave, pre, pausa=0.0):
    """Versión INCORRECTA, solo para la demostración: revisa en una transacción
    y escribe en otra, sin candados."""
    s.exigir("seriacion")
    if s.leer(CREARIA_CICLO, dict(clave=clave, pre=pre))[0]["ciclo"]:
        raise ReglaNegocio("la seriación quedaría circular")
    if pausa:
        time.sleep(pausa)
    s.escribir("MATCH (m:Materia {clave: $clave}), (pre:Materia {clave: $pre}) "
               "MERGE (m)-[:REQUIERE]->(pre)", dict(clave=clave, pre=pre))
