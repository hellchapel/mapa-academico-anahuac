-- =============================================================================
-- Mapa Académico · PostgreSQL
-- 02_postgres_usuarios_roles.sql — roles, usuarios y privilegios.
--
-- Se corre en el SQL Editor de Neon, en la base neondb, después del 01.
--
-- Modelo: los permisos se dan a ROLES (grupos, sin login) y cada USUARIO
-- (con login) solo pertenece a un rol. Para cambiar lo que puede hacer alguien
-- se le cambia el rol, no se tocan permisos sueltos.
--
--   Rol              Usuario         Puede
--   ---------------  --------------  ------------------------------------------
--   rol_admin        admin_mapa      todo sobre los datos, ver la bitácora,
--                                    abrir/cerrar periodos
--   rol_coordinador  coord_mapa      alumnos, profesores, materias, grupos,
--                                    inscripciones y calificaciones; no borra
--                                    materias ni calificaciones, no ve la
--                                    bitácora
--   rol_consulta     consulta_mapa   solo lectura, sin ver correos de alumnos
--   rol_respaldo     respaldo_mapa   solo lectura de todo, para pg_dump
--                                    (lo usa el respaldo automático de GitHub)
--
-- Neon exige contraseñas de 12 caracteres o más que mezclen mayúsculas,
-- minúsculas, números y símbolos. CAMBIEN LAS CONTRASEÑAS si el repositorio es
-- público.
-- =============================================================================

SET password_encryption = 'scram-sha-256';

-- -----------------------------------------------------------------------------
-- Roles (grupos de permisos)
-- -----------------------------------------------------------------------------
DO $$
DECLARE r TEXT;
BEGIN
    FOREACH r IN ARRAY ARRAY['rol_admin', 'rol_coordinador', 'rol_consulta', 'rol_respaldo'] LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
            -- Neon pide contraseña también a los roles sin login.
            EXECUTE format('CREATE ROLE %I NOLOGIN PASSWORD %L', r,
                           'Rol#' || upper(md5(random()::text)) || md5(random()::text));
        END IF;
    END LOOP;
END $$;

DO $$
BEGIN
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO rol_admin, rol_coordinador, rol_consulta, rol_respaldo',
                   current_database());
END $$;
GRANT USAGE ON SCHEMA academico
    TO rol_admin, rol_coordinador, rol_consulta, rol_respaldo;

-- --- rol_admin ---------------------------------------------------------------
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA academico TO rol_admin;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA academico TO rol_admin;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA academico TO rol_admin;
-- La bitácora es de solo lectura incluso para el admin: la escriben los triggers.
REVOKE INSERT, UPDATE, DELETE ON academico.bitacora FROM rol_admin;

-- --- rol_coordinador ---------------------------------------------------------
GRANT SELECT ON academico.carrera, academico.materia, academico.periodo,
                academico.alumno, academico.profesor, academico.grupo,
                academico.inscripcion, academico.calificacion,
                academico.v_ocupacion_grupos, academico.v_kardex,
                academico.v_resumen_alumno
    TO rol_coordinador;
GRANT INSERT, UPDATE, DELETE ON academico.alumno, academico.profesor TO rol_coordinador;
-- Crea y edita materias, pero borrarlas es solo del admin (igual que en Neo4j).
GRANT INSERT, UPDATE ON academico.materia TO rol_coordinador;
GRANT INSERT, DELETE ON academico.grupo TO rol_coordinador;
-- Puede editar el grupo, pero NO la columna "inscritos": esa solo cambia
-- dentro de inscribir_alumno / dar_baja, que bloquean la fila.
GRANT UPDATE (profesor_id, horario, salon, cupo_max, version) ON academico.grupo
    TO rol_coordinador;
GRANT INSERT, UPDATE ON academico.calificacion TO rol_coordinador;
GRANT USAGE, SELECT ON SEQUENCE academico.grupo_id_seq TO rol_coordinador;
-- Inscribir y dar de baja solo a través de las funciones (sin INSERT directo
-- en inscripcion).
GRANT EXECUTE ON FUNCTION academico.inscribir_alumno(CHAR, INTEGER),
                          academico.dar_baja(CHAR, INTEGER),
                          academico.cambiar_grupo(CHAR, INTEGER, INTEGER),
                          academico.materias_aprobadas(CHAR)
    TO rol_coordinador;

-- --- rol_consulta ------------------------------------------------------------
GRANT SELECT ON academico.carrera, academico.materia, academico.periodo,
                academico.profesor, academico.grupo, academico.inscripcion,
                academico.calificacion, academico.v_ocupacion_grupos, academico.v_kardex,
                academico.v_resumen_alumno
    TO rol_consulta;
-- Privilegio por columna: ve matrícula y nombre, pero no el correo.
GRANT SELECT (matricula, nombre, carrera_clave, fecha_alta, version) ON academico.alumno
    TO rol_consulta;
GRANT EXECUTE ON FUNCTION academico.materias_aprobadas(CHAR) TO rol_consulta;

-- --- rol_respaldo ------------------------------------------------------------
-- Lectura de todo el esquema (tablas, vistas y secuencias): es lo único que
-- necesita pg_dump.
GRANT SELECT ON ALL TABLES IN SCHEMA academico TO rol_respaldo;
GRANT SELECT ON ALL SEQUENCES IN SCHEMA academico TO rol_respaldo;

-- Tablas que se creen después heredan los mismos permisos.
ALTER DEFAULT PRIVILEGES FOR ROLE mapa_owner IN SCHEMA academico
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO rol_admin;
ALTER DEFAULT PRIVILEGES FOR ROLE mapa_owner IN SCHEMA academico
    GRANT SELECT ON TABLES TO rol_consulta, rol_coordinador, rol_respaldo;

-- -----------------------------------------------------------------------------
-- Usuarios (con login) y su rol
-- -----------------------------------------------------------------------------
DO $$
DECLARE
    u RECORD;
BEGIN
    FOR u IN SELECT * FROM (VALUES
            ('admin_mapa',    'Admin#Mapa-2026',    'rol_admin',       15),
            ('coord_mapa',    'Coord#Mapa-2026',    'rol_coordinador', 15),
            ('consulta_mapa', 'Consulta#Mapa-2026', 'rol_consulta',    10),
            ('respaldo_mapa', 'Respaldo#Mapa-2026', 'rol_respaldo',    2)
        ) AS t(usuario, clave, rol, limite)
    LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = u.usuario) THEN
            EXECUTE format('ALTER ROLE %I LOGIN PASSWORD %L CONNECTION LIMIT %s',
                           u.usuario, u.clave, u.limite);
        ELSE
            EXECUTE format('CREATE ROLE %I LOGIN PASSWORD %L CONNECTION LIMIT %s',
                           u.usuario, u.clave, u.limite);
        END IF;
        EXECUTE format('GRANT %I TO %I', u.rol, u.usuario);
        -- Valores por sesión: esquema por defecto y límites de espera. Si una
        -- transacción espera un candado más de 5 s, se cancela en lugar de
        -- quedarse colgada; una sesión que deja una transacción abierta sin
        -- hacer nada se cierra al minuto.
        EXECUTE format('ALTER ROLE %I SET search_path = academico', u.usuario);
        EXECUTE format('ALTER ROLE %I SET lock_timeout = %L', u.usuario, '5s');
        EXECUTE format('ALTER ROLE %I SET idle_in_transaction_session_timeout = %L',
                       u.usuario, '60s');
    END LOOP;
END $$;

-- Verificación rápida: qué rol tiene cada usuario.
SELECT u.rolname AS usuario, r.rolname AS rol, u.rolconnlimit AS max_conexiones
FROM pg_roles u
JOIN pg_auth_members m ON m.member = u.oid
JOIN pg_roles r        ON r.oid = m.roleid
WHERE u.rolname LIKE '%\_mapa'
ORDER BY 1;
