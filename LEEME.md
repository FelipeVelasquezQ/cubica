# CÚBICA

**Generador de cantidades de obra**
Versión 0.1

---

## Qué hace

Convierte dimensiones de elementos constructivos en cantidades de obra enlazadas a ítems de
APU, aplicando los criterios de medida y pago del contrato.

El principio de diseño es la separación de tres cosas que normalmente van revueltas:

| Componente | Dónde vive | Con qué frecuencia cambia |
|---|---|---|
| Geometría | `tipologias.py` | Casi nunca |
| Criterio de medida | El JSON del proyecto | Por proyecto |
| Precio | Hoja "Cantidades" del Excel | Trimestral |

---

## Archivos

| Archivo | Función |
|---|---|
| `cubica.py` | Programa principal. Genera las cantidades |
| `lector.py` | Lee el plano DXF y produce la medición |
| `puente.py` | Convierte la medición en paquete de proyecto |
| `diagnostico.py` | Revisa el plano y lista las decisiones que requieren criterio |
| `inventario.py` | Dice qué se puede cuantificar con el paquete recibido y qué no |
| `especialidades.py` | Catálogo de las 7 especialidades: patrones, unidades y deducciones |
| `clasificador.py` | Reconoce qué hay en el plano sin depender de cómo se llamen las capas |
| `conversor.py` | Convierte los DWG a DXF automáticamente al abrirlos |
| `armador.py` | Convierte lo medido en partidas de obra |
| `Cubica_GUI.py` | Aplicación de escritorio |
| `aprendido.json` | Memoria de decisiones, se reutiliza entre proyectos |
| `enlace.json` | Ejemplo de enlace medición → tipología |
| `mapeo.json` | Ejemplo de mapeo de capas para el lector |
| `motor.py` | Evalúa fórmulas y valida parámetros. No se modifica |
| `biblioteca.json` | **Las tipologías. Aquí crece la aplicación, sin programar** |
| `biblioteca.py` | Carga y valida la biblioteca. No se modifica |
| `proyecto_ejemplo.json` | Paquete de entrada de ejemplo |
| `LEEME.md` | Este documento |

Todos deben estar en la misma carpeta.

La carpeta completa queda con estos once archivos:

```
C:\CUBICA\
   cubica.py            motor.py             biblioteca.py
   biblioteca.json      lector.py            puente.py
   nuevo_proyecto.bat   procesar.bat         LEEME.md
   proyecto_ejemplo.json     mapeo.json    enlace.json
   plantillas\
      proyecto.json     mapeo.json           enlace.json
```

El `procesar.bat` supone que el programa está en `C:\CUBICA`. Si lo instala en otra ruta,
cambie la línea `set CUBICA=C:\CUBICA` al inicio del archivo.

---

## Instalación (una sola vez)

1. Instalar Python 3.10 o superior desde `python.org`.
   **Marcar la casilla "Add Python to PATH"** en la primera pantalla del instalador.

2. Crear una carpeta, por ejemplo `C:\Cubica`, y copiar allí los archivos.

3. Abrir la carpeta en el Explorador, escribir `cmd` en la barra de dirección y presionar Enter.

4. Instalar la librería necesaria:

   ```
   pip install openpyxl
   ```

---

## Uso

### Con los archivos .bat (recomendado)

**Crear un proyecto nuevo:** doble clic en `nuevo_proyecto.bat`. Pide el nombre y arma la
estructura en `C:\Proyectos\<nombre>`:

```
01_planos\     los DWG originales, tal como llegan
02_dxf\        los convertidos con ODA File Converter
03_config\     mapeo.json, enlace.json y proyecto.json
04_salidas\    medicion, paquete y el Excel de cantidades
```

Copia también las plantillas de configuración y el `procesar.bat`.

**Procesar:** doble clic en `procesar.bat` dentro de la carpeta del proyecto. Encadena los
cuatro pasos y se detiene en el primero que falle:

```
[1/4] Validando la biblioteca de tipologias...
[2/4] Leyendo el plano...
[3/4] Armando el paquete del proyecto...
[4/4] Generando las cantidades de obra...
```

El Excel sale en `04_salidas` con la fecha y hora en el nombre, así que no se pisan las
corridas anteriores. Al terminar abre la carpeta.

Si no hay ningún DXF en `02_dxf`, omite la lectura del plano y usa directamente
`03_config\proyecto.json`. Así sirve igual cuando mides a mano.

### Como programa unico

Las cuatro herramientas se pueden invocar desde un solo punto de entrada:

```
python cubica_app.py validar    [biblioteca.json]
python cubica_app.py leer       plano.dxf mapeo.json medicion.json
python cubica_app.py puente     medicion.json enlace.json paquete.json
python cubica_app.py cantidades paquete.json Cantidades.xlsx
```

Sin argumentos muestra la ayuda.

---

## Cómo obtiene las cantidades

Cúbica mide el plano y arma el cuadro sin pedir archivos intermedios. El botón
**Calcular cantidades** encadena tres cosas: clasifica las capas, aplica las reglas de cada
concepto y consolida las partidas.

```
  CANTIDADES DE OBRA
  DESCRIPCIÓN                  UND     CANTIDAD   ORIGEN
  ------------------------------------------------------------------
  Perfileria metalica          kg      7,294.29   medido
  Acero de refuerzo            kg        725.67   medido
  Concreto de viga             m3         10.74   asume seccion_viga_cim
  Excavacion para viga         m3         48.24   asume prof_excavacion
```

### Pregunta lo que el plano no dice

Un plano no contiene todo lo que hace falta para cuantificar. La huella de una zapata está;
su peralte no. La longitud de una viga está; su sección puede no estar.

Antes de calcular, Cúbica lee los planos y **pregunta únicamente por los datos que ese
paquete necesita** — no por una lista fija:

```
  Estos datos no están en el plano
  Confirme cada valor o cámbielo. El sugerido es el usual del oficio.

    Esp losa            [ 0.10 ]  m   losa en steel deck de 10 cm
    Seccion viga cim    [ 0.35 ]  m   seccion usual de viga de cimentacion
    Prof excavacion     [ 1.00 ]  m   desplante usual en cimentacion superficial
```

Cada campo trae el valor usual del oficio y de dónde sale, para que confirmar sea rápido
cuando no hay motivo para cambiarlo. Un plano de cimentación pide tres datos; uno de
instalaciones pide otros.

Después del cálculo, las partidas que usan uno de esos valores quedan señaladas, y el botón
**Revisar supuestos** permite cambiarlos y recalcular:

| Supuesto | Por defecto | De dónde sale |
|---|---:|---|
| Peralte de zapata | 0,35 m | Peralte usual para zapatas de 1,20 a 2,00 m |
| Profundidad de excavación | 1,00 m | Desplante usual en cimentación superficial |
| Altura de columna | 3,60 m | Altura de entrepiso usual |
| Sección de viga de cimentación | 0,35 m | Sección usual |

Al exportar a Excel, esos supuestos quedan en una hoja aparte con su procedencia, y las
partidas que dependen de ellos van resaltadas. Cualquier cifra se puede rastrear hasta el
valor que la originó.

---

## Aplicación de escritorio

Doble clic en `Cubica_GUI.py` (o en `Cubica.exe` una vez compilada) abre la ventana:

```
  PLANOS
    [ Abrir planos… ]      selecciona uno o varios DXF
    [ Quitar todos  ]

  ANALISIS
    [ ¿Qué se puede cuantificar? ]
    [ ¿Qué hay en el plano?      ]
    [ Decisiones pendientes      ]

  CANTIDADES
    [ Generar libro de cantidades ]
    [ Abrir carpeta de resultados ]
```

El resultado aparece en el panel derecho y se puede guardar como texto.

### Construirla como aplicación

Doble clic en `construir_app.bat`. Genera `dist\Cubica.exe`, que se abre como cualquier
programa de Windows: sin consola, sin Python instalado.

Para tenerla en el escritorio: clic derecho sobre `Cubica.exe` → Enviar a → Escritorio.

---

## Empaquetar como ejecutable de consola

Para usarlo en equipos **sin Python instalado**.

### Construir (una sola vez, en un equipo con Python)

Doble clic en `construir_exe.bat`. Instala PyInstaller, compila y arma la carpeta `dist`:

```
dist\
   Cubica.exe        el programa, unos 40 MB
   biblioteca.json   las tipologias, editable
   plantillas\       archivos de configuracion
```

Tarda varios minutos. Windows Defender puede marcar el ejecutable recien creado; es un falso
positivo habitual con PyInstaller y se resuelve agregando una excepcion.

### Distribuir

Copie la carpeta `dist` completa al equipo destino, por ejemplo a `C:\CUBICA`. No hace falta
instalar Python ni ninguna libreria.

Pruebelo con:

```
Cubica.exe validar
```

### Procesar

En el equipo destino use **`procesar_exe.bat`** en lugar de `procesar.bat`. Es el mismo flujo,
pero llama al ejecutable en vez de a Python.

**La biblioteca sigue siendo editable.** El programa busca `biblioteca.json` junto al
ejecutable, no dentro de el. Agregar o corregir una tipologia no obliga a recompilar.

---

### Desde la consola

```
python cubica.py proyecto_ejemplo.json Cantidades.xlsx
```

El segundo argumento es opcional; si se omite, genera `Cantidades.xlsx`.

---

## Preparar un proyecto

Copiar `proyecto_ejemplo.json`, renombrarlo y editarlo con el Bloc de notas.

### Identificación

Campos libres: nombre, contrato, cliente, ubicación, elaboró, fecha.

### Criterios de medida

Provienen del pliego o del contrato, **no de los planos**. Se configuran una sola vez por
proyecto y se aplican en cascada a todas las tipologías.

| Código | Opciones |
|---|---|
| `CM_EXC_SOBREANCHO` | `perfil_teorico` · `con_sobreancho` |
| `CM_SOLADO` | `m2` · `m3` |
| `CM_FORMALETA_ZAP` | `si` · `no` |
| `CM_ESPONJAMIENTO` | `1.00` · `1.20` · `1.25` · `1.30` |
| `CM_DESCUENTO_VANOS` | `no_descontar` · `0.50` · `2.00` |
| `CM_COLUMNETAS` | `si` · `no` |
| `CM_PANETE_DESARROLLO` | `proyeccion` · `desarrollo` |
| `CM_FORMALETA_ITEM` | `independiente` · `incluida_en_apu` |
| `CM_ACERO_AGRUPADO` | `por_elemento` · `global` |
| `CM_REUTILIZACION` | `material_sitio` · `material_importado` |
| `CM_ALTURA_COL` | `libre` · `entre_ejes` |
| `CM_VIGA_DESCUENTA_PLACA` | `si` · `no` |
| `CM_ACABADO_AZE` | `incluido` · `independiente` |
| `CM_AREA_CUBIERTA` | `proyeccion` · `desarrollada` |
| `CM_DESCUENTO_CIELO` | `si` · `no` |
| `CM_DESCUENTO_VACIOS` | `si` · `no` |
| `CM_CASETON` | `si` · `no` |
| `CM_DESPERDICIO_MET` | `0.03` · `0.05` · `0.07` |
| `CM_MENORES_MET` | `0.05` · `0.08` · `0.10` |
| `CM_ENTIBADO` | `si` · `no` |
| `CM_DESPERDICIO_PISO` | `cantidad` · `apu` |
| `CM_ESTUCO` | `si` · `no` |

### Los tres criterios transversales

Salieron de contrastar contra un presupuesto real:

- **`CM_FORMALETA_ITEM`** — en muchos contratos la formaleta va dentro del APU del concreto y
  no existe como ítem. Con `incluida_en_apu` las tipologías no la generan.
- **`CM_ACERO_AGRUPADO`** — con `global`, todo el refuerzo de zapatas, vigas, columnas, muros
  y placas se consolida en un único código de APU.
- **`CM_REUTILIZACION`** — con `material_importado` sale todo lo excavado sin descontar el
  relleno, y el relleno se compra. Cambia el retiro de sobrantes en un factor de 3 o más.

Estos criterios no son un detalle menor: el mismo muro de 12,00 × 2,60 m arroja 29,95 m² con
descuento de vanos desde 2,00 m² y 22,30 m² con descuento desde 0,50 m². Un 26% de diferencia
sin que el plano cambie una línea.

### Elementos

Cada elemento declara su marca, la tipología que usa, la trazabilidad y sus parámetros:

```json
{
  "marca": "Z-1",
  "tipologia": "EST-ZAP-AIS",
  "origen": "medido_en_plano",
  "plano": "E-02",
  "revision": "1",
  "parametros": { "N": 14, "Lx": 2.00, "Ly": 2.00, "h": 0.50,
                  "a": 0.40, "b": 0.40, "h_dado": 0.80, "H_exc": 1.50 }
}
```

Valores válidos de `origen`: `medido_en_plano`, `calculado`, `ingresado_manual`.
El Excel los marca en verde y amarillo para distinguir a simple vista qué está soportado.

---

## Módulo de lectura de planos

El lector extrae **dimensiones** de un DXF. No produce cantidades de obra: los criterios de
medida del contrato siguen definiéndose en el paquete del proyecto, porque no están en el plano.

### Planos DWG

La aplicación abre DWG directamente: al seleccionarlos los convierte sola y sigue trabajando
con el DXF resultante.

Para eso necesita **ODA File Converter**, gratuito, instalado una sola vez:
`https://www.opendesign.com/guestfiles/oda_file_converter`

Cúbica lo busca solo en las rutas habituales de instalación. Si está en otra, defina la
variable de entorno `ODA_CONVERTER` con la ruta completa del ejecutable.

Las conversiones se guardan en una subcarpeta `_dxf` junto al plano original y se reutilizan
mientras el DWG no cambie, de modo que el mismo plano no se convierte dos veces.

### Mapeo de capas

El lector necesita saber qué capa contiene qué elemento. Se declara en un JSON:

```json
{
  "plano": "EST-CUBIERTA (OB)",
  "revision": "1",
  "zona": [150, -162, 200, -145],
  "elementos": [
    {"marca": "Correa de cubierta", "capa": "EST-METAL4", "regla": "contorno"},
    {"marca": "Cercha a 2 aguas",   "capa": "EST-METAL2", "regla": "longitud"}
  ]
}
```

`zona` es opcional y limita la lectura a un rectángulo del espacio-modelo, para no mezclar
la planta con los detalles.

### Reglas de medición

| Regla | Cuándo usarla |
|---|---|
| `longitud` | La entidad es el eje del elemento; se suma tal cual |
| `eje` | La entidad está dibujada por sus caras. Toma el lado mayor del rectángulo que envuelve cada entidad. **Es la más segura** |
| `contorno` | La entidad recorre las dos caras y cierra; divide entre dos |
| `conteo` | Solo interesa el número de entidades |

La diferencia entre `eje` y `contorno` no es menor. Una cercha dibujada como rectángulo de
0,10 × 10,22 m tiene un perímetro que depende de si la polilínea cierra o no; el lado mayor
del rectángulo es siempre 10,22. En un caso real la diferencia fue de 32,33 m contra 63,47 m
sobre las mismas seis cerchas.

## Clasificador por evidencia

El problema de fondo al cuantificar planos ajenos es que **cada oficina nombra sus capas
distinto**. Un catálogo de nombres solo funciona con quien usa esa nomenclatura.

El clasificador no mira el nombre de capa como criterio principal. Usa cinco señales:

| Señal | Peso | Por qué es estable |
|---|:-:|---|
| Decisión previa del usuario | 6 | Es la única que no se equivoca |
| Rótulo junto a la geometría | 3 | El diseñador siempre etiqueta lo que dibuja |
| Nombre del bloque insertado | 2 | Los dispositivos se insertan como bloques |
| Nombre de capa | 1 | Solo confirma; nunca decide |
| Comportamiento geométrico | — | Define la unidad de medida |

**El comportamiento geométrico** clasifica una capa sin leer un solo texto:

| Comportamiento | Qué es | Unidad |
|---|---|---|
| `puntual` | Bloques repetidos: aparatos, luminarias, tomas | und |
| `superficial` | Polilíneas cerradas: losas, ambientes, áreas | m² |
| `lineal_regular` | Longitud pareja: correas, viguetas, tubería de red | ml |
| `lineal_variable` | Longitud dispar: vigas, canalización, ductos | ml |

### Aprendizaje entre proyectos

Lo que se confirma una vez queda en `aprendido.json` y no se vuelve a preguntar:

```json
{
  "PHRC-203X67 (2.5)": "correa",
  "ACEROS": "varilla",
  "ARQ_VENTANA": "ventana",
  "DETALLE": "_ignorar"
}
```

En un proyecto real esto bajó de **11 capas por confirmar a cero** en la segunda corrida.
El valor `_ignorar` sirve para capas que no representan obra.

```
python clasificador.py plano.dxf -a aprendido.json
```

---

## Especialidades cubiertas

Cúbica reconoce la especialidad del plano y aplica el catálogo correspondiente:

| Especialidad | Elementos que reconoce | Deducciones |
|---|---:|---:|
| Arquitectura | 8 | 6 |
| Estructura | 10 | 12 |
| Hidrosanitario | 9 | 8 |
| Eléctrico | 11 | 9 |
| Voz y datos | 6 | 7 |
| CCTV y seguridad | 6 | 7 |
| HVAC | 7 | 8 |

La detección es automática: se puntúa cuántos patrones de cada especialidad aparecen en las
capas, rótulos y títulos del plano, y se aplica el catálogo de la que más coincidencias tenga.

**El alcance es cuantificar, no verificar el diseño.** La carga de un circuito, el diámetro
hidráulico o la capacidad térmica son responsabilidad del diseñador de cada especialidad.
Cúbica cuenta y mide lo que el diseño indica construir, y avisa cuándo la información no
alcanza para hacerlo.

### Cómo se amplía

Los patrones de cada especialidad están en `especialidades.py` como expresiones de búsqueda
sobre los nombres de capa y los rótulos. Si un proyecto nombra sus capas distinto, se agrega
el patrón a la especialidad correspondiente. No hay que tocar el motor.

---

## Inventario de completitud

Pensado para cotizar sobre planos ajenos, cuando no hay memoria, ni despieces, ni presupuesto
contra qué contrastar. Responde tres preguntas:

```
python inventario.py plano1.dxf plano2.dxf -o inventario.json
```

**1. Qué hay** — elementos detectados y medibles.

**2. Qué se deduce** — elementos que existen por relación estructural aunque no se vean:

```
  DEDUCIDO — existe por relacion estructural, aunque no se vea
    columna       cada pedestal recibe una columna
                  se calcula: conteo de pedestales
    excavacion    toda zapata requiere excavacion
                  se calcula: huella x profundidad de desplante
```

**3. Qué no se puede saber** — con el motivo y el rango de referencia:

```
  NO DETERMINABLE CON ESTE PAQUETE
    altura_columna    requiere: elevacion, corte o tabla de niveles
                      la columna se ve en planta como un cuadrado;
                      su longitud es vertical

  RANGOS DE REFERENCIA
    altura_columna:
        1 piso                            3.00 – 4.00 m
        1 piso + cubierta a dos aguas     4.50 – 6.50 m
        2 pisos                           6.00 – 8.00 m
        polideportivo / gran luz          7.00 – 11.00 m
```

El valor no es el número: es saber **qué no se sabe** antes de comprometer una oferta. Con esa
información se decide si cotizar por el extremo alto, pedir el plano faltante o incluir una
salvedad.

### Base de deducciones

Son relaciones fijas de cualquier estructura, no información del proyecto:

| Si existe | Entonces existe | Se calcula a partir de |
|---|---|---|
| Pedestal | Columna | Conteo de pedestales |
| Zapata | Excavación, solado, relleno, retiro | Huella y profundidad |
| Columna metálica | Placa base y pernos | Una por columna |
| Correa | Tensores | Líneas por vano |
| Viga de cubierta o cercha | Correas | Ancho / separación típica |
| Steel deck | Malla y conectores | Área y longitud de viga |

---

## Módulo de decisiones

Antes de cuantificar, `diagnostico.py` recorre el plano y presenta las situaciones que
requieren criterio humano, con la respuesta sugerida:

```
python diagnostico.py plano.dxf decisiones.json
```

```
  DECISIONES REQUERIDAS: 15

  1. Elementos dibujados por su contorno  —  PHRC-203X67 (2.5)
     79 de 79 entidades son contornos cerrados y alargados
     impacto: 1,984.3 m
     ¿Que regla de medicion aplica?
     [eje] <-- sugerido  [contorno]  [longitud]

  2. Una capa aparece en varias vistas  —  PHRC-203X67 (2.5)
     la capa aparece en 2 zonas separadas del espacio-modelo
     ¿Cuales vistas se cuantifican?
```

### Catálogo de reglas

Cada regla salió de un error real cometido al cuantificar proyectos anteriores:

| Regla | Qué detecta | Origen |
|---|---|---|
| `ENTIDAD_ATIPICA` | Entidad mucho más larga que la mediana de su capa | Capa IPE180 con una entidad de 795 m frente a mediana de 5,5 m |
| `CONTORNO` | Elementos dibujados por sus caras y no por su eje | Cerchas como rectángulos: 32,33 m contra 63,47 m reales |
| `CAPA_VACIA` | Capa con nombre de perfil pero sin geometría | Capas IPE 300 y HEA 240 vacías, geometría en Layer1 |
| `SUMA_MULTIVISTA` | Una capa repartida en zonas separadas del modelo | Capa PHRC con 987 m sumando tres vistas |
| `BLOQUE_AMBIGUO` | Bloque repetido de dimensión pequeña | Bloques de 0,45×0,45 leídos como zapatas; eran pedestales |
| `VISTA_SIN_TITULO` | Geometría agrupada sin rótulo de vista | 42 correas y 626 m sin rótulo |
| `SIN_ALTURA` | Elemento vertical no medible en planta | 248 columnas invisibles en planta |
| `PERFIL_CONTRADICTORIO` | Mismo perfil con dos especificaciones | Correa rotulada (2.5mm) y detallada 2.0mm |

**El diagnóstico no decide.** Detecta, sugiere y deja constancia. La respuesta queda registrada
en el archivo de salida junto a la cantidad que produjo, de modo que cualquier cifra pueda
rastrearse hasta la decisión que la originó.

---

### Diagnóstico automático

El lector revisa cada capa y avisa cuando algo no cuadra:

```
  DIAGNOSTICO — 2 capa(s) requieren revision:
    EST-METAL4
       - 12 de 12 entidades parecen contornos cerrados. Si el elemento esta
         dibujado por sus dos caras, use la regla 'eje'.
    IPE180
       - 1 entidad(es) con longitud atipica (hasta 795.8 m frente a una mediana
         de 5.5 m). Revise si son elementos reales o restos de dibujo.
```

El inventario del archivo de salida trae, por capa, la longitud con cada regla —`longitud`,
`longitud_eje` y `longitud_mitad`— para que pueda comparar antes de decidir.

### Uso

```
python lector.py plano.dxf mapeo.json medicion.json
```

---

## Flujo completo: del plano a las cantidades

```
DWG  →  [ODA File Converter]  →  DXF
DXF  →  python lector.py plano.dxf mapeo.json medicion.json
     →  python puente.py medicion.json enlace.json paquete.json
     →  python cubica.py paquete.json Cantidades.xlsx
```

### El archivo de enlace

Dice qué medición alimenta qué parámetro de qué tipología:

```json
{
  "elementos": [{
    "marca": "Cubierta liviana E-03",
    "tipologia": "EST-CUB-MET",
    "desde_medicion": {
      "n_correas": "Correa de cubierta.cantidad",
      "L_correa":  "Correa de cubierta.longitud_total"
    },
    "parametros_fijos": { "kg_correa": 6.44, "factor_alma": 1.00 }
  }]
}
```

`desde_medicion` toma el dato del plano. `parametros_fijos` son los que el plano no entrega
—pesos lineales, factores, criterios— y se declaran una vez.

### Qué hace el puente cuando falta un dato

No inventa. Marca el elemento con `PENDIENTE` y lista exactamente qué falta:

```
    [FALTA] Zapata Z-1
             → H_exc — Profundidad de excavacion (m)
```

Hay que completarlo a mano en el paquete antes de correr `cubica.py`.

### Validación

El lector **avisa cuando una capa del mapeo está vacía** en vez de devolver cero en silencio.
Ese es exactamente el caso de un plano real, donde las capas se llamaban "IPE 300" y
"HEA 240" pero toda la geometría estaba en `Layer1` y `Layer8`.

El archivo de salida incluye el inventario completo de capas con geometría, para identificar
dónde quedó realmente dibujado el elemento.

---

## Tipologías disponibles

| ID | Nombre | Capítulo |
|---|---|---|
| `EST-ZAP-AIS` | Zapata aislada rectangular con dado | 02 - Cimentación |
| `EST-VIG-CIM` | Viga de cimentación | 02 - Cimentación |
| `EST-COL-REC` | Columna rectangular en concreto | 03 - Estructura |
| `EST-PLA-ALI` | Placa aligerada en una dirección | 03 - Estructura |
| `EST-PLA-SOB` | Placa de sobrepiso en concreto | 03 - Estructura |
| `EST-MUR-EST` | Muro estructural en concreto | 03 - Estructura |
| `EST-VIG-AER` | Viga aérea en concreto | 03 - Estructura |
| `ARQ-MUR-MAM` | Muro en mampostería de bloque | 05 - Mampostería |
| `ARQ-MUR-AZE` | Muro tipo AZEMBLA con relleno en mortero | 05 - Mampostería |
| `EST-CUB-MET` | Cubierta metálica liviana sobre cerchas | 07 - Cubierta |
| `ARQ-PIS-ENC` | Piso en enchape cerámico o porcelanato | 08 - Acabados |
| `ARQ-ACA-PIN` | Estuco y pintura sobre muros | 08 - Acabados |
| `INS-TUB-ZAN` | Zanja para tubería con cama y relleno | 09 - Instalaciones |
| `INS-PTO-HID` | Puntos, aparatos y redes hidrosanitarias | 15 - Hidrosanitarias |
| `INS-SAL-ELE` | Salidas y dispositivos eléctricos | 16 - Eléctricas |
| `CUB-ACA-TEJ` | Cubierta: teja, manto y pérgolas | 06 - Cubierta |
| `ARQ-PIS-ACA` | Acabados de piso y guardaescobas | 09 - Pisos |
| `ARQ-CAR-VAR` | Carpintería: puertas, ventanas, rejillas | 11 - Carpintería |
| `URB-EXT-VAR` | Urbanismo exterior | 21 - Urbanismo |
| `PRE-LOC-REP` | Localización y replanteo | 01 - Preliminares |
| `ARQ-CIE-RAS` | Cielo raso descolgado | 08 - Cielos rasos |
| `INS-APA-SAN` | Aparatos sanitarios y accesorios | 12 - Aparatos |
| `ARQ-MOB-VAR` | Mobiliario fijo, espejos y vidrios | 13 - Muebles |
| `INS-CLI-GLB` | Instalaciones de climatización | 17 - Climatización |
| `INS-VOZ-DAT` | Cableado estructurado, voz y datos | 18 - Voz y datos |

### Agregar una tipología

Se edita **`biblioteca.json`**, un archivo de datos. No hace falta programar.

```json
{
  "id": "EST-MUR-CON",
  "nombre": "Muro de contencion",
  "capitulo": "02 - Cimentacion",
  "parametros": [
    {"codigo": "L", "nombre": "Longitud", "unidad": "m", "obligatorio": true, "minimo": 0.5},
    {"codigo": "H", "nombre": "Altura", "unidad": "m", "obligatorio": true},
    {"codigo": "e", "nombre": "Espesor", "unidad": "m", "obligatorio": false, "defecto": 0.25}
  ],
  "cantidades": [
    {"codigo": "CONC_MC", "nombre": "Concreto de muro", "unidad": "m3",
     "formula": "L * H * e", "item_apu": "02.03.10"}
  ]
}
```

La fórmula se escribe igual que en Excel: `L * H * e`. Puede usar los parámetros, los
criterios y las cantidades declaradas antes que ella.

**Valide siempre antes de correr:**

```
python biblioteca.py
```

El validador revisa la sintaxis del JSON, que no haya tipologías duplicadas, que las fórmulas
solo usen nombres declarados, que los criterios tengan un valor por defecto válido y que los
catálogos apunten a un parámetro existente. Ejemplo de salida cuando algo está mal:

```
  2 PROBLEMA(S):
   - [PRUEBA-MAL] la formula de 'AREA' usa ['ancho'], que no son parametros,
     criterios ni cantidades anteriores
   - [PRUEBA-MAL] el criterio 'CM_X' tiene defecto 'c' que no esta entre sus
     opciones ['a', 'b']
```

Funciones disponibles en las fórmulas: `floor`, `ceil`, `sqrt`, `min`, `max`, `abs`, `round`,
`sum` y `peso_acero(numero, longitud, cantidad)` para barras corrugadas.

---

## Reutilizar una tipología en otro capítulo

Una edificación anexa —portería, subestación, cuarto de tanques— repite la misma estructura
del edificio principal pero con su propia codificación de ítems. En vez de duplicar la
tipología, se remapean los códigos en el elemento:

```json
{
  "marca": "Portería — zapatas",
  "tipologia": "EST-ZAP-AIS",
  "parametros": { "N": 6, "Lx": 1.00, "Ly": 1.00, "h": 0.30 },
  "remapeo_apu": {
    "EXCAVACION": "20.1", "RELLENO": "20.2", "RETIRO": "20.3",
    "CONC_ZAP": "20.4", "CONC_DADO": "20.4", "ACERO": "20.9"
  }
}
```

Las cantidades se calculan igual; solo cambia el código bajo el que se consolidan. Dos
cantidades pueden apuntar al mismo código y se suman, como el concreto de zapata y de dado
en el ítem 20.4.

---

## Tipologías de conteo

Las instalaciones no se miden por geometría sino por **conteo de dispositivos** y **longitud
de red por diámetro**. Para eso las tipologías usan **catálogos**: un parámetro tipo
diccionario donde cada clave genera un ítem.

```json
"parametros": {
  "dispositivos": {
    "luminaria_led_36w": 248,
    "interruptor_sencillo": 86,
    "toma_doble_pt": 174
  },
  "tuberia": { "pvc_4": 180, "pvc_1": 1260 }
}
```

Si se escribe una clave que no está en el catálogo, el programa **se detiene y lista las
válidas**, en vez de ignorarla en silencio:

```
Claves no reconocidas en 'dispositivos': toma_triple_raro.
Validas: caja_inspeccion_40, caja_inspeccion_60, interruptor_conmutable, ...
```

Los catálogos se amplían en `tipologias.py`, dentro de la lista `catalogos` de cada tipología.

---

## Salida

El Excel generado trae cuatro hojas:

- **Proyecto** — identificación
- **Cantidades** — consolidado por ítem de APU, con columna de valor unitario para completar
- **Criterios de medida** — los criterios aplicados y a qué cantidades afectan
- **Detalle por elemento** — una línea por cantidad, con plano, revisión, origen y la fórmula
  aplicada

La hoja de detalle es la que permite defender una cantidad ante una interventoría.

---

## Errores frecuentes

**"ERROR de sintaxis en el JSON"** — falta o sobra una coma o una comilla. El mensaje indica
la línea.

**"Parametro obligatorio sin valor"** — falta un parámetro requerido por la tipología.

**"por debajo del minimo" / "por encima del maximo"** — el valor está fuera del rango razonable
declarado en la tipología. Suele indicar un error de digitación o de unidades.

---

## Pendiente

- Biblioteca de APU con fecha de vigencia y fuente por ítem
- Factor de zona como parámetro global del proyecto
- Ampliación de tipologías: escaleras, cubierta en teja, instalaciones eléctricas, carpintería
- Módulo de lectura de DXF para precargar parámetros
- Empaquetado como ejecutable con PyInstaller
