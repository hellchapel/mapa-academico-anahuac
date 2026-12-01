// =============================================================================
// Mapa Académico Anáhuac Mayab · Base de datos NO RELACIONAL (Neo4j AuraDB, grafo)
// 01_neo4j_crear_bd.cypher — restricciones e índices.
//
// Se pega completo en Query de AuraDB (console.neo4j.io → la instancia → Query)
// y se ejecuta. AuraDB Free tiene una sola base, así que no se crea otra.
//
// Qué guarda esta base (lo que es grafo):
//   (:Carrera)-[:INCLUYE {semestre}]->(:Materia)
//   (:Materia)-[:REQUIERE]->(:Materia)              seriación
//   (:Profesor {id})-[:PUEDE_IMPARTIR]->(:Materia)
// Alumnos, grupos, inscripciones y calificaciones viven en PostgreSQL.
// =============================================================================

// --- Unicidad (cada una crea también un índice de rango) ----------------------
CREATE CONSTRAINT carrera_clave IF NOT EXISTS
FOR (c:Carrera) REQUIRE c.clave IS UNIQUE;

CREATE CONSTRAINT materia_clave IF NOT EXISTS
FOR (m:Materia) REQUIRE m.clave IS UNIQUE;

CREATE CONSTRAINT profesor_id IF NOT EXISTS
FOR (p:Profesor) REQUIRE p.id IS UNIQUE;

// --- Existencia y tipo de propiedades ------------------------------------------
CREATE CONSTRAINT materia_nombre_existe IF NOT EXISTS
FOR (m:Materia) REQUIRE m.nombre IS NOT NULL;

CREATE CONSTRAINT materia_creditos_tipo IF NOT EXISTS
FOR (m:Materia) REQUIRE m.creditos IS :: FLOAT;

CREATE CONSTRAINT incluye_semestre_existe IF NOT EXISTS
FOR ()-[i:INCLUYE]-() REQUIRE i.semestre IS NOT NULL;

CREATE CONSTRAINT incluye_semestre_tipo IF NOT EXISTS
FOR ()-[i:INCLUYE]-() REQUIRE i.semestre IS :: INTEGER;

// --- Índices adicionales ------------------------------------------------------
// Búsquedas por nombre con CONTAINS (p. ej. desde Neo4j Browser).
CREATE TEXT INDEX materia_nombre_texto IF NOT EXISTS
FOR (m:Materia) ON (m.nombre);

// Materias de un semestre (flujograma y avance).
CREATE INDEX incluye_semestre IF NOT EXISTS
FOR ()-[i:INCLUYE]-() ON (i.semestre);

SHOW CONSTRAINTS YIELD name, type, labelsOrTypes, properties;
