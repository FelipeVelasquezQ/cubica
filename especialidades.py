"""
CUBICA — Catalogo de especialidades

Define, para cada especialidad de diseno, tres cosas:

    PATRONES     como se reconocen sus elementos en un plano
    UNIDADES     en que se mide cada elemento
    DEDUCCIONES  que elementos existen por relacion, aunque no se dibujen
    REQUISITOS   que informacion hace falta para poder cuantificar

El alcance es cuantificar a partir de disenos de terceros: contar y medir lo
que el diseno indica construir. No incluye verificacion de calculo — la carga
de un circuito, el diametro hidraulico o la capacidad termica son
responsabilidad del disenador de cada especialidad.
"""

# ==========================================================================
# ARQUITECTURA
# ==========================================================================
ARQ = {
    "nombre": "Arquitectura",
    "patrones": {
        "muro":          r"MURO|MAMPOST|TABIQUE|PARED|A-MUR",
        "puerta":        r"PUERTA|A-PUE|DOOR",
        "ventana":       r"VENTANA|A-VEN|WINDOW",
        "piso":          r"PISO|ACABADO|ENCHAPE|A-PIS",
        "cielo":         r"CIELO|A-CIE|CEILING",
        "fachada":       r"FACHADA|A-FAC",
        "escalera":      r"ESCALERA|A-ESC",
        "mobiliario":    r"MOBILIARIO|MUEBLE|A-MOB",
    },
    "unidades": {"muro":"m2","puerta":"und","ventana":"m2","piso":"m2",
                 "cielo":"m2","fachada":"m2","escalera":"m2","mobiliario":"und"},
    "deducciones": [
        ("muro","panete","todo muro lleva acabado en sus caras","area x numero de caras"),
        ("muro","pintura","todo panete se pinta","area de panete"),
        ("piso","guardaescoba","el piso remata en guardaescoba","perimetro menos vanos"),
        ("piso","mortero_nivelacion","el enchape requiere nivelacion previa","area de piso"),
        ("puerta","marco","toda puerta lleva marco","una por puerta"),
        ("cielo","angulo_borde","el cielo raso remata en angulo perimetral","perimetro"),
    ],
    "requisitos": {
        "altura_muro":   ("corte o alzado","la planta da la longitud, no la altura"),
        "cuadro_vanos":  ("cuadro de puertas y ventanas","define dimensiones y cantidad por tipo"),
        "acabado_piso":  ("planta de acabados o cuadro","define que material va en cada ambiente"),
    },
    "rangos": {"altura_muro": {"vivienda": (2.20,2.60), "institucional": (2.80,3.50),
                               "comercial": (3.00,4.50)}},
}

# ==========================================================================
# ESTRUCTURA
# ==========================================================================
EST = {
    "nombre": "Estructura",
    "patrones": {
        "zapata":        r"ZAPAT|E-ZAP",
        "pedestal":      r"PEDESTAL|DADO",
        "viga_cim":      r"VIGA.*CIM|VC-|E-VCI",
        "columna":       r"COLUMNA|HEA|HEB|E-COL",
        "viga":          r"VIGA|IPE|E-VIG",
        "correa":        r"CORREA|PHR|PERLIN",
        "cercha":        r"CERCHA|ARMADURA|TR-",
        "placa":         r"PLACA|LOSA|STEEL ?DECK|E-LOS",
        "muro_est":      r"MURO ?EST|PANTALLA",
        "riostra":       r"RIOSTRA|CONTRAVIENTO|TENSOR",
    },
    "unidades": {"zapata":"m3","pedestal":"m3","viga_cim":"m3","columna":"kg",
                 "viga":"kg","correa":"kg","cercha":"kg","placa":"m2",
                 "muro_est":"m3","riostra":"kg"},
    "deducciones": [
        ("pedestal","columna","cada pedestal recibe una columna","conteo de pedestales"),
        ("zapata","excavacion","toda zapata requiere excavacion","huella x profundidad"),
        ("zapata","solado","toda zapata se funde sobre solado","huella + sobreancho"),
        ("zapata","relleno","el volumen excavado no ocupado se rellena","excavacion menos ocupado"),
        ("zapata","retiro","el material sobrante se retira","excavacion menos relleno"),
        ("viga_cim","excavacion","la viga de cimentacion requiere excavacion","seccion x longitud"),
        ("columna","placa_base","toda columna metalica apoya en placa base","una por columna"),
        ("columna","pernos","toda placa base lleva pernos de anclaje","4 a 14 por placa"),
        ("correa","tensor","las correas se arriostran con tensores","1 a 2 por vano"),
        ("cercha","correa","la cubierta sobre cerchas lleva correas","ancho / separacion"),
        ("placa","malla","la losa lleva malla de retraccion","area x kg/m2"),
        ("placa","conector","la seccion compuesta lleva conectores","longitud de viga / separacion"),
    ],
    "requisitos": {
        "acero_refuerzo": ("despiece o cuadro de hierros","sin el no hay kg de refuerzo"),
        "altura_columna": ("elevacion, corte o tabla de niveles","la columna es vertical"),
        "peralte_zapata": ("corte o cuadro de zapatas","la planta da la huella, no el espesor"),
        "profundidad_exc":("corte o nota de desplante","el terreno natural no aparece en planta"),
        "despiece_cercha":("detalle de cercha o tabla","sin el no se pesan cordones ni diagonales"),
        "espesor_correa": ("rotulo completo o detalle","el calibre define el peso lineal"),
    },
    "rangos": {
        "altura_columna": {"1 piso":(3.00,4.00),"1 piso + cubierta":(4.50,6.50),
                           "2 pisos":(6.00,8.00),"gran luz":(7.00,11.00)},
        "peralte_zapata": {"hasta 1,20 m":(0.30,0.40),"1,20 a 2,00 m":(0.35,0.50),
                           "mayor de 2,00 m":(0.45,0.70)},
        "profundidad_exc":{"cimentacion superficial":(0.80,1.50)},
    },
}

# ==========================================================================
# HIDROSANITARIO
# ==========================================================================
HID = {
    "nombre": "Hidrosanitario",
    "patrones": {
        "red_suministro": r"SUMINISTRO|AGUA ?FRIA|AF-|PF\+?UAD|H-SUM",
        "red_caliente":   r"AGUA ?CALIENTE|AC-|H-CAL",
        "red_sanitaria":  r"SANITARI|AGUAS ?NEGRAS|AN-|H-SAN",
        "red_lluvias":    r"LLUVIA|AGUAS ?LLUVIAS|AL-|H-LLU",
        "rci":            r"RCI|CONTRA ?INCEND|ROCIADOR|SPRINK|GABINETE",
        "aparato":        r"SANITARIO|LAVAMANOS|ORINAL|LAVAPLATOS|DUCHA|LAVADERO|POCETA",
        "punto":          r"PUNTO|PTO",
        "caja":           r"CAJA ?DE ?INSPEC|SIFON|REGISTRO",
        "tanque":         r"TANQUE|CISTERNA|EQUIPO ?DE ?PRESION",
    },
    "unidades": {"red_suministro":"ml","red_caliente":"ml","red_sanitaria":"ml",
                 "red_lluvias":"ml","rci":"ml","aparato":"und","punto":"pto",
                 "caja":"und","tanque":"und"},
    "deducciones": [
        ("aparato","punto_hidraulico","todo aparato requiere punto de suministro","uno por aparato"),
        ("aparato","punto_sanitario","todo aparato requiere punto de desague","uno por aparato"),
        ("aparato","griferia","todo aparato lleva griferia y accesorios","uno por aparato"),
        ("red_sanitaria","caja","la red sanitaria requiere cajas de inspeccion","cada 15 a 20 m y en cambios de direccion"),
        ("red_suministro","accesorios","toda red lleva codos, tees y reducciones","15 a 25% de la longitud"),
        ("red_lluvias","bajante","la cubierta drena por bajantes","una por area de cubierta"),
        ("red_suministro","valvula","cada ramal lleva valvula de corte","una por ramal o bateria"),
        ("tanque","equipo_presion","el tanque requiere equipo de presion","uno por tanque"),
    ],
    "requisitos": {
        "diametros":     ("rotulo de diametro por tramo","el diametro define el precio del metro"),
        "altura_montante":("corte, isometrico o numero de pisos","la montante es vertical"),
        "cuadro_aparatos":("cuadro de aparatos sanitarios","define tipo y cantidad"),
        "isometrico":    ("isometrico o diagrama","define accesorios y desarrollo real"),
    },
    "rangos": {
        "altura_montante": {"por piso":(2.80,3.50)},
        "accesorios_pct":  {"red de suministro":(0.15,0.25),"red sanitaria":(0.10,0.20)},
    },
}

# ==========================================================================
# ELECTRICO
# ==========================================================================
ELE = {
    "nombre": "Electrico",
    "patrones": {
        "luminaria":     r"LUMINARIA|LAMPARA|LED|E-ILU|LIGHT",
        "toma":          r"TOMA|TOMACORRIENTE|OUTLET|E-TOM",
        "interruptor":   r"INTERRUPTOR|SUICHE|SWITCH|E-INT",
        "salida":        r"SALIDA|VENTILADOR",
        "tablero":       r"TABLERO|TD-|TG-|TABL|PANEL",
        "acometida":     r"ACOMETIDA|ALIMENTADOR",
        "canalizacion":  r"TUBERIA|CONDUIT|EMT|IMC|PVC|BANDEJA|CANALETA",
        "caja":          r"CAJA ?DE ?PASO|CAJA ?DE ?INSPEC",
        "puesta_tierra": r"TIERRA|SPT|MALLA ?DE ?TIERRA|VARILLA ?COPPER",
        "subestacion":   r"SUBESTACION|TRANSFORMADOR|CELDA",
        "emergencia":    r"EMERGENCIA|SALIDA ?DE ?EMERGENCIA|EXIT",
    },
    "unidades": {"luminaria":"und","toma":"und","interruptor":"und","salida":"und",
                 "tablero":"und","acometida":"ml","canalizacion":"ml","caja":"und",
                 "puesta_tierra":"gl","subestacion":"gl","emergencia":"und"},
    "deducciones": [
        ("luminaria","salida_iluminacion","toda luminaria requiere su salida","una por luminaria"),
        ("toma","salida_fuerza","toda toma requiere su salida","una por toma"),
        ("luminaria","interruptor","la iluminacion se controla con interruptor","uno por circuito de iluminacion"),
        ("salida","conductor","toda salida se alimenta con conductor","longitud de canalizacion x numero de hilos"),
        ("canalizacion","accesorios","la canalizacion lleva curvas, uniones y conectores","10 a 20% de la longitud"),
        ("tablero","proteccion","cada circuito lleva su proteccion en el tablero","una por circuito"),
        ("tablero","acometida","todo tablero se alimenta desde el anterior","una por tablero"),
        ("tablero","puesta_tierra","todo tablero se conecta a tierra","una por tablero"),
        ("caja","tapa","toda caja lleva tapa","una por caja"),
    ],
    "requisitos": {
        "cuadro_cargas":  ("cuadro de cargas por tablero","define circuitos, calibres y protecciones"),
        "calibre":        ("rotulo de calibre por circuito","el calibre define el precio del metro"),
        "diagrama_unifilar":("diagrama unifilar","define la jerarquia de tableros y acometidas"),
        "altura_salida":  ("convencion de alturas o corte","toma, interruptor y luminaria van a alturas distintas"),
    },
    "rangos": {
        "altura_salida": {"toma":(0.30,0.40),"interruptor":(1.10,1.40),"luminaria":(2.50,3.50)},
        "accesorios_pct":{"canalizacion":(0.10,0.20)},
    },
}

# ==========================================================================
# VOZ Y DATOS
# ==========================================================================
VOZ = {
    "nombre": "Voz y datos",
    "patrones": {
        "punto_red":     r"PUNTO ?DE ?RED|DATOS|RJ45|CAT ?6|CAT ?5|VD-",
        "rack":          r"RACK|GABINETE ?DE ?COMUNIC|PATCH ?PANEL",
        "canalizacion":  r"TUBERIA|EMT|IMC|BANDEJA|CANALETA",
        "backbone":      r"BACKBONE|FIBRA|TRONCAL",
        "wifi":          r"WIFI|AP-|ACCESS ?POINT|INALAMBR",
        "telefonia":     r"TELEFON|VOIP",
    },
    "unidades": {"punto_red":"und","rack":"und","canalizacion":"ml",
                 "backbone":"ml","wifi":"und","telefonia":"und"},
    "deducciones": [
        ("punto_red","cable_utp","cada punto se cablea al rack","distancia al rack x 1,15"),
        ("punto_red","patch_cord","cada punto lleva patch cord en ambos extremos","dos por punto"),
        ("punto_red","puerto_patch","cada punto ocupa un puerto de patch panel","uno por punto"),
        ("punto_red","certificacion","todo punto se certifica","uno por punto"),
        ("rack","organizador","el rack lleva organizadores horizontales","uno cada 24 puertos"),
        ("rack","backbone","cada rack se enlaza al principal","uno por rack secundario"),
        ("canalizacion","accesorios","la canalizacion lleva curvas y uniones","10 a 20%"),
    ],
    "requisitos": {
        "ubicacion_rack": ("planta con ubicacion de rack","define la longitud de cada cable"),
        "categoria":      ("especificacion de categoria","CAT6 y CAT6A tienen precios distintos"),
        "diagrama":       ("diagrama de red","define backbone y jerarquia"),
    },
    "rangos": {
        "longitud_cable": {"promedio por punto":(25.0,55.0)},
        "holgura_cable":  {"factor sobre distancia":(1.10,1.20)},
    },
}

# ==========================================================================
# CCTV Y SEGURIDAD
# ==========================================================================
CCTV = {
    "nombre": "CCTV y seguridad",
    "patrones": {
        "camara":        r"CAMARA|CCTV|DOMO|BULLET|PTZ",
        "control_acceso":r"CONTROL ?DE ?ACCESO|LECTORA|BIOMETR|TORNIQUETE",
        "deteccion":     r"DETECTOR|HUMO|ALARMA|SENSOR|PULSADOR|SIRENA",
        "grabador":      r"NVR|DVR|GRABADOR|SERVIDOR ?DE ?VIDEO",
        "canalizacion":  r"TUBERIA|EMT|BANDEJA",
        "monitor":       r"MONITOR|PANTALLA|VIDEOWALL",
    },
    "unidades": {"camara":"und","control_acceso":"und","deteccion":"und",
                 "grabador":"und","canalizacion":"ml","monitor":"und"},
    "deducciones": [
        ("camara","cable_utp","cada camara IP se cablea al NVR","distancia al rack x 1,15"),
        ("camara","poe","cada camara IP requiere puerto PoE","uno por camara"),
        ("camara","soporte","cada camara lleva soporte de montaje","uno por camara"),
        ("grabador","almacenamiento","el grabador requiere disco","segun dias de retencion"),
        ("deteccion","panel","los detectores se conectan a panel de alarma","uno por zona"),
        ("control_acceso","cerradura","cada punto de acceso lleva cerradura","una por puerta controlada"),
        ("canalizacion","accesorios","la canalizacion lleva curvas y uniones","10 a 20%"),
    ],
    "requisitos": {
        "ubicacion_nvr":  ("planta con ubicacion del NVR","define la longitud de cada cable"),
        "dias_retencion": ("especificacion de retencion","define la capacidad de almacenamiento"),
        "tipo_camara":    ("cuadro de camaras","fija, domo y PTZ tienen precios muy distintos"),
    },
    "rangos": {"longitud_cable": {"promedio por camara":(30.0,70.0)}},
}

# ==========================================================================
# HVAC
# ==========================================================================
HVAC = {
    "nombre": "HVAC",
    "patrones": {
        "unidad_interior": r"UNIDAD ?INTERIOR|EVAPORAD|FAN ?COIL|MINISPLIT|CASSETTE",
        "unidad_exterior": r"UNIDAD ?EXTERIOR|CONDENSAD|CHILLER|VRF",
        "ducto":           r"DUCTO|DUCT|LAMINA ?GALVAN",
        "rejilla":         r"REJILLA|DIFUSOR|GRILLE|LOUVER",
        "tuberia_refrig":  r"REFRIGERANTE|LINEA ?DE ?REFRIG|COBRE",
        "extractor":       r"EXTRACTOR|VENTILADOR ?MECANICO|EXHAUST",
        "control":         r"TERMOSTATO|CONTROL|BMS",
    },
    "unidades": {"unidad_interior":"und","unidad_exterior":"und","ducto":"m2",
                 "rejilla":"und","tuberia_refrig":"ml","extractor":"und","control":"und"},
    "deducciones": [
        ("unidad_interior","tuberia_refrig","cada unidad se conecta por linea de refrigerante","distancia a la exterior"),
        ("unidad_interior","drenaje","cada evaporadora requiere drenaje de condensado","hasta el punto sanitario mas cercano"),
        ("unidad_interior","control","cada unidad lleva termostato","uno por unidad o zona"),
        ("unidad_interior","soporte","cada unidad lleva soporte de montaje","uno por unidad"),
        ("unidad_exterior","base","la unidad exterior apoya en base o soporte","una por unidad"),
        ("ducto","aislamiento","el ducto va aislado termicamente","area de ducto"),
        ("ducto","soporte","el ducto se cuelga con soportes","cada 1,5 a 2,5 m"),
        ("unidad_interior","balanceo","el sistema requiere balanceo y arranque","global"),
    ],
    "requisitos": {
        "capacidad":      ("cuadro de equipos con capacidad","BTU o TR define el precio del equipo"),
        "distancia_lineas":("planta con ubicacion de exteriores","define la longitud de refrigerante"),
        "calibre_ducto":  ("especificacion de calibre de lamina","define el peso por m2"),
        "esquema":        ("esquema de principio o diagrama","define el sistema y sus componentes"),
    },
    "rangos": {
        "long_refrigerante": {"promedio por unidad":(8.0,25.0)},
        "peso_ducto":        {"lamina cal 26 (kg/m2)":(4.5,5.5),"lamina cal 24 (kg/m2)":(6.0,7.0)},
    },
}

ESPECIALIDADES = {
    "arquitectura":   ARQ,
    "estructura":     EST,
    "hidrosanitario": HID,
    "electrico":      ELE,
    "voz_datos":      VOZ,
    "cctv":           CCTV,
    "hvac":           HVAC,
}


def detectar_especialidad(capas, rotulos, vistas):
    """Puntua cada especialidad segun cuantos de sus patrones aparecen."""
    import re
    texto = " ".join(list(capas) + list(rotulos) + list(vistas)).upper()
    punt = {}
    for k, esp in ESPECIALIDADES.items():
        n = sum(1 for pat in esp["patrones"].values()
                if re.search(pat, texto, re.I))
        punt[k] = n
    return dict(sorted(punt.items(), key=lambda z: -z[1]))
