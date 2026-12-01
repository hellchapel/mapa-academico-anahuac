-- =============================================================================
-- Mapa Académico Anáhuac Mayab · Base de datos RELACIONAL (PostgreSQL en Neon)
-- 01_postgres_crear_bd.sql — esquema, tablas, restricciones, índices, vistas,
-- funciones transaccionales y bitácora.
--
-- Se corre en el SQL Editor de Neon (console.neon.tech), en la base neondb,
-- con el rol dueño del proyecto (neondb_owner). Pega TODO el archivo y Run.
-- Se puede volver a correr: borra el esquema y lo crea de nuevo (después hay
-- que correr otra vez el 02 y el 03).
--
-- Qué guarda esta base (lo tabular):
--     alumnos, profesores, catálogo de materias, periodos, grupos con cupo,
--     inscripciones, calificaciones y la bitácora de cambios.
-- Lo que es grafo (plan de estudios y seriación) vive en Neo4j AuraDB.
-- =============================================================================

-- Rol dueño de todos los objetos. No puede iniciar sesión: nadie trabaja con él,
-- solo es el "propietario" para que las funciones SECURITY DEFINER no corran con
-- los permisos del administrador del proyecto. Neon pide contraseña incluso a
-- los roles sin login: se le pone una al azar que nadie usa.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'mapa_owner') THEN
        EXECUTE format('CREATE ROLE mapa_owner NOLOGIN PASSWORD %L',
                       'Own#' || upper(md5(random()::text)) || md5(random()::text));
    END IF;
    -- El administrador del proyecto puede actuar como mapa_owner (SET ROLE).
    EXECUTE format('GRANT mapa_owner TO %I', current_user);
    EXECUTE format('GRANT CONNECT, CREATE ON DATABASE %I TO mapa_owner', current_database());
    -- Nadie entra a la base salvo los roles a los que se les dé CONNECT (script 02).
    EXECUTE format('REVOKE ALL ON DATABASE %I FROM PUBLIC', current_database());
END $$;

REVOKE ALL ON SCHEMA public FROM PUBLIC;

-- Todo lo que sigue queda a nombre de mapa_owner.
SET ROLE mapa_owner;
DROP SCHEMA IF EXISTS academico CASCADE;
CREATE SCHEMA academico;
SET search_path = academico;

-- -----------------------------------------------------------------------------
-- Catálogos
-- -----------------------------------------------------------------------------

CREATE TABLE academico.carrera (
    clave   VARCHAR(10)  PRIMARY KEY,
    nombre  VARCHAR(120) NOT NULL,
    campus  VARCHAR(60)  NOT NULL DEFAULT 'Anáhuac Mayab'
);

CREATE TABLE academico.materia (
    clave     VARCHAR(10)  PRIMARY KEY,
    nombre    VARCHAR(120) NOT NULL,
    creditos  NUMERIC(4,1) NOT NULL CHECK (creditos >= 0)
);
COMMENT ON TABLE academico.materia IS
    'Catálogo de materias. La misma clave existe como nodo :Materia en Neo4j, '
    'donde vive la seriación. La app crea y borra en ambas bases a la vez.';

CREATE TABLE academico.periodo (
    id                      SMALLSERIAL  PRIMARY KEY,
    nombre                  VARCHAR(30)  NOT NULL UNIQUE,
    fecha_inicio            DATE         NOT NULL,
    fecha_fin               DATE         NOT NULL,
    inscripciones_abiertas  BOOLEAN      NOT NULL DEFAULT FALSE,
    CHECK (fecha_fin > fecha_inicio)
);

-- -----------------------------------------------------------------------------
-- Personas
-- -----------------------------------------------------------------------------

CREATE TABLE academico.alumno (
    matricula      CHAR(8)      PRIMARY KEY CHECK (matricula ~ '^[0-9]{8}$'),
    nombre         VARCHAR(120) NOT NULL,
    correo         VARCHAR(120) NOT NULL UNIQUE
                   CHECK (correo ~* '^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$'),
    carrera_clave  VARCHAR(10)  NOT NULL REFERENCES academico.carrera (clave),
    fecha_alta     DATE         NOT NULL DEFAULT CURRENT_DATE,
    version        INTEGER      NOT NULL DEFAULT 0   -- control optimista de concurrencia
);

CREATE TABLE academico.profesor (
    id            VARCHAR(10)  PRIMARY KEY CHECK (id ~ '^P[0-9]+$'),
    nombre        VARCHAR(120) NOT NULL,
    departamento  VARCHAR(80),
    correo        VARCHAR(120) UNIQUE,
    version       INTEGER      NOT NULL DEFAULT 0
);
COMMENT ON TABLE academico.profesor IS
    'Datos del profesor. En Neo4j existe un nodo :Profesor {id} con las '
    'relaciones PUEDE_IMPARTIR hacia las materias.';

-- -----------------------------------------------------------------------------
-- Operación del semestre
-- -----------------------------------------------------------------------------

CREATE TABLE academico.grupo (
    id             SERIAL       PRIMARY KEY,
    periodo_id     SMALLINT     NOT NULL REFERENCES academico.periodo (id),
    materia_clave  VARCHAR(10)  NOT NULL REFERENCES academico.materia (clave) ON UPDATE CASCADE,
    numero         SMALLINT     NOT NULL CHECK (numero > 0),
    profesor_id    VARCHAR(10)  REFERENCES academico.profesor (id) ON DELETE SET NULL,
    horario        VARCHAR(60),
    salon          VARCHAR(20),
    cupo_max       SMALLINT     NOT NULL CHECK (cupo_max > 0),
    inscritos      SMALLINT     NOT NULL DEFAULT 0,
    version        INTEGER      NOT NULL DEFAULT 0,
    -- Última defensa contra sobrecupo: aunque fallara la lógica, la base
    -- rechaza cualquier fila con más inscritos que cupo.
    CONSTRAINT grupo_sin_sobrecupo CHECK (inscritos BETWEEN 0 AND cupo_max),
    CONSTRAINT grupo_numero_unico UNIQUE (periodo_id, materia_clave, numero),
    -- Permite que inscripcion apunte a (grupo, periodo, materia) con una sola FK.
    CONSTRAINT grupo_id_periodo_materia UNIQUE (id, periodo_id, materia_clave)
);

CREATE TABLE academico.inscripcion (
    alumno_matricula  CHAR(8)      NOT NULL REFERENCES academico.alumno (matricula) ON DELETE CASCADE,
    grupo_id          INTEGER      NOT NULL,
    periodo_id        SMALLINT     NOT NULL,
    materia_clave     VARCHAR(10)  NOT NULL,
    fecha             TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (alumno_matricula, grupo_id),
    FOREIGN KEY (grupo_id, periodo_id, materia_clave)
        REFERENCES academico.grupo (id, periodo_id, materia_clave) ON DELETE CASCADE,
    -- Un alumno no puede estar en dos grupos de la misma materia en el mismo periodo.
    CONSTRAINT inscripcion_una_por_materia UNIQUE (alumno_matricula, periodo_id, materia_clave)
);

CREATE TABLE academico.calificacion (
    alumno_matricula  CHAR(8)       NOT NULL REFERENCES academico.alumno (matricula) ON DELETE CASCADE,
    materia_clave     VARCHAR(10)   NOT NULL REFERENCES academico.materia (clave) ON UPDATE CASCADE,
    periodo_id        SMALLINT      NOT NULL REFERENCES academico.periodo (id),
    calificacion      NUMERIC(3,1)  NOT NULL CHECK (calificacion BETWEEN 0 AND 10),
    aprobada          BOOLEAN       GENERATED ALWAYS AS (calificacion >= 6) STORED,
    registrada_por    NAME          NOT NULL DEFAULT session_user,
    fecha             TIMESTAMPTZ   NOT NULL DEFAULT now(),
    PRIMARY KEY (alumno_matricula, materia_clave, periodo_id)
);

-- Bitácora de auditoría: la llenan triggers, nadie escribe en ella directamente.
CREATE TABLE academico.bitacora (
    id             BIGSERIAL    PRIMARY KEY,
    fecha          TIMESTAMPTZ  NOT NULL DEFAULT now(),
    usuario        NAME         NOT NULL DEFAULT session_user,
    tabla          TEXT         NOT NULL,
    operacion      TEXT         NOT NULL,
    datos_antes    JSONB,
    datos_despues  JSONB
);

-- -----------------------------------------------------------------------------
-- Índices (las llaves primarias y UNIQUE ya crean el suyo)
-- -----------------------------------------------------------------------------
-- grupo_numero_unico (periodo_id, materia_clave, numero) ya sirve para
-- "grupos de esta materia en este periodo".
CREATE INDEX ix_grupo_profesor        ON academico.grupo (profesor_id);
CREATE INDEX ix_grupo_materia         ON academico.grupo (materia_clave);
-- La PK de inscripcion empieza por alumno; este índice cubre "alumnos de un grupo"
-- y la FK hacia grupo.
CREATE INDEX ix_inscripcion_grupo     ON academico.inscripcion (grupo_id);
-- Índice parcial: solo las calificaciones aprobatorias. Es lo que consulta la app
-- para saber qué materias tiene aprobadas un alumno (se resuelve sin leer la tabla).
CREATE INDEX ix_calificacion_aprobadas ON academico.calificacion (alumno_matricula, materia_clave)
    WHERE calificacion >= 6;
CREATE INDEX ix_calificacion_materia  ON academico.calificacion (materia_clave);
CREATE INDEX ix_alumno_carrera        ON academico.alumno (carrera_clave);
CREATE INDEX ix_bitacora_fecha        ON academico.bitacora (fecha DESC);

-- -----------------------------------------------------------------------------
-- Vistas (consultas frecuentes ya armadas)
-- -----------------------------------------------------------------------------

CREATE VIEW academico.v_ocupacion_grupos AS
SELECT g.id, p.nombre AS periodo, g.materia_clave, m.nombre AS materia, g.numero,
       pr.nombre AS profesor, g.horario, g.salon, g.cupo_max, g.inscritos,
       g.cupo_max - g.inscritos AS lugares_libres, g.version, p.inscripciones_abiertas
FROM academico.grupo g
JOIN academico.periodo p   ON p.id = g.periodo_id
JOIN academico.materia m   ON m.clave = g.materia_clave
LEFT JOIN academico.profesor pr ON pr.id = g.profesor_id;

CREATE VIEW academico.v_kardex AS
SELECT c.alumno_matricula AS matricula, a.nombre AS alumno, c.materia_clave AS clave,
       m.nombre AS materia, m.creditos, c.calificacion, c.aprobada, p.nombre AS periodo,
       c.registrada_por, c.fecha
FROM academico.calificacion c
JOIN academico.alumno a  ON a.matricula = c.alumno_matricula
JOIN academico.materia m ON m.clave = c.materia_clave
JOIN academico.periodo p ON p.id = c.periodo_id;

CREATE VIEW academico.v_resumen_alumno AS
SELECT a.matricula, a.nombre, a.carrera_clave,
       count(DISTINCT c.materia_clave) FILTER (WHERE c.aprobada)        AS materias_aprobadas,
       coalesce(sum(m.creditos) FILTER (WHERE c.aprobada), 0)           AS creditos_aprobados,
       round(avg(c.calificacion), 2)                                    AS promedio
FROM academico.alumno a
LEFT JOIN academico.calificacion c ON c.alumno_matricula = a.matricula
LEFT JOIN academico.materia m      ON m.clave = c.materia_clave
GROUP BY a.matricula, a.nombre, a.carrera_clave;

-- -----------------------------------------------------------------------------
-- Funciones transaccionales (manejo de concurrencia en el servidor)
-- -----------------------------------------------------------------------------
-- Códigos de error propios (SQLSTATE de 5 caracteres) para que la app los
-- distinga: MA001 sin cupo · MA002 ya inscrito · MA003 periodo cerrado ·
-- MA004 grupo inexistente · MA005 no estaba inscrito.

CREATE FUNCTION academico.inscribir_alumno(p_matricula CHAR(8), p_grupo INTEGER)
RETURNS SMALLINT              -- lugares libres que quedan
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = academico, pg_temp
AS $$
DECLARE
    g academico.grupo%ROWTYPE;
BEGIN
    -- 1) Bloquea la fila del grupo. Si otra transacción está inscribiendo en el
    --    mismo grupo, esta espera aquí hasta que la otra termine, y entonces lee
    --    el valor de "inscritos" ya actualizado. Así dos alumnos no pueden
    --    quedarse con el mismo último lugar.
    SELECT * INTO g FROM academico.grupo WHERE id = p_grupo FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'El grupo % no existe', p_grupo USING ERRCODE = 'MA004';
    END IF;

    IF NOT (SELECT inscripciones_abiertas FROM academico.periodo WHERE id = g.periodo_id) THEN
        RAISE EXCEPTION 'Las inscripciones de este periodo están cerradas' USING ERRCODE = 'MA003';
    END IF;

    IF g.inscritos >= g.cupo_max THEN
        RAISE EXCEPTION 'El grupo % de % ya no tiene lugares', g.numero, g.materia_clave
            USING ERRCODE = 'MA001';
    END IF;

    BEGIN
        INSERT INTO academico.inscripcion (alumno_matricula, grupo_id, periodo_id, materia_clave)
        VALUES (p_matricula, g.id, g.periodo_id, g.materia_clave);
    EXCEPTION WHEN unique_violation THEN
        RAISE EXCEPTION 'El alumno ya está inscrito en % este periodo', g.materia_clave
            USING ERRCODE = 'MA002';
    END;

    UPDATE academico.grupo
       SET inscritos = inscritos + 1, version = version + 1
     WHERE id = g.id;

    RETURN g.cupo_max - g.inscritos - 1;
END $$;

CREATE FUNCTION academico.dar_baja(p_matricula CHAR(8), p_grupo INTEGER)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = academico, pg_temp
AS $$
BEGIN
    PERFORM 1 FROM academico.grupo WHERE id = p_grupo FOR UPDATE;
    DELETE FROM academico.inscripcion
     WHERE alumno_matricula = p_matricula AND grupo_id = p_grupo;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'El alumno no estaba inscrito en ese grupo' USING ERRCODE = 'MA005';
    END IF;
    UPDATE academico.grupo
       SET inscritos = inscritos - 1, version = version + 1
     WHERE id = p_grupo;
END $$;

-- Cambio de grupo: bloquea los dos grupos SIEMPRE en el mismo orden (id menor
-- primero). Si dos alumnos cambian en sentidos opuestos (A→B y B→A) al mismo
-- tiempo, ninguno se queda esperando al otro en círculo, así que no hay deadlock.
CREATE FUNCTION academico.cambiar_grupo(p_matricula CHAR(8), p_de INTEGER, p_a INTEGER)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = academico, pg_temp
AS $$
BEGIN
    PERFORM 1 FROM academico.grupo
     WHERE id IN (p_de, p_a) ORDER BY id FOR UPDATE;
    PERFORM academico.dar_baja(p_matricula, p_de);
    PERFORM academico.inscribir_alumno(p_matricula, p_a);
END $$;

-- Materias aprobadas de un alumno (usa el índice parcial ix_calificacion_aprobadas).
CREATE FUNCTION academico.materias_aprobadas(p_matricula CHAR(8))
RETURNS TABLE (clave VARCHAR(10))
LANGUAGE sql STABLE
SET search_path = academico, pg_temp
AS $$
    SELECT DISTINCT materia_clave FROM academico.calificacion
     WHERE alumno_matricula = p_matricula AND calificacion >= 6
$$;

-- Las funciones no se pueden ejecutar hasta que el script 02 las otorgue.
REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA academico FROM PUBLIC;

-- -----------------------------------------------------------------------------
-- Bitácora automática
-- -----------------------------------------------------------------------------

CREATE FUNCTION academico.fn_bitacora()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = academico, pg_temp
AS $$
BEGIN
    INSERT INTO academico.bitacora (tabla, operacion, datos_antes, datos_despues)
    VALUES (TG_TABLE_NAME, TG_OP,
            CASE WHEN TG_OP <> 'INSERT' THEN to_jsonb(OLD) END,
            CASE WHEN TG_OP <> 'DELETE' THEN to_jsonb(NEW) END);
    RETURN NULL;
END $$;

CREATE TRIGGER tg_bitacora_alumno       AFTER INSERT OR UPDATE OR DELETE ON academico.alumno
    FOR EACH ROW EXECUTE FUNCTION academico.fn_bitacora();
CREATE TRIGGER tg_bitacora_profesor     AFTER INSERT OR UPDATE OR DELETE ON academico.profesor
    FOR EACH ROW EXECUTE FUNCTION academico.fn_bitacora();
CREATE TRIGGER tg_bitacora_grupo        AFTER INSERT OR UPDATE OR DELETE ON academico.grupo
    FOR EACH ROW EXECUTE FUNCTION academico.fn_bitacora();
CREATE TRIGGER tg_bitacora_inscripcion  AFTER INSERT OR DELETE ON academico.inscripcion
    FOR EACH ROW EXECUTE FUNCTION academico.fn_bitacora();
CREATE TRIGGER tg_bitacora_calificacion AFTER INSERT OR UPDATE OR DELETE ON academico.calificacion
    FOR EACH ROW EXECUTE FUNCTION academico.fn_bitacora();

RESET ROLE;

-- Por si el editor ejecutó cada sentencia en una sesión distinta (y el SET ROLE
-- de arriba no aplicó a todo): todo lo del esquema queda a nombre de mapa_owner.
DO $$
DECLARE r RECORD;
BEGIN
    EXECUTE 'ALTER SCHEMA academico OWNER TO mapa_owner';
    FOR r IN SELECT c.oid::regclass AS obj, c.relkind FROM pg_class c
             JOIN pg_namespace n ON n.oid = c.relnamespace
             WHERE n.nspname = 'academico' AND c.relkind IN ('r', 'v') LOOP
        EXECUTE format('ALTER %s %s OWNER TO mapa_owner',
                       CASE r.relkind WHEN 'v' THEN 'VIEW' ELSE 'TABLE' END, r.obj);
    END LOOP;
    FOR r IN SELECT p.oid::regprocedure AS f FROM pg_proc p
             JOIN pg_namespace n ON n.oid = p.pronamespace WHERE n.nspname = 'academico' LOOP
        EXECUTE format('ALTER FUNCTION %s OWNER TO mapa_owner', r.f);
    END LOOP;
END $$;

-- Las funciones no se pueden ejecutar hasta que el script 02 las otorgue.
REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA academico FROM PUBLIC;
