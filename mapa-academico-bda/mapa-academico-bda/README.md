# Mapa Académico Anáhuac Mayab · Sistema de inscripciones

Proyecto final de Bases de Datos Avanzadas. Continúa el Mapa Académico del parcial 2
(Neo4j + Python + Streamlit) y lo convierte en un sistema de inscripciones con **dos bases en la
nube**. Todo corre en línea: no hay que instalar nada.

| Pieza | Servicio (gratis) | Qué hace |
|---|---|---|
| Base relacional | **PostgreSQL en [Neon](https://neon.tech)** | alumnos, profesores, materias, periodos, grupos con cupo, inscripciones, calificaciones, bitácora |
| Base no relacional (grafo) | **Neo4j [AuraDB Free](https://console.neo4j.io)** | carrera, materias, seriación (`REQUIERE`), `PUEDE_IMPARTIR` |
| Aplicación | **[Streamlit Community Cloud](https://share.streamlit.io)** | la app web, con una URL pública |
| Respaldo | **GitHub Actions** | respaldo diario de las dos bases, guardado 7 días en GitHub |

Inscribir revisa la seriación en Neo4j con las materias aprobadas que vienen de PostgreSQL y después
aparta el lugar en PostgreSQL con una función que bloquea el grupo (`SELECT … FOR UPDATE`).

## Estructura

```
app.py                         interfaz (Streamlit)
mapa/conexion.py               conexión a Neon (usuario de cada persona) y a AuraDB; permisos del grafo
mapa/relacional.py             consultas SQL
mapa/grafo.py                  consultas Cypher
mapa/servicios.py              operaciones que escriben en las dos bases (con deshacer)
mapa/concurrencia.py           demostraciones de concurrencia
mapa/seguridad.py              prueba de permisos del usuario actual
respaldo/respaldo.py           programa de respaldo (respaldar, listar, verificar, restaurar)
respaldo/github.py             la pestaña Respaldo lanza y lista los respaldos de GitHub Actions
.github/workflows/respaldo.yml respaldo automático diario (02:00 de Mérida)
.github/workflows/restaurar.yml restauración a partir de un respaldo
sql/01_postgres_crear_bd.sql          esquema, tablas, índices, vistas, funciones, triggers
sql/02_postgres_usuarios_roles.sql    roles, usuarios y privilegios
sql/03_postgres_datos_iniciales.sql   datos de prueba
neo4j/01_neo4j_crear_bd.cypher        restricciones e índices
neo4j/02_neo4j_usuarios_roles.cypher  diseño de roles del grafo (AuraDB Free no lo permite; ver encabezado)
neo4j/03_neo4j_datos_iniciales.cypher plan de estudios y seriación
.streamlit/secrets.toml.example       qué secrets pide la app en Streamlit Cloud
seed/datos.py                  datos de prueba (de aquí se generan los dos scripts 03)
```

## Puesta en marcha (todo desde el navegador)

1. **Neon**: crear proyecto (base `neondb`) → *SQL Editor* → pegar y correr `sql/01`, `sql/02` y `sql/03`, en ese orden.
2. **AuraDB**: en la instancia → *Query* → pegar y correr `neo4j/01` y `neo4j/03`.
3. **GitHub**: *Settings → Secrets and variables → Actions* → agregar `PG_HOST`, `PG_DATABASE`,
   `RESPALDO_CLAVE`, `PG_ADMIN_USUARIO`, `PG_ADMIN_CLAVE`, `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`.
   Probar con *Actions → Respaldo remoto → Run workflow*.
4. **Streamlit Community Cloud**: *Create app* → este repositorio, rama `main`, archivo `app.py` →
   *Advanced settings → Secrets*: pegar `.streamlit/secrets.toml.example` con los datos reales.

## Usuarios de prueba

| Usuario | Contraseña | Rol |
|---|---|---|
| `admin_mapa` | `Admin#Mapa-2026` | administrador |
| `coord_mapa` | `Coord#Mapa-2026` | coordinador académico |
| `consulta_mapa` | `Consulta#Mapa-2026` | solo lectura |
| `respaldo_mapa` | `Respaldo#Mapa-2026` | solo lectura, para respaldos |

Son usuarios de PostgreSQL. En Neo4j la app usa la credencial de la instancia de Aura y aplica los
mismos permisos según el rol (AuraDB Free no permite usuarios ni roles propios).

## Si cambian los datos de prueba

Editen `seed/datos.py` y regeneren los scripts 03: `python -m seed.generar_scripts`.
