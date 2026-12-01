"""
Conexiones remotas a PostgreSQL (Neon) y a Neo4j (AuraDB).

PostgreSQL: cada persona entra con SU usuario de base de datos (admin_mapa,
coord_mapa, consulta_mapa) y PostgreSQL decide qué puede hacer.

Neo4j: AuraDB Free no permite crear usuarios ni roles propios, así que la app
se conecta con el usuario de la instancia y aplica, antes de cada escritura en
el grafo, la tabla PERMISOS_GRAFO según el rol que la persona tiene en
PostgreSQL (el mismo diseño de neo4j/02_neo4j_usuarios_roles.cypher).

A dónde conectarse se lee de variables de entorno (secrets de Streamlit Cloud,
de GitHub Actions o un archivo .env):
  PG_HOST, PG_PORT, PG_DATABASE, PG_SSLMODE
  NEO4J_URI, NEO4J_USERNAME, NEO4J_PASSWORD, NEO4J_DATABASE (opcional)

Prueba rápida:  python -m mapa.conexion coord_mapa
"""

import os
from contextlib import contextmanager
from dataclasses import dataclass

import psycopg
from dotenv import load_dotenv
from neo4j import GraphDatabase, RoutingControl
from neo4j.exceptions import AuthError, Neo4jError, ServiceUnavailable
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

load_dotenv()


class ReglaNegocio(Exception):
    """Operación rechazada por una regla del sistema (no por un error técnico)."""


class ConflictoConcurrencia(Exception):
    """Otro usuario modificó el registro entre que se leyó y se guardó."""


class ErrorConexion(Exception):
    pass


class PermisoDenegado(Exception):
    """El rol del usuario no permite esa operación en el grafo."""


# Qué puede hacer cada rol en el grafo (mismo diseño que neo4j/02_...cypher).
PERMISOS_GRAFO = {
    "rol_admin": {"leer", "crear_materia", "editar_materia", "borrar_materia", "seriacion",
                  "crear_profesor", "borrar_profesor", "imparte"},
    "rol_coordinador": {"leer", "crear_materia", "editar_materia", "seriacion",
                        "crear_profesor", "borrar_profesor", "imparte"},
    "rol_consulta": {"leer"},
    "rol_respaldo": {"leer"},
}

DESCRIPCION_PERMISO = {
    "crear_materia": "crear materias", "editar_materia": "editar materias",
    "borrar_materia": "borrar materias", "seriacion": "cambiar la seriación",
    "crear_profesor": "crear profesores", "borrar_profesor": "borrar profesores",
    "imparte": "cambiar qué materias imparte un profesor", "leer": "leer el grafo",
}


@dataclass(frozen=True)
class Destinos:
    pg_host: str
    pg_port: int
    pg_database: str
    pg_sslmode: str
    neo4j_uri: str
    neo4j_database: str | None


def destinos():
    return Destinos(
        pg_host=os.getenv("PG_HOST", "localhost"),
        pg_port=int(os.getenv("PG_PORT", "5432")),
        pg_database=os.getenv("PG_DATABASE", "mapa_academico"),
        pg_sslmode=os.getenv("PG_SSLMODE", "require"),
        neo4j_uri=os.getenv("NEO4J_URI", "bolt://localhost:7687"),
        neo4j_database=os.getenv("NEO4J_DATABASE") or None,
    )


class Sesion:
    """Una sesión = un usuario conectado a las dos bases.

    PostgreSQL con las credenciales de la persona; Neo4j con las de la
    instancia (NEO4J_USERNAME / NEO4J_PASSWORD).

    PostgreSQL: un pool de conexiones (cada hilo toma la suya, necesario para
    que las transacciones concurrentes sean realmente independientes).
    Neo4j: un driver, que también maneja su propio pool.
    """

    def __init__(self, usuario, clave, pool_max=8):
        self.usuario = usuario
        self.destinos = d = destinos()
        conninfo = make_conninfo(
            host=d.pg_host, port=d.pg_port, dbname=d.pg_database, user=usuario,
            password=clave, sslmode=d.pg_sslmode, connect_timeout=15,
            application_name="mapa-academico",
        )
        try:
            psycopg.connect(conninfo).close()
        except psycopg.OperationalError as e:
            raise ErrorConexion(f"PostgreSQL ({d.pg_host}:{d.pg_port}): {e}") from e
        # check: Neon suspende la base tras unos minutos sin uso; antes de
        # entregar una conexión del pool se comprueba que siga viva.
        self.pool = ConnectionPool(conninfo, min_size=1, max_size=pool_max, open=True,
                                   timeout=30, kwargs={"row_factory": dict_row},
                                   check=ConnectionPool.check_connection)

        self.driver = GraphDatabase.driver(
            d.neo4j_uri,
            auth=(os.getenv("NEO4J_USERNAME", "neo4j"), os.getenv("NEO4J_PASSWORD", "")),
            connection_timeout=15)
        try:
            self.leer("RETURN 1 AS ok")
        except (AuthError, ServiceUnavailable, Neo4jError) as e:
            self.cerrar()
            raise ErrorConexion(f"Neo4j ({d.neo4j_uri}): {e}") from e

        self.roles = [f["rolname"] for f in self.sql(
            "SELECT rolname FROM pg_roles "
            "WHERE pg_has_role(current_user, oid, 'member') AND rolname LIKE 'rol\\_%' "
            "ORDER BY rolname")]
        self.rol = self.roles[0] if self.roles else None

    def puede(self, permiso):
        return permiso in PERMISOS_GRAFO.get(self.rol, set())

    def exigir(self, permiso):
        """Control de acceso al grafo (AuraDB Free no tiene roles propios)."""
        if not self.puede(permiso):
            raise PermisoDenegado(
                f"Neo4j: el rol {self.rol} no tiene permiso para "
                f"{DESCRIPCION_PERMISO.get(permiso, permiso)}.")

    # --- PostgreSQL -----------------------------------------------------------

    def sql(self, consulta, params=None):
        """Ejecuta una sentencia en su propia transacción (commit al terminar,
        rollback si falla). Regresa filas como diccionarios o el número de
        filas afectadas."""
        with self.pool.connection() as conn:
            cur = conn.execute(consulta, params)
            return cur.fetchall() if cur.description else cur.rowcount

    @contextmanager
    def transaccion_sql(self):
        """Varias sentencias en UNA transacción:

            with sesion.transaccion_sql() as conn:
                conn.execute(...)
                conn.execute(...)
        Si algo falla dentro del bloque, se deshace todo (ROLLBACK)."""
        with self.pool.connection() as conn:
            with conn.transaction():
                yield conn

    # --- Neo4j ----------------------------------------------------------------

    def leer(self, cypher, params=None):
        registros, _, _ = self.driver.execute_query(
            cypher, params or {}, database_=self.destinos.neo4j_database,
            routing_=RoutingControl.READ)
        return [r.data() for r in registros]

    def escribir(self, cypher, params=None):
        registros, _, _ = self.driver.execute_query(
            cypher, params or {}, database_=self.destinos.neo4j_database,
            routing_=RoutingControl.WRITE)
        return [r.data() for r in registros]

    def tx_grafo(self, funcion, *args, **kwargs):
        """Transacción de escritura administrada en Neo4j: `funcion(tx, ...)`
        corre completa o no corre. Si Neo4j detecta un deadlock o un error
        transitorio, el driver la reintenta sola."""
        with self.driver.session(database=self.destinos.neo4j_database) as s:
            return s.execute_write(funcion, *args, **kwargs)

    # --- Información para la barra lateral -------------------------------------

    def info(self):
        pg = self.sql("""
            SELECT split_part(version(), ' ', 2) AS version,
                   %s AS ip,
                   inet_server_port() AS puerto, current_user AS usuario
        """, (self.destinos.pg_host,))[0]
        # Se pregunta del lado de la app: Neon termina el cifrado en su proxy.
        with self.pool.connection() as c:
            pg["ssl"] = bool(c.pgconn.ssl_in_use)
        servidor = self.driver.get_server_info()
        try:
            comp = self.leer("CALL dbms.components() YIELD versions, edition "
                             "RETURN versions[0] AS version, edition")[0]
        except Neo4jError:
            comp = {"version": servidor.agent, "edition": "?"}
        return {
            "pg": pg,
            "neo4j": {"direccion": f"{servidor.address[0]}:{servidor.address[1]}",
                      "uri": self.destinos.neo4j_uri, **comp},
        }

    def cerrar(self):
        try:
            self.pool.close()
        finally:
            self.driver.close()


if __name__ == "__main__":
    import getpass
    import sys

    usuario = sys.argv[1] if len(sys.argv) > 1 else input("Usuario: ")
    s = Sesion(usuario, getpass.getpass("Contraseña: "))
    i = s.info()
    print(f"PostgreSQL {i['pg']['version']} en {i['pg']['ip']}:{i['pg']['puerto']} "
          f"(SSL: {i['pg']['ssl']}) como {i['pg']['usuario']} · roles: {', '.join(s.roles)}")
    print(f"Neo4j {i['neo4j']['version']} {i['neo4j']['edition']} en {i['neo4j']['direccion']}")
    s.cerrar()
