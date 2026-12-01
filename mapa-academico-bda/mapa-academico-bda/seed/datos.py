"""
Datos iniciales del Mapa Académico.

Materias, créditos, semestre y posición en el flujograma: mapa curricular de
Ingeniería en Tecnologías de la Información y Negocios Digitales (Modelo Educativo
Anáhuac 2020-2025). No se incluyen talleres ni espacios de electiva.

La seriación del plan publicado no viene en el folleto: se tomó del plan de Ingeniería
en Sistemas y Tecnologías de Información de la Anáhuac para las materias que comparten
y, en el resto, del orden de los semestres. Corrígela con tu mapa curricular.

Las claves (IT101, IT203, ...) son internas: IT + semestre + columna del flujograma.
Profesores y alumnos son FICTICIOS, solo para pruebas y la demo.
"""

CARRERA = {
    "clave": "ITND",
    "nombre": "Ingeniería en Tecnologías de la Información y Negocios Digitales",
    "campus": "Anáhuac Mayab",
}

CREDITOS = {
    "Algoritmos y programación": 6, "Lenguajes orientados a objetos": 6,
    "Estructuras de datos y algoritmos": 6, "Arquitectura de computadoras": 7,
    "Inteligencia artificial": 6, "Planeación estratégica": 6, "Realidad virtual y aumentada": 4.5,
    "Probabilidad y estadística": 6, "Estadística inferencial": 6, "Métodos numéricos": 4.5,
    "Ingeniería de software I": 4.5, "Ingeniería de software II": 4.5,
    "Programación de dispositivos móviles": 6, "Practicum de tecnologías de la información I": 6,
    "Practicum de tecnologías de la información II": 6,
    "Matemáticas básicas para ingeniería y biotecnología": 0, "Cálculo diferencial": 6,
    "Cálculo integral": 6, "Cálculo multivariado": 6, "Electricidad y magnetismo": 6,
    "Contabilidad y costos para ingeniería": 6, "Calidad de software": 4.5,
    "Legislación informática": 6, "Informática en la cuarta revolución industrial": 4.5,
    "Álgebra lineal": 6, "Estática": 9, "Circuitos eléctricos": 9, "Sistemas operativos": 7,
    "Electrónica digital": 7, "Dinámica": 9, "Infraestructura y cómputo en la nube": 4.5,
    "Nuevas tecnologías en informática": 6,
    "Formación universitaria A": 3, "Matemáticas para computación": 6, "Redes de computadoras": 6,
    "Formación universitaria B": 3, "Ecuaciones diferenciales": 6, "Redes avanzadas": 6,
    "Seguridad informática y análisis forense": 6, "Ingeniería financiera": 6,
    "Introducción a la empresa": 6, "Habilidades universitarias para la comunicación": 0,
    "Bases de datos": 7, "Bases de datos avanzadas": 4.5, "Programación para internet": 6,
    "Implementación de sistemas integrados": 4.5, "Procesamiento inteligente de datos": 7,
    "Inteligencia de negocios": 7,
    "Liderazgo y desarrollo personal": 6, "Habilidades para el emprendimiento": 3,
    "Liderazgo y equipos de alto desempeño": 3, "Emprendimiento e innovación": 6,
    "Responsabilidad social y sustentabilidad": 6, "Innovación tecnológica con responsabilidad": 6,
    "Ser universitario": 6, "Antropología fundamental": 6, "Persona y trascendencia": 6,
    "Ética": 9, "Humanismo clásico y contemporáneo": 6,
}

# Flujograma: cada columna va de arriba (semestre 1) hacia abajo (semestre 9).
# None = casilla vacía en ese semestre.
COLUMNAS = [
    ["Algoritmos y programación", "Lenguajes orientados a objetos", "Estructuras de datos y algoritmos",
     None, "Arquitectura de computadoras", None, "Inteligencia artificial", "Planeación estratégica",
     "Realidad virtual y aumentada"],
    [None, "Probabilidad y estadística", "Estadística inferencial", "Métodos numéricos",
     "Ingeniería de software I", "Ingeniería de software II", "Programación de dispositivos móviles",
     "Practicum de tecnologías de la información I", "Practicum de tecnologías de la información II"],
    ["Matemáticas básicas para ingeniería y biotecnología", "Cálculo diferencial", "Cálculo integral",
     "Cálculo multivariado", "Electricidad y magnetismo", "Contabilidad y costos para ingeniería",
     "Calidad de software", "Legislación informática", "Informática en la cuarta revolución industrial"],
    ["Álgebra lineal", "Estática", "Circuitos eléctricos", "Sistemas operativos", "Electrónica digital",
     "Dinámica", "Infraestructura y cómputo en la nube", None, "Nuevas tecnologías en informática"],
    ["Formación universitaria A", "Matemáticas para computación", "Redes de computadoras",
     "Formación universitaria B", "Ecuaciones diferenciales", "Redes avanzadas", None,
     "Seguridad informática y análisis forense", "Ingeniería financiera"],
    ["Introducción a la empresa", "Habilidades universitarias para la comunicación", None,
     "Bases de datos", "Bases de datos avanzadas", "Programación para internet",
     "Implementación de sistemas integrados", "Procesamiento inteligente de datos",
     "Inteligencia de negocios"],
    ["Liderazgo y desarrollo personal", "Habilidades para el emprendimiento",
     "Liderazgo y equipos de alto desempeño", "Emprendimiento e innovación", None,
     "Responsabilidad social y sustentabilidad", "Innovación tecnológica con responsabilidad"],
    ["Ser universitario", "Antropología fundamental", "Persona y trascendencia", "Ética",
     "Humanismo clásico y contemporáneo"],
]

# Seriación aproximada: materia -> prerrequisitos (por nombre)
SERIACION = {
    "Lenguajes orientados a objetos": ["Algoritmos y programación"],
    "Estructuras de datos y algoritmos": ["Lenguajes orientados a objetos"],
    "Cálculo diferencial": ["Matemáticas básicas para ingeniería y biotecnología"],
    "Cálculo integral": ["Cálculo diferencial"],
    "Cálculo multivariado": ["Cálculo integral"],
    "Ecuaciones diferenciales": ["Cálculo multivariado"],
    "Electricidad y magnetismo": ["Cálculo multivariado"],
    "Métodos numéricos": ["Cálculo integral", "Algoritmos y programación"],
    "Estadística inferencial": ["Probabilidad y estadística"],
    "Procesamiento inteligente de datos": ["Estadística inferencial"],
    "Electrónica digital": ["Circuitos eléctricos"],
    "Arquitectura de computadoras": ["Circuitos eléctricos"],
    "Dinámica": ["Estática"],
    "Redes avanzadas": ["Redes de computadoras"],
    "Programación para internet": ["Redes de computadoras"],
    "Seguridad informática y análisis forense": ["Redes avanzadas"],
    "Bases de datos avanzadas": ["Bases de datos"],
    "Implementación de sistemas integrados": ["Bases de datos"],
    "Inteligencia de negocios": ["Bases de datos avanzadas"],
    "Infraestructura y cómputo en la nube": ["Sistemas operativos"],
    "Ingeniería de software I": ["Lenguajes orientados a objetos"],
    "Ingeniería de software II": ["Ingeniería de software I"],
    "Calidad de software": ["Ingeniería de software II"],
    "Practicum de tecnologías de la información I": ["Ingeniería de software II"],
    "Practicum de tecnologías de la información II": ["Practicum de tecnologías de la información I"],
    "Programación de dispositivos móviles": ["Lenguajes orientados a objetos"],
    "Inteligencia artificial": ["Lenguajes orientados a objetos"],
    "Ingeniería financiera": ["Contabilidad y costos para ingeniería"],
    "Planeación estratégica": ["Introducción a la empresa"],
    "Formación universitaria B": ["Formación universitaria A"],
    "Habilidades para el emprendimiento": ["Liderazgo y desarrollo personal"],
    "Liderazgo y equipos de alto desempeño": ["Liderazgo y desarrollo personal"],
    "Emprendimiento e innovación": ["Habilidades para el emprendimiento"],
    "Antropología fundamental": ["Ser universitario"],
    "Persona y trascendencia": ["Antropología fundamental"],
    "Ética": ["Antropología fundamental"],
    "Humanismo clásico y contemporáneo": ["Ética"],
    "Responsabilidad social y sustentabilidad": ["Ética"],
}

# Posición de cada materia: nombre -> (semestre, columna)
POSICION = {nombre: (fila + 1, col)
            for col, materias in enumerate(COLUMNAS)
            for fila, nombre in enumerate(materias) if nombre}

# Por semestre, en orden de columna: (nombre, créditos, [prerrequisitos por nombre])
PLAN = {s: [(n, CREDITOS[n], SERIACION.get(n, []))
            for n, (sem, _) in sorted(POSICION.items(), key=lambda kv: kv[1][1]) if sem == s]
        for s in range(1, 10)}

# Clave interna: IT + semestre + columna (IT101, IT203, ...)
CLAVE = {n: f"IT{s}{c + 1:02d}" for n, (s, c) in POSICION.items()}

# Columna fija de cada clave en el flujograma
COLUMNA = {CLAVE[n]: c for n, (_, c) in POSICION.items()}

# (clave, nombre, créditos, semestre, [claves de prerrequisitos])
MATERIAS = [(CLAVE[n], n, cr, s, [CLAVE[p] for p in pres])
            for s, materias in PLAN.items() for n, cr, pres in materias]

# Profesores ficticios: (id, nombre, departamento, correo, [materias que puede impartir])
_PROFESORES = [
    ("P01", "Dr. Jorge Sosa", "Matemáticas", "jorge.sosa@ejemplo.edu.mx",
     ["Matemáticas básicas para ingeniería y biotecnología", "Matemáticas para computación",
      "Cálculo diferencial", "Cálculo integral", "Cálculo multivariado", "Ecuaciones diferenciales",
      "Álgebra lineal", "Probabilidad y estadística", "Estadística inferencial", "Métodos numéricos"]),
    ("P02", "Ing. Carlos Pech", "Desarrollo de software", "carlos.pech@ejemplo.edu.mx",
     ["Algoritmos y programación", "Lenguajes orientados a objetos", "Estructuras de datos y algoritmos",
      "Ingeniería de software I", "Ingeniería de software II", "Calidad de software",
      "Programación de dispositivos móviles", "Programación para internet", "Inteligencia artificial",
      "Practicum de tecnologías de la información I", "Practicum de tecnologías de la información II"]),
    ("P03", "Dra. Mariana Ancona", "Datos e infraestructura", "mariana.ancona@ejemplo.edu.mx",
     ["Bases de datos", "Bases de datos avanzadas", "Implementación de sistemas integrados",
      "Procesamiento inteligente de datos", "Inteligencia de negocios", "Redes de computadoras",
      "Redes avanzadas", "Seguridad informática y análisis forense", "Sistemas operativos",
      "Infraestructura y cómputo en la nube"]),
    ("P04", "Ing. Ricardo Baeza", "Física y electrónica", "ricardo.baeza@ejemplo.edu.mx",
     ["Estática", "Dinámica", "Circuitos eléctricos", "Electrónica digital", "Electricidad y magnetismo",
      "Arquitectura de computadoras", "Realidad virtual y aumentada", "Nuevas tecnologías en informática",
      "Informática en la cuarta revolución industrial"]),
    ("P05", "Dr. Héctor Rosado", "Humanidades y negocios", "hector.rosado@ejemplo.edu.mx",
     ["Ser universitario", "Antropología fundamental", "Persona y trascendencia", "Ética",
      "Humanismo clásico y contemporáneo", "Responsabilidad social y sustentabilidad",
      "Liderazgo y desarrollo personal", "Liderazgo y equipos de alto desempeño",
      "Habilidades para el emprendimiento", "Emprendimiento e innovación",
      "Innovación tecnológica con responsabilidad", "Formación universitaria A",
      "Formación universitaria B", "Habilidades universitarias para la comunicación",
      "Introducción a la empresa", "Contabilidad y costos para ingeniería", "Planeación estratégica",
      "Ingeniería financiera", "Legislación informática"]),
]
PROFESORES = [(i, n, d, c, [CLAVE[m] for m in ms]) for i, n, d, c, ms in _PROFESORES]

# Periodos: (nombre, inicio, fin, inscripciones abiertas). El último es el que
# se está inscribiendo; los anteriores son historial.
PERIODOS = [
    ("Otoño 2023", "2023-08-07", "2023-12-09", False),
    ("Primavera 2024", "2024-01-08", "2024-05-11", False),
    ("Otoño 2024", "2024-08-05", "2024-12-07", False),
    ("Primavera 2025", "2025-01-13", "2025-05-10", False),
    ("Otoño 2025", "2025-08-04", "2025-12-06", False),
    ("Primavera 2026", "2026-01-12", "2026-05-09", False),
    ("Otoño 2026", "2026-08-03", "2026-12-05", False),
    ("Primavera 2027", "2027-01-11", "2027-05-08", True),
]
PERIODO_ACTUAL = PERIODOS[-1][0]
PERIODO_HISTORIAL = PERIODOS[-2][0]
_HISTORICOS = [p[0] for p in PERIODOS[:-1]]

# Alumnos ficticios: (matrícula, nombre, correo, semestres terminados,
#                     materias que debe, {materia: calificación reprobatoria})
_ALUMNOS = [
    # Terminó 4º semestre pero reprobó Cálculo multivariado:
    # Ecuaciones diferenciales y Electricidad y magnetismo le quedan bloqueadas.
    ("00410001", "Sofía Rivero", "sofia.rivero@ejemplo.edu.mx", 4,
     ("Cálculo multivariado",), {"Cálculo multivariado": 5.0}),
    # Recién terminó 1er semestre.
    ("00420002", "Diego Herrera", "diego.herrera@ejemplo.edu.mx", 1, (), {}),
    # Va avanzada, pero debe Ingeniería de software II: se le bloquean los Practicum.
    ("00390003", "Mariana Pool", "mariana.pool@ejemplo.edu.mx", 7,
     ("Ingeniería de software II", "Calidad de software"), {"Ingeniería de software II": 4.5}),
    # Los siguientes van en 4º-6º semestre y todos pueden tomar Bases de datos
    # avanzadas: sirven para la demostración de concurrencia (grupo con 1 lugar).
    ("00400004", "Andrés Canché", "andres.canche@ejemplo.edu.mx", 4, (), {}),
    ("00400005", "Valeria Medina", "valeria.medina@ejemplo.edu.mx", 4, (), {}),
    ("00400006", "Emilio Novelo", "emilio.novelo@ejemplo.edu.mx", 4, ("Dinámica",), {}),
    ("00400007", "Regina Cámara", "regina.camara@ejemplo.edu.mx", 4, (), {}),
    ("00400008", "Luis Ek", "luis.ek@ejemplo.edu.mx", 4, (), {"Estática": 5.5}),
    ("00390009", "Fernanda Uc", "fernanda.uc@ejemplo.edu.mx", 6, (), {}),
    ("00390010", "Pablo Castillo", "pablo.castillo@ejemplo.edu.mx", 6, ("Redes avanzadas",), {}),
]


def _historial(semestres, excepto, reprobadas):
    """[(clave, calificación, periodo)] con cada semestre en su periodo real
    (el último terminado = Otoño 2026)."""
    filas = []
    for s in range(1, semestres + 1):
        periodo = _HISTORICOS[len(_HISTORICOS) - semestres + s - 1]
        for i, (n, _, _) in enumerate(PLAN[s]):
            if n in reprobadas:
                filas.append((CLAVE[n], reprobadas[n], periodo))
            if n in excepto:
                continue
            if n in reprobadas:   # la reprobó y luego la pasó en un periodo posterior
                continue
            filas.append((CLAVE[n], 9 - (i % 3) * 0.5 + (s % 2) * 0.5, periodo))
    # Reprobadas que luego sí acreditó (no están en "excepto"): aprobada en el siguiente periodo
    for n, cal in reprobadas.items():
        if n not in excepto:
            s = POSICION[n][0]
            periodo = _HISTORICOS[min(len(_HISTORICOS) - semestres + s, len(_HISTORICOS) - 1)]
            filas.append((CLAVE[n], 7.5, periodo))
    return filas


ALUMNOS = [(m, n, c, _historial(s, ex, rep)) for m, n, c, s, ex, rep in _ALUMNOS]

# Grupos del periodo actual: uno por materia del plan (cupo 30) con el primer
# profesor que puede impartirla. Además, un grupo de demostración con 1 lugar.
_HORARIOS = ["Lun/Mié 07:00-08:30", "Lun/Mié 08:30-10:00", "Lun/Mié 10:00-11:30",
             "Mar/Jue 07:00-08:30", "Mar/Jue 08:30-10:00", "Mar/Jue 11:30-13:00",
             "Lun/Mié 13:00-14:30", "Mar/Jue 13:00-14:30", "Vie 08:00-11:00"]
_PROF_DE = {}
for _pid, _, _, _, _ms in PROFESORES:
    for _c in _ms:
        _PROF_DE.setdefault(_c, _pid)

# (materia, número, profesor, horario, salón, cupo)
GRUPOS = [(clave, 1, _PROF_DE.get(clave), _HORARIOS[i % len(_HORARIOS)],
           f"{'ABCD'[i % 4]}-{101 + i % 12}", 30)
          for i, (clave, _, _, _, _) in enumerate(MATERIAS)]
GRUPO_DEMO = (CLAVE["Bases de datos avanzadas"], 2, "P03", "Vie 11:00-14:00", "LAB-3", 1)
GRUPOS.append(GRUPO_DEMO)
