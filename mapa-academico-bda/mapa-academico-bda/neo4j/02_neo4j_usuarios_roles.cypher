// =============================================================================
// Mapa Académico · Neo4j
// 02_neo4j_usuarios_roles.cypher — roles, usuarios y privilegios.
//
// IMPORTANTE: AuraDB Free (donde está la base) NO permite crear roles ni
// usuarios con Cypher; solo AuraDB Business Critical / Virtual Dedicated Cloud
// y Neo4j Enterprise lo permiten. Por eso este script es el DISEÑO de la
// seguridad del grafo, listo para correr si el sistema pasa a esas ediciones.
//
// Lo que sí se aplica en AuraDB Free:
//   1. Roles predefinidos de Aura (inmutables) asignados a cada integrante al
//      invitarlo al proyecto de Aura (User management):
//        Admin  → control total          (equivale a rol_admin)
//        Member → leer y escribir        (equivale a rol_coordinador)
//        Viewer → solo leer              (equivale a rol_consulta)
//      Con "Tool authentication with Aura user" activado, cada uno entra a
//      Query con su propia cuenta y Neo4j aplica el rol de base de datos
//      correspondiente.
//   2. La app conecta con el usuario de la instancia y aplica la misma tabla
//      de permisos de abajo antes de cada escritura en el grafo
//      (mapa/conexion.py, PERMISOS_GRAFO), según el rol que el usuario tiene
//      en PostgreSQL.
//
//   Rol              Usuario         En el grafo puede
//   ---------------  --------------  ------------------------------------------
//   rol_admin        admin_mapa      todo: leer, escribir, borrar, índices y
//                                    restricciones
//   rol_coordinador  coord_mapa      leer; crear y editar materias, seriación,
//                                    profesores y PUEDE_IMPARTIR; NO borra
//                                    materias ni toca la carrera
//   rol_consulta     consulta_mapa   solo leer
//   rol_respaldo     respaldo_mapa   solo leer (respaldo lógico)
// =============================================================================

:use system

// --- Nadie entra solo por existir --------------------------------------------
// El rol PUBLIC (que tienen todos los usuarios) trae acceso a la base por
// defecto; se le quita para que el acceso dependa únicamente de los roles.
REVOKE ACCESS ON HOME DATABASE FROM PUBLIC;

// --- rol_admin ----------------------------------------------------------------
CREATE ROLE rol_admin IF NOT EXISTS;
GRANT ACCESS ON DATABASE neo4j TO rol_admin;
GRANT ALL GRAPH PRIVILEGES ON GRAPH neo4j TO rol_admin;
GRANT INDEX MANAGEMENT ON DATABASE neo4j TO rol_admin;
GRANT CONSTRAINT MANAGEMENT ON DATABASE neo4j TO rol_admin;
GRANT SHOW TRANSACTION (*) ON DATABASE neo4j TO rol_admin;

// --- rol_coordinador ------------------------------------------------------------
CREATE ROLE rol_coordinador IF NOT EXISTS;
GRANT ACCESS ON DATABASE neo4j TO rol_coordinador;
GRANT MATCH {*} ON GRAPH neo4j TO rol_coordinador;
GRANT CREATE ON GRAPH neo4j TO rol_coordinador;
GRANT SET PROPERTY {*} ON GRAPH neo4j TO rol_coordinador;
// Borrar relaciones: quitar prerrequisitos y PUEDE_IMPARTIR.
GRANT DELETE ON GRAPH neo4j RELATIONSHIPS * TO rol_coordinador;
// Borrar nodos: solo profesores.
GRANT DELETE ON GRAPH neo4j NODES Profesor TO rol_coordinador;
// La carrera no se toca (DENY gana sobre cualquier GRANT).
DENY SET PROPERTY {*} ON GRAPH neo4j NODES Carrera TO rol_coordinador;
DENY DELETE ON GRAPH neo4j NODES Carrera, Materia TO rol_coordinador;

// --- rol_consulta ---------------------------------------------------------------
CREATE ROLE rol_consulta IF NOT EXISTS;
GRANT ACCESS ON DATABASE neo4j TO rol_consulta;
GRANT MATCH {*} ON GRAPH neo4j TO rol_consulta;

// --- rol_respaldo ---------------------------------------------------------------
CREATE ROLE rol_respaldo IF NOT EXISTS;
GRANT ACCESS ON DATABASE neo4j TO rol_respaldo;
GRANT MATCH {*} ON GRAPH neo4j TO rol_respaldo;

// --- Usuarios -------------------------------------------------------------------
CREATE USER admin_mapa IF NOT EXISTS
    SET PASSWORD 'Admin#Mapa-2026' CHANGE NOT REQUIRED SET HOME DATABASE neo4j;
CREATE USER coord_mapa IF NOT EXISTS
    SET PASSWORD 'Coord#Mapa-2026' CHANGE NOT REQUIRED SET HOME DATABASE neo4j;
CREATE USER consulta_mapa IF NOT EXISTS
    SET PASSWORD 'Consulta#Mapa-2026' CHANGE NOT REQUIRED SET HOME DATABASE neo4j;
CREATE USER respaldo_mapa IF NOT EXISTS
    SET PASSWORD 'Respaldo#Mapa-2026' CHANGE NOT REQUIRED SET HOME DATABASE neo4j;

GRANT ROLE rol_admin       TO admin_mapa;
GRANT ROLE rol_coordinador TO coord_mapa;
GRANT ROLE rol_consulta    TO consulta_mapa;
GRANT ROLE rol_respaldo    TO respaldo_mapa;

// --- Verificación ---------------------------------------------------------------
SHOW USERS YIELD user, roles, home WHERE user ENDS WITH '_mapa';
SHOW ROLE rol_coordinador PRIVILEGES AS COMMANDS;
