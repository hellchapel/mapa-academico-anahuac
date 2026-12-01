# Guion del video (25 puntos) · ~10 minutos

**Los tres integrantes tienen que hablar.**

Antes de grabar: datos recién cargados (correr otra vez `sql/03` en Neon y `neo4j/03` en Aura), la app
abierta en su URL de Streamlit, y en otras pestañas el *SQL Editor* de Neon, *Query* de AuraDB y la
página *Actions* del repositorio, para mostrar los cambios dentro de cada base.

## 0. Presentación (30 s)
- Integrantes y rol de cada uno. Qué hace el sistema en una frase: inscribir alumnos respetando la
  seriación (Neo4j) y el cupo (PostgreSQL).

## 1. Conexión remota (1 min)
- Abrir la app en su URL de Streamlit Cloud y entrar como `coord_mapa`.
- Señalar la tarjeta de la barra lateral: servidor de Neon con el candado de SSL y servidor de AuraDB.
- En el SQL Editor de Neon: `SELECT usename, client_addr, ssl FROM pg_stat_activity JOIN pg_stat_ssl USING (pid) WHERE usename LIKE '%_mapa';`
  muestra la conexión de la app, desde otra red y con SSL.

## 2. Funcionamiento y cambios en cada base (3 min)
1. **Mi avance** de Sofía Rivero: debe Cálculo multivariado, Ecuaciones diferenciales sale bloqueada.
2. **Inscripción**: inscribir a Sofía en Cálculo multivariado.
   - Neon SQL Editor: `SELECT * FROM academico.inscripcion WHERE alumno_matricula = '00410001';` → aparece la fila.
   - `SELECT inscritos FROM academico.grupo WHERE materia_clave = 'IT403';` → subió a 1.
3. **Administrar → Materias**: crear `IT910 · Bases de datos distribuidas`, semestre 6, prerrequisito IT506.
   - Neon SQL Editor: `SELECT * FROM academico.materia WHERE clave = 'IT910';`
   - Aura Query: `MATCH (m:Materia {clave:'IT910'})-[r]-(x) RETURN m, r, x` → nodo y relaciones.
4. **Administrar → Profesores**: asignar IT910 a la Dra. Mariana Ancona → en Neo4j aparece `PUEDE_IMPARTIR`.
5. **Administrar → Calificaciones**: intentar aprobar Ecuaciones diferenciales a Sofía → rechazo por seriación.

## 3. Seguridad (2 min)
- Pestaña **Seguridad → Probar mis permisos** como `coord_mapa`: lo que acepta y rechaza cada base.
- Cerrar sesión, entrar como `consulta_mapa`, repetir: casi todo rechazado; en Alumnos no se ve el correo.
- Como `coord_mapa`, intentar **Eliminar materia** → “PostgreSQL negó el permiso”.
- Entrar como `admin_mapa` → bitácora con usuario y operación de lo que se hizo en el paso 2.
- Mostrar `sql/02_...` y explicar que en AuraDB Free los roles son los de Aura: un integrante entra a
  Query con su cuenta *Viewer* e intenta un `CREATE` → Neo4j lo rechaza.

## 4. Concurrencia (2 min)
- **Demo 1**: reiniciar el grupo, lanzar 5 inscripciones simultáneas → 1 aceptada, 4 rechazadas. Explicar `FOR UPDATE`.
- **Demo 2**: dos coordinadores guardan el mismo grupo → el segundo se rechaza (columna `version`).
- **Demo 3** (Neo4j): con el interruptor apagado, las dos seriaciones entran y queda un ciclo (mostrar el mensaje
  rojo y en Aura Query `MATCH p=(a:Materia)-[:REQUIERE*]->(a) RETURN p`). Limpiar, encender el interruptor,
  repetir → solo entra una.

## 5. Respaldo (1.5 min)
- En GitHub: *Actions → Respaldo remoto*: mostrar que corre cada día a las 02:00 y pulsar *Run workflow*
  (o **Respaldar ahora** en la app como `admin_mapa`).
- Abrir la ejecución: los pasos, el resumen con el manifiesto y el artifact descargable.
- (Si da tiempo) Borrar en Neon las calificaciones de un alumno, correr *Restaurar respaldo* con el run id
  y mostrar que regresaron.

## Cierre (20 s)
- Qué base resuelve qué y por qué (una frase cada una).
