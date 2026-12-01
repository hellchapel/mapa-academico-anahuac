"""
Mapa Académico Anáhuac Mayab · Sistema de inscripciones
Interfaz web (Streamlit) sobre PostgreSQL (relacional) y Neo4j (grafo).

  streamlit run app.py
"""

from html import escape
from pathlib import Path

import pandas as pd
import streamlit as st

from mapa import concurrencia, grafo, relacional, seguridad, servicios, tema
from mapa.concurrencia import mensaje
from mapa.conexion import ErrorConexion, Sesion, destinos
from mapa.flujograma import generar_svg
from seed.datos import CARRERA, COLUMNA, GRUPO_DEMO

LOGO = Path(__file__).parent / "assets" / "logo-anahuac-mayab.png"

st.set_page_config(page_title="Mapa Académico · Anáhuac Mayab", layout="wide")


def tabla(filas, columnas=None):
    df = pd.DataFrame(filas)
    if columnas and not df.empty:
        df = df[[c for c in columnas if c in df.columns]].rename(columns=columnas)
    st.dataframe(df, hide_index=True, width="stretch")


def accion(funcion, *args, ok=None):
    """Ejecuta una operación y muestra el error de la base si la rechaza.
    Regresa True si salió bien (para hacer st.rerun() fuera del try)."""
    try:
        funcion(*args)
    except Exception as e:  # noqa: BLE001 — cualquier rechazo se muestra en pantalla
        st.error(mensaje(e))
        return False
    if ok:
        st.session_state["aviso"] = ok
    return True


# ---------------------------------------------------------------------------
# Inicio de sesión
# ---------------------------------------------------------------------------

if "sesion" not in st.session_state:
    c1, c2, c3 = st.columns([1, 1.3, 1])
    with c2:
        if LOGO.exists():
            st.image(str(LOGO), width=220)
        st.title("Mapa Académico")
        st.caption("Sistema de inscripciones · PostgreSQL + Neo4j")
        with st.form("login"):
            usuario = st.text_input("Usuario de base de datos", placeholder="coord_mapa")
            clave = st.text_input("Contraseña", type="password")
            entrar = st.form_submit_button("Entrar", type="primary", width="stretch")
        d = destinos()
        st.caption(f"PostgreSQL: {d.pg_host}/{d.pg_database}  \n"
                   f"Neo4j: {d.neo4j_uri}")
        if entrar and usuario:
            try:
                st.session_state.sesion = Sesion(usuario.strip(), clave)
                st.rerun()
            except ErrorConexion as e:
                st.error(f"No se pudo iniciar sesión.\n\n{e}")
    st.stop()

s: Sesion = st.session_state.sesion
ES_ADMIN = s.rol == "rol_admin"
PUEDE_EDITAR = s.rol in ("rol_admin", "rol_coordinador")

if aviso := st.session_state.pop("aviso", None):
    st.toast(aviso, icon="✅")

# ---------------------------------------------------------------------------
# Barra lateral
# ---------------------------------------------------------------------------

if LOGO.exists():
    st.sidebar.image(str(LOGO))
st.sidebar.title("Mapa Académico")
st.sidebar.caption(CARRERA["nombre"])

alumnos = relacional.listar_alumnos(s)
alumno = None
if alumnos:
    etiquetas = {a["matricula"]: f"{a['nombre']} ({a['matricula']})" for a in alumnos}
    matricula = st.sidebar.selectbox("Alumno", list(etiquetas), format_func=etiquetas.get)
    alumno = next(a for a in alumnos if a["matricula"] == matricula)
else:
    st.sidebar.warning("No hay alumnos registrados.")

st.sidebar.html(tema.tarjeta_conexion(s.info(), s.usuario, s.rol))
if st.sidebar.button("Cerrar sesión", width="stretch"):
    s.cerrar()
    del st.session_state.sesion
    st.rerun()

materias = grafo.listar_materias(s, CARRERA["clave"])
nombre_materia = {m["clave"]: m["nombre"] for m in materias}
clave_por_nombre = {m["nombre"]: m["clave"] for m in materias}
profesor_nombre = relacional.nombres_profesores(s)
periodo = relacional.periodo_actual(s)
aprobadas = relacional.aprobadas(s, alumno["matricula"]) if alumno else []


def fmt_materia(clave):
    return f"{clave} · {nombre_materia.get(clave, '')}"


def indice(nombre):
    claves = list(nombre_materia)
    clave = clave_por_nombre.get(nombre)
    return claves.index(clave) if clave in claves else 0


(tab_avance, tab_inscr, tab_materia, tab_grupos, tab_admin,
 tab_seg, tab_conc, tab_resp) = st.tabs([
    "Mi avance", "Inscripción", "Explorar materia", "Grupos", "Administrar",
    "Seguridad", "Concurrencia", "Respaldo"])

# ---------------------------------------------------------------------------
# Mi avance  (historial de PostgreSQL + plan de estudios de Neo4j)
# ---------------------------------------------------------------------------

with tab_avance:
    if alumno:
        av = grafo.avance(s, CARRERA["clave"], aprobadas)
        critica = grafo.ruta_critica(s, CARRERA["clave"], aprobadas)
        res = relacional.resumen_alumno(s, alumno["matricula"])

        st.html(tema.barra_progreso(av["creditos_aprobados"], av["creditos_total"], av["porcentaje"]))
        st.html(tema.tarjetas([
            (f"{av['porcentaje']} %", "Avance en créditos"),
            (f"{av['materias_aprobadas']} / {av['materias_total']}", "Materias aprobadas"),
            (res["promedio"] if res and res["promedio"] is not None else "—", "Promedio"),
            (critica["semestres_minimos"], "Semestres mínimos restantes"),
        ]))
        if critica["cadena"]:
            st.caption("Ruta crítica: " + " → ".join(critica["cadena"]))

        st.subheader("Flujograma")
        libres = {d["clave"] for d in grafo.disponibles(s, CARRERA["clave"], aprobadas)}
        hechas = set(aprobadas)

        def estado(clave):
            if clave in hechas:
                return "aprobada"
            return "disponible" if clave in libres else "bloqueada"

        st.markdown(generar_svg(materias, estado, COLUMNA), unsafe_allow_html=True)

        c1, c2 = st.columns([1, 1.4])
        with c1:
            st.markdown("#### Avance por semestre")
            tabla(av["por_semestre"], {
                "semestre": "Semestre", "materias": "Materias", "aprobadas": "Aprobadas",
                "creditos": "Créditos", "creditos_aprobados": "Créditos aprobados"})
        with c2:
            st.markdown("#### Kárdex")
            tabla(relacional.kardex(s, alumno["matricula"]), {
                "clave": "Clave", "materia": "Materia", "calificacion": "Calificación",
                "periodo": "Periodo", "registrada_por": "Registró"})

# ---------------------------------------------------------------------------
# Inscripción  (seriación en Neo4j → cupo en PostgreSQL)
# ---------------------------------------------------------------------------

with tab_inscr:
    if alumno and periodo:
        estado_periodo = "abiertas" if periodo["inscripciones_abiertas"] else "cerradas"
        st.subheader(f"Inscripción · {periodo['nombre']}")
        st.caption(f"Inscripciones {estado_periodo}. Se muestran solo los grupos de materias "
                   "que el alumno puede tomar según la seriación (consulta al grafo).")

        actuales = relacional.inscripciones_alumno(s, alumno["matricula"], periodo["id"])
        st.markdown("#### Materias inscritas")
        if actuales:
            tabla(actuales, {"clave": "Clave", "materia": "Materia", "numero": "Grupo",
                             "horario": "Horario", "salon": "Salón"})
            if PUEDE_EDITAR:
                c1, c2 = st.columns([3, 1])
                baja = c1.selectbox("Dar de baja", [a["grupo_id"] for a in actuales],
                                    format_func=lambda g: next(
                                        f"{a['clave']} · {a['materia']} (grupo {a['numero']})"
                                        for a in actuales if a["grupo_id"] == g))
                if c2.button("Dar de baja", key="baja") and accion(
                        relacional.dar_baja, s, alumno["matricula"], baja, ok="Baja registrada"):
                    st.rerun()
        else:
            st.caption("Todavía no tiene materias inscritas en este periodo.")

        st.markdown("#### Grupos disponibles")
        disp = grafo.disponibles(s, CARRERA["clave"], aprobadas)
        ya = {a["clave"] for a in actuales}
        claves = [d["clave"] for d in disp if d["clave"] not in ya]
        opciones = relacional.grupos(s, periodo["id"], claves)
        if opciones:
            tabla(opciones, {"materia_clave": "Clave", "materia": "Materia", "numero": "Grupo",
                             "profesor": "Profesor", "horario": "Horario", "salon": "Salón",
                             "cupo_max": "Cupo", "lugares_libres": "Lugares libres"})
            if PUEDE_EDITAR:
                c1, c2 = st.columns([3, 1])
                gid = c1.selectbox("Grupo", [g["id"] for g in opciones],
                                   format_func=lambda i: next(
                                       f"{g['materia_clave']} · {g['materia']} · grupo {g['numero']} "
                                       f"({g['lugares_libres']} lugares)"
                                       for g in opciones if g["id"] == i))
                if c2.button("Inscribir", type="primary") and accion(
                        servicios.inscribir, s, alumno["matricula"], gid, ok="Inscripción registrada"):
                    st.rerun()
            else:
                st.caption("Tu rol solo permite consultar.")
        else:
            st.caption("No hay grupos abiertos de las materias que puede tomar.")

# ---------------------------------------------------------------------------
# Explorar materia  (recorridos del grafo)
# ---------------------------------------------------------------------------

with tab_materia:
    clave = st.selectbox("Materia", list(nombre_materia), format_func=fmt_materia,
                         index=indice("Ecuaciones diferenciales"))
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### Cadena de prerrequisitos")
        cadena = grafo.cadena_prerrequisitos(s, clave, aprobadas)
        if cadena:
            for c in cadena:
                c["aprobada"] = "Sí" if c["aprobada"] else "No"
            tabla(cadena, {"clave": "Clave", "nombre": "Materia", "nivel": "Distancia",
                           "aprobada": "Aprobada por el alumno"})
        else:
            st.caption("No tiene prerrequisitos.")
    with c2:
        st.markdown("#### Profesores que la pueden impartir")
        ids = grafo.profesores_de_materia(s, clave)
        if ids:
            tabla([{"id": i, "nombre": profesor_nombre.get(i, "?")} for i in ids],
                  {"id": "ID", "nombre": "Profesor"})
        else:
            st.caption("No hay profesores registrados para esta materia.")

    st.markdown("#### Ruta de seriación entre dos materias")
    c1, c2 = st.columns(2)
    origen = c1.selectbox("Desde", list(nombre_materia), format_func=fmt_materia, key="origen",
                          index=indice("Algoritmos y programación"))
    meta = c2.selectbox("Hasta", list(nombre_materia), format_func=fmt_materia, key="meta",
                        index=indice("Practicum de tecnologías de la información II"))
    if st.button("Buscar ruta"):
        ruta = grafo.ruta_entre_materias(s, origen, meta) if origen != meta else None
        if ruta:
            st.html(tema.aviso(escape("  →  ".join(ruta["ruta"]))))
        else:
            st.warning("No hay una cadena de seriación entre esas materias.")

# ---------------------------------------------------------------------------
# Grupos del periodo
# ---------------------------------------------------------------------------

with tab_grupos:
    periodos = relacional.listar_periodos(s)
    if periodos:
        nombres_p = {p["id"]: p["nombre"] for p in periodos}
        pid = st.selectbox("Periodo", list(nombres_p), format_func=nombres_p.get,
                           index=list(nombres_p).index(periodo["id"]) if periodo else 0)
        lista = relacional.grupos(s, pid)
        tabla(lista, {"materia_clave": "Clave", "materia": "Materia", "numero": "Grupo",
                      "profesor": "Profesor", "horario": "Horario", "salon": "Salón",
                      "cupo_max": "Cupo", "inscritos": "Inscritos",
                      "lugares_libres": "Libres", "version": "Versión"})
        if ES_ADMIN:
            p = next(x for x in periodos if x["id"] == pid)
            texto = "Cerrar inscripciones" if p["inscripciones_abiertas"] else "Abrir inscripciones"
            if st.button(texto) and accion(relacional.abrir_cerrar_periodo, s, pid,
                                           not p["inscripciones_abiertas"], ok="Periodo actualizado"):
                st.rerun()

        if lista:
            st.markdown("#### Detalle de un grupo")
            gid = st.selectbox("Grupo", [g["id"] for g in lista], key="grupo_det",
                               format_func=lambda i: next(f"{g['materia_clave']} · {g['materia']} · "
                                                          f"grupo {g['numero']}" for g in lista
                                                          if g["id"] == i))
            g = next(x for x in lista if x["id"] == gid)
            c1, c2 = st.columns(2)
            with c1:
                st.caption(f"Inscritos ({g['inscritos']} de {g['cupo_max']})")
                tabla(relacional.alumnos_de_grupo(s, gid),
                      {"matricula": "Matrícula", "nombre": "Alumno", "fecha": "Fecha"})
            with c2:
                if PUEDE_EDITAR:
                    profs = [None] + grafo.profesores_de_materia(s, g["materia_clave"])
                    actual = s.sql("SELECT profesor_id FROM grupo WHERE id = %s", (gid,))[0]["profesor_id"]
                    with st.form("editar_grupo"):
                        st.caption(f"Editar grupo · versión {g['version']} "
                                   "(si alguien más lo cambia antes de que guardes, se rechaza)")
                        prof = st.selectbox("Profesor", profs,
                                            index=profs.index(actual) if actual in profs else 0,
                                            format_func=lambda i: profesor_nombre.get(i, "Sin asignar"))
                        hor = st.text_input("Horario", g["horario"] or "")
                        sal = st.text_input("Salón", g["salon"] or "")
                        cupo = st.number_input("Cupo", 1, 200, int(g["cupo_max"]))
                        if st.form_submit_button("Guardar") and accion(
                                servicios.actualizar_grupo, s, gid, prof, hor, sal, int(cupo),
                                g["version"], ok="Grupo actualizado"):
                            st.rerun()

            if PUEDE_EDITAR:
                with st.expander("Crear grupo"):
                    with st.form("crear_grupo", clear_on_submit=True):
                        c1, c2, c3 = st.columns([3, 1, 1])
                        cl = c1.selectbox("Materia", list(nombre_materia), format_func=fmt_materia)
                        num = c2.number_input("Número", 1, 20, 1)
                        cupo = c3.number_input("Cupo", 1, 200, 30)
                        c4, c5, c6 = st.columns(3)
                        prof = c4.selectbox("Profesor", list(profesor_nombre),
                                            format_func=profesor_nombre.get)
                        hor = c5.text_input("Horario")
                        sal = c6.text_input("Salón")
                        if st.form_submit_button("Crear") and accion(
                                servicios.crear_grupo, s, pid, cl, int(num), prof, hor, sal,
                                int(cupo), ok="Grupo creado"):
                            st.rerun()

# ---------------------------------------------------------------------------
# Administrar (CRUD sobre ambas bases)
# ---------------------------------------------------------------------------

with tab_admin:
    if not PUEDE_EDITAR:
        st.info("Tu rol (consulta) solo permite ver la información. "
                "Prueba en la pestaña Seguridad qué te dejan hacer las bases.")
    a_alum, a_hist, a_prof, a_mat = st.tabs(["Alumnos", "Calificaciones", "Profesores", "Materias"])

    # --- Alumnos (PostgreSQL) ------------------------------------------------
    with a_alum:
        tabla(alumnos, {"matricula": "Matrícula", "nombre": "Nombre", "correo": "Correo",
                        "carrera_clave": "Carrera", "version": "Versión"})
        if alumnos and alumnos[0]["correo"] is None:
            st.caption("Tu rol no tiene permiso para ver la columna correo (privilegio por columna).")
        if PUEDE_EDITAR:
            with st.form("crear_alumno", clear_on_submit=True):
                st.markdown("**Registrar alumno**")
                c1, c2, c3 = st.columns(3)
                mat = c1.text_input("Matrícula (8 dígitos)")
                nom = c2.text_input("Nombre")
                cor = c3.text_input("Correo")
                if st.form_submit_button("Registrar") and mat and nom and accion(
                        relacional.crear_alumno, s, mat.strip(), nom.strip(), cor.strip(),
                        CARRERA["clave"], ok="Alumno registrado"):
                    st.rerun()
            if alumno:
                with st.form("editar_alumno"):
                    st.markdown(f"**Editar o eliminar** a {alumno['nombre']} ({alumno['matricula']}) "
                                f"· versión {alumno['version']}")
                    c1, c2 = st.columns(2)
                    nom = c1.text_input("Nombre", alumno["nombre"])
                    cor = c2.text_input("Correo", alumno["correo"] or "")
                    c3, c4 = st.columns(2)
                    if c3.form_submit_button("Guardar cambios") and accion(
                            relacional.actualizar_alumno, s, alumno["matricula"], nom, cor,
                            alumno["version"], ok="Alumno actualizado"):
                        st.rerun()
                    if c4.form_submit_button("Eliminar alumno", type="primary") and accion(
                            relacional.eliminar_alumno, s, alumno["matricula"], ok="Alumno eliminado"):
                        st.rerun()

    # --- Calificaciones (PostgreSQL, validadas con el grafo) -----------------
    with a_hist:
        if alumno:
            tabla(relacional.kardex(s, alumno["matricula"]),
                  {"clave": "Clave", "materia": "Materia", "calificacion": "Calificación",
                   "aprobada": "Aprobada", "periodo": "Periodo", "registrada_por": "Registró"})
            if PUEDE_EDITAR:
                with st.form("registrar_calificacion"):
                    st.markdown("**Registrar calificación**")
                    pendientes = [c for c in nombre_materia if c not in set(aprobadas)]
                    periodos = relacional.listar_periodos(s)
                    c1, c2, c3 = st.columns([3, 2, 1])
                    cl = c1.selectbox("Materia", pendientes, format_func=fmt_materia)
                    per = c2.selectbox("Periodo", [p["id"] for p in periodos],
                                       index=len(periodos) - 1,
                                       format_func=lambda i: next(p["nombre"] for p in periodos
                                                                  if p["id"] == i))
                    cal = c3.number_input("Calificación", 0.0, 10.0, 8.0, 0.5)
                    if st.form_submit_button("Registrar") and cl and accion(
                            servicios.registrar_calificacion, s, alumno["matricula"], cl, per, cal,
                            ok="Calificación registrada"):
                        st.rerun()

    # --- Profesores (PostgreSQL + Neo4j) ---------------------------------------
    with a_prof:
        profesores = relacional.listar_profesores(s)
        imparte = grafo.materias_por_profesor(s)
        for p in profesores:
            p["materias"] = len(imparte.get(p["id"], []))
        tabla(profesores, {"id": "ID", "nombre": "Nombre", "departamento": "Departamento",
                           "correo": "Correo", "materias": "Materias que puede impartir"})
        if PUEDE_EDITAR:
            with st.form("crear_profesor", clear_on_submit=True):
                st.markdown("**Registrar profesor** (se crea en PostgreSQL y en Neo4j a la vez)")
                c1, c2, c3, c4 = st.columns([1, 2, 2, 2])
                pid = c1.text_input("ID (P06)")
                nom = c2.text_input("Nombre")
                dep = c3.text_input("Departamento")
                cor = c4.text_input("Correo")
                if st.form_submit_button("Registrar") and pid and nom and accion(
                        servicios.crear_profesor, s, pid.strip().upper(), nom.strip(), dep.strip(),
                        cor.strip(), ok="Profesor registrado"):
                    st.rerun()
            if profesores:
                pid = st.selectbox("Profesor", [p["id"] for p in profesores],
                                   format_func=profesor_nombre.get, key="prof_admin")
                prof = next(p for p in profesores if p["id"] == pid)
                with st.form("editar_profesor"):
                    c1, c2, c3 = st.columns(3)
                    nom = c1.text_input("Nombre", prof["nombre"])
                    dep = c2.text_input("Departamento", prof["departamento"] or "")
                    cor = c3.text_input("Correo", prof["correo"] or "")
                    c4, c5 = st.columns(2)
                    if c4.form_submit_button("Guardar cambios") and accion(
                            relacional.actualizar_profesor, s, pid, nom, dep, cor, prof["version"],
                            ok="Profesor actualizado"):
                        st.rerun()
                    if c5.form_submit_button("Eliminar profesor", type="primary") and accion(
                            servicios.eliminar_profesor, s, pid, ok="Profesor eliminado"):
                        st.rerun()
                st.caption("Puede impartir (grafo): "
                           + (", ".join(fmt_materia(c) for c in imparte.get(pid, [])) or "ninguna"))
                c1, c2, c3 = st.columns([3, 1, 1])
                cl = c1.selectbox("Materia", list(nombre_materia), format_func=fmt_materia,
                                  key="prof_mat")
                if c2.button("Asignar") and accion(grafo.asignar_materia_profesor, s, pid, cl):
                    st.rerun()
                if c3.button("Quitar", key="quitar_prof_mat") and accion(
                        grafo.quitar_materia_profesor, s, pid, cl):
                    st.rerun()

    # --- Materias (PostgreSQL + Neo4j) -----------------------------------------
    with a_mat:
        tabla(materias, {"clave": "Clave", "nombre": "Materia", "creditos": "Créditos",
                         "semestre": "Semestre", "prerrequisitos": "Prerrequisitos",
                         "version": "Versión"})
        if PUEDE_EDITAR:
            with st.form("crear_materia", clear_on_submit=True):
                st.markdown("**Crear materia** (catálogo en PostgreSQL + nodo y seriación en Neo4j)")
                c1, c2, c3, c4 = st.columns([1, 3, 1, 1])
                cl = c1.text_input("Clave")
                nom = c2.text_input("Nombre")
                cr = c3.number_input("Créditos", 0.0, 12.0, 6.0, 0.5)
                se = c4.number_input("Semestre", 1, 9, 1)
                pres = st.multiselect("Prerrequisitos", list(nombre_materia), format_func=fmt_materia)
                if st.form_submit_button("Crear") and cl and nom and accion(
                        servicios.crear_materia, s, CARRERA["clave"], cl.strip().upper(),
                        nom.strip(), cr, int(se), pres, ok="Materia creada en ambas bases"):
                    st.rerun()

            st.markdown("**Editar materia**")
            cl = st.selectbox("Materia", list(nombre_materia), format_func=fmt_materia, key="mat_admin")
            m = next(x for x in materias if x["clave"] == cl)
            with st.form("editar_materia"):
                c1, c2, c3 = st.columns([3, 1, 1])
                nom = c1.text_input("Nombre", m["nombre"])
                cr = c2.number_input("Créditos", 0.0, 12.0, float(m["creditos"]), 0.5)
                se = c3.number_input("Semestre", 1, 9, int(m["semestre"]))
                c4, c5 = st.columns(2)
                if c4.form_submit_button("Guardar cambios") and accion(
                        servicios.actualizar_materia, s, CARRERA["clave"], cl, nom, cr, int(se),
                        m["version"], ok="Materia actualizada"):
                    st.rerun()
                if c5.form_submit_button("Eliminar materia", type="primary") and accion(
                        servicios.eliminar_materia, s, cl, ok="Materia eliminada"):
                    st.rerun()
            st.caption("Prerrequisitos actuales: "
                       + (", ".join(fmt_materia(p) for p in m["prerrequisitos"]) or "ninguno"))
            c1, c2, c3 = st.columns([3, 1, 1])
            pre = c1.selectbox("Prerrequisito", [c for c in nombre_materia if c != cl],
                               format_func=fmt_materia, key="pre_admin")
            if c2.button("Agregar", key="agregar_pre") and accion(
                    grafo.agregar_prerrequisito, s, cl, pre, ok="Prerrequisito agregado"):
                st.rerun()
            if c3.button("Quitar", key="quitar_pre") and accion(grafo.quitar_prerrequisito, s, cl, pre):
                st.rerun()

# ---------------------------------------------------------------------------
# Seguridad
# ---------------------------------------------------------------------------

with tab_seg:
    st.subheader("Modelo de seguridad")
    st.markdown(
        f"Estás conectado como **{s.usuario}**, con el rol **{s.rol}**. En PostgreSQL la app usa "
        "tu propio usuario, así que es la base la que acepta o rechaza cada operación. En Neo4j "
        "(AuraDB Free no permite roles propios) la app aplica la misma tabla de permisos según "
        "tu rol, y en la consola de Aura cada integrante entra con su rol de Aura (Admin, "
        "Member o Viewer).")
    tabla([
        {"rol": "rol_admin", "usuario": "admin_mapa",
         "puede": "Todo sobre los datos; abrir/cerrar periodos; ver la bitácora; borrar materias"},
        {"rol": "rol_coordinador", "usuario": "coord_mapa",
         "puede": "Alumnos, profesores, materias, grupos, inscripciones y calificaciones. "
                  "No borra materias ni calificaciones, no ve la bitácora"},
        {"rol": "rol_consulta", "usuario": "consulta_mapa",
         "puede": "Solo lectura y sin ver correos de alumnos"},
        {"rol": "rol_respaldo", "usuario": "respaldo_mapa",
         "puede": "Solo lectura de todo, para el programa de respaldo"},
    ], {"rol": "Rol", "usuario": "Usuario", "puede": "Puede"})

    st.markdown("#### Prueba de permisos del usuario actual")
    st.caption("En PostgreSQL cada operación se intenta dentro de una transacción que se deshace "
               "al final: no cambia ningún dato.")
    if st.button("Probar mis permisos", type="primary"):
        tabla(seguridad.matriz_permisos(s), {"base": "Base", "operacion": "Operación",
                                             "resultado": "Resultado", "detalle": "Respuesta de la base"})

    st.markdown("#### Bitácora (últimos 50 cambios)")
    if ES_ADMIN:
        filas = relacional.bitacora(s)
        for f in filas:
            f["datos"] = str(f["datos"])[:120]
        tabla(filas, {"fecha": "Fecha", "usuario": "Usuario", "tabla": "Tabla",
                      "operacion": "Operación", "datos": "Datos"})
    else:
        try:
            relacional.bitacora(s, 1)
        except Exception as e:  # noqa: BLE001
            st.warning(f"Tu rol no puede ver la bitácora. Respuesta de la base: {mensaje(e)}")

# ---------------------------------------------------------------------------
# Concurrencia
# ---------------------------------------------------------------------------

with tab_conc:
    if not PUEDE_EDITAR:
        st.info("Las demostraciones escriben datos: entra como coord_mapa o admin_mapa.")
    elif periodo:
        st.subheader("1 · PostgreSQL: varios alumnos por el último lugar")
        st.caption("Todos intentan inscribirse en el mismo grupo en el mismo instante. "
                   "inscribir_alumno() bloquea la fila del grupo (SELECT … FOR UPDATE), así que "
                   "las transacciones pasan una por una y solo entran las que caben.")
        lista = relacional.grupos(s, periodo["id"])
        demo = next((g["id"] for g in lista if g["materia_clave"] == GRUPO_DEMO[0]
                     and g["numero"] == GRUPO_DEMO[1]), lista[0]["id"])
        gid = st.selectbox("Grupo", [g["id"] for g in lista], index=[g["id"] for g in lista].index(demo),
                           key="demo_grupo",
                           format_func=lambda i: next(f"{g['materia_clave']} · {g['materia']} · grupo "
                                                      f"{g['numero']} ({g['lugares_libres']} libres)"
                                                      for g in lista if g["id"] == i))
        g = relacional.grupo(s, gid)
        candidatos = [a["matricula"] for a in alumnos]
        sugeridos = ["00400004", "00400005", "00400006", "00400007", "00400008"]
        quienes = st.multiselect("Alumnos (máximo 6)", candidatos,
                                 default=[m for m in sugeridos if m in candidatos],
                                 format_func=lambda m: etiquetas[m], max_selections=6)
        st.caption(f"Estado actual: {g['inscritos']} inscritos de {g['cupo_max']} "
                   f"({g['lugares_libres']} libres).")
        c1, c2 = st.columns(2)
        if c1.button("Lanzar inscripciones simultáneas", type="primary", disabled=len(quienes) < 2):
            antes, filas, despues = concurrencia.ultimo_lugar(s, gid, quienes)
            tabla(filas, {"quien": "Alumno", "resultado": "Resultado", "detalle": "Detalle",
                          "termino_en_ms": "Terminó (ms)"})
            st.html(tema.aviso(f"Antes: {antes['inscritos']}/{antes['cupo_max']} inscritos · "
                               f"Después: {despues['inscritos']}/{despues['cupo_max']}. "
                               "Nunca se rebasa el cupo."))
        if c2.button("Reiniciar el grupo (dar de baja a todos)"):
            for a in relacional.alumnos_de_grupo(s, gid):
                accion(relacional.dar_baja, s, a["matricula"], gid)
            st.rerun()

        st.divider()
        st.subheader("2 · PostgreSQL: dos coordinadores editan el mismo grupo")
        st.caption("Los dos abren el grupo (misma versión) y guardan un salón distinto al mismo "
                   "tiempo. El segundo se rechaza en lugar de borrar sin saberlo el cambio del "
                   "primero (actualización perdida).")
        c1, c2 = st.columns(2)
        sa = c1.text_input("Salón que guarda el coordinador A", "A-201")
        sb = c2.text_input("Salón que guarda el coordinador B", "B-305")
        if st.button("Guardar los dos al mismo tiempo"):
            antes, filas, despues = concurrencia.edicion_simultanea(s, gid, sa, sb)
            tabla(filas, {"quien": "Quién", "resultado": "Resultado", "detalle": "Detalle",
                          "termino_en_ms": "Terminó (ms)"})
            st.html(tema.aviso(f"Versión {antes['version']} → {despues['version']} · salón final: "
                               f"{escape(despues['salon'] or '')}"))

        st.divider()
        st.subheader("3 · Neo4j: seriaciones opuestas al mismo tiempo")
        st.caption("Usuario 1 agrega «A requiere B» y usuario 2 «B requiere A» en el mismo "
                   "instante. Sin control, los dos revisan, no ven ciclo y los dos escriben. "
                   "Con control, la transacción bloquea las dos materias antes de revisar.")
        c1, c2 = st.columns(2)
        a = c1.selectbox("Materia A", list(nombre_materia), format_func=fmt_materia, key="demo_a",
                         index=indice("Redes avanzadas"))
        b = c2.selectbox("Materia B", list(nombre_materia), format_func=fmt_materia, key="demo_b",
                         index=indice("Programación para internet"))
        con_control = st.toggle("Con control de concurrencia (candados en la transacción)", True)
        c1, c2 = st.columns(2)
        if c1.button("Lanzar las dos transacciones", type="primary", disabled=a == b):
            filas, ciclo = concurrencia.seriacion_cruzada(s, a, b, con_control)
            tabla(filas, {"quien": "Quién", "resultado": "Resultado", "detalle": "Detalle",
                          "termino_en_ms": "Terminó (ms)"})
            if ciclo:
                st.error(f"Quedó una seriación circular: {a} → {b} → {a}. "
                         "Usa «Limpiar» para quitarla.")
            else:
                st.html(tema.aviso("Sin ciclo: solo una de las dos seriaciones se guardó."))
        if c2.button("Limpiar (quitar ambas seriaciones)"):
            accion(concurrencia.limpiar_seriacion_cruzada, s, a, b, ok="Seriaciones de prueba quitadas")
            st.rerun()

# ---------------------------------------------------------------------------
# Respaldo
# ---------------------------------------------------------------------------

with tab_resp:
    from respaldo import github

    st.subheader("Respaldo remoto")
    st.caption("Todos los días a las 02:00 GitHub Actions se conecta por internet a las dos bases "
               "con el usuario de solo lectura respaldo_mapa, hace pg_dump del esquema y una "
               "exportación del grafo, verifica las huellas SHA-256 y guarda la copia en GitHub "
               "durante 7 días. Restaurar: Actions → Restaurar respaldo → Run workflow.")
    if not github.configurado():
        st.info("Faltan los secrets GH_REPO y GH_TOKEN para manejar el respaldo desde aquí. "
                "Se puede lanzar directo en GitHub: Actions → Respaldo remoto → Run workflow.")
    else:
        if ES_ADMIN:
            if st.button("Respaldar ahora", type="primary"):
                try:
                    github.lanzar_respaldo()
                    st.success("Respaldo lanzado en GitHub Actions. Tarda alrededor de un minuto; "
                               "pulsa Actualizar para ver su estado.")
                except Exception as e:  # noqa: BLE001
                    st.error(f"No se pudo lanzar el respaldo: {e}")
        else:
            st.caption("Solo el administrador puede lanzar respaldos desde aquí.")
        st.button("Actualizar")
        try:
            filas = github.ultimos_respaldos()
            st.dataframe(pd.DataFrame(filas), hide_index=True, width="stretch",
                         column_config={"enlace": st.column_config.LinkColumn("Detalle", display_text="Abrir"),
                                        "ejecucion": "Run id", "numero": "N.º", "fecha": "Fecha",
                                        "origen": "Origen", "estado": "Estado"})
        except Exception as e:  # noqa: BLE001
            st.error(f"No se pudo consultar GitHub: {e}")
        st.markdown(f"[Ver todos los respaldos en GitHub](https://github.com/{github.repo()}/actions/workflows/respaldo.yml)")
