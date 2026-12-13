"""
CUBICA — Identidad visual

El logo es un cubo isometrico dibujado como se dibuja en un plano: tres caras
en proyeccion, sin perspectiva, con la arista interior visible. La cara
superior lleva un tono mas claro porque asi se sombrea un solido en axonometria.

La paleta arranca del papel de plano: blanco de fondo, gris de retícula, y un
azul de linea de construccion. El acento es un ambar de anotacion, el color
con que se marca lo que hay que revisar en una revision de planos.
"""

# --------------------------------------------------------------------------
# PALETA
# --------------------------------------------------------------------------
TINTA      = "#12203A"   # azul muy oscuro: panel lateral y caras del cubo
TINTA_2    = "#1B2E4F"   # un paso mas claro: relieve dentro del panel
LINEA      = "#2C4770"   # azul de linea de construccion
CARA       = "#5B84C4"   # cara superior del cubo, la que recibe la luz
COTA       = "#7C8BA1"   # gris de cota: textos secundarios sobre claro
COTA_OSC   = "#8FA2BF"   # gris de cota sobre el panel oscuro
RETICULA   = "#E4E8EF"   # gris de retícula: bordes y separadores
RETICULA_O = "#2A3C5C"   # retícula sobre oscuro
PAPEL      = "#FFFFFF"   # fondo del area de trabajo
PAPEL_2    = "#F7F9FC"   # fondo de bloques claros
AMBAR      = "#E09B2D"   # acento: lo que requiere revision
VERDE      = "#3FA96B"   # confirmado
ROJO       = "#D9584A"   # error

# --------------------------------------------------------------------------
# TIPOGRAFIA
# --------------------------------------------------------------------------
# Segoe UI para interfaz — es la del sistema y no obliga a instalar nada.
# Consolas para datos tabulares: las cantidades tienen que alinearse.
DISPLAY = ("Segoe UI Semibold", 24)
TITULO  = ("Segoe UI Semibold", 13)
CUERPO  = ("Segoe UI", 11)
MENUDA  = ("Segoe UI", 10)
DATOS   = ("Consolas", 11)


def dibujar_logo(canvas, x, y, lado=26, tinta=TINTA, linea=LINEA,
                 cara_sup=None, fondo=None, cotas=True, ambar=AMBAR,
                 reticula=None):
    """Dibuja el cubo isometrico sobre un canvas de tkinter.

    (x, y) es el vertice superior del cubo. El cubo se construye con la
    proyeccion isometrica estandar: 30 grados sobre la horizontal, de modo
    que el desplazamiento horizontal es lado*cos(30) y el vertical lado/2.
    """
    import math
    dx = lado * math.cos(math.radians(30))
    dy = lado / 2
    cs = cara_sup or CARA

    # retícula de fondo: el cubo se apoya en la cuadricula del plano
    if reticula:
        p = lado * 0.9
        for i in range(-2, 3):
            canvas.create_line(x - dx*1.9, y + dy + i*p, x + dx*1.9, y + dy + i*p,
                               fill=reticula)
            canvas.create_line(x + i*p, y - dy*0.9, x + i*p, y + lado*2.3,
                               fill=reticula)

    T  = (x, y)                       # vertice superior
    Iz = (x - dx, y + dy)             # izquierda arriba
    De = (x + dx, y + dy)             # derecha arriba
    C  = (x, y + lado)                # centro: arista interior
    IzB= (x - dx, y + dy + lado)      # izquierda abajo
    DeB= (x + dx, y + dy + lado)      # derecha abajo
    B  = (x, y + lado * 2)            # vertice inferior

    # cara superior — la mas clara, recibe la luz
    canvas.create_polygon(*T, *De, *C, *Iz, fill=cs, outline=cs)
    # cara izquierda — media
    canvas.create_polygon(*Iz, *C, *B, *IzB, fill=linea, outline=linea)
    # cara derecha — la mas oscura
    canvas.create_polygon(*C, *De, *DeB, *B, fill=tinta, outline=tinta)
    # aristas: linea fina del color del fondo, como el trazo de un plano
    f = fondo or PAPEL
    for a, b in ((T, C), (Iz, C), (De, C), (C, B)):
        canvas.create_line(*a, *b, fill=f, width=1)

    if not cotas:
        return
    # cota vertical: lo que distingue al logo es que el solido esta medido
    g = lado * 0.55
    x1 = x + dx + g
    canvas.create_line(x + dx + 3, y + dy, x1 + 4, y + dy, fill=ambar)
    canvas.create_line(x + dx + 3, y + dy + lado, x1 + 4, y + dy + lado, fill=ambar)
    canvas.create_line(x1, y + dy + 3, x1, y + dy + lado - 3, fill=ambar)
    for yy, s_ in ((y + dy, 1), (y + dy + lado, -1)):
        canvas.create_polygon(x1, yy, x1 - 2.5, yy + 5*s_, x1 + 2.5, yy + 5*s_,
                              fill=ambar, outline=ambar)


# El cubo por si solo seria un icono generico. Lo que distingue a Cubica es que
# mide: por eso el solido va acotado, con las lineas de cota que llevaria en un
# plano. El acento ambar marca la cota, igual que en una revision de planos.
LOGO_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 190 178">
  <g stroke="#DCE3EE" stroke-width="1">
    <line x1="10" y1="30" x2="180" y2="30"/><line x1="10" y1="70" x2="180" y2="70"/>
    <line x1="10" y1="110" x2="180" y2="110"/><line x1="10" y1="150" x2="180" y2="150"/>
    <line x1="30" y1="10" x2="30" y2="170"/><line x1="80" y1="10" x2="80" y2="170"/>
    <line x1="130" y1="10" x2="130" y2="170"/>
  </g>
  <polygon points="80,42 128,70 80,98 32,70"    fill="#5B84C4"/>
  <polygon points="32,70 80,98 80,154 32,126"   fill="#2C4770"/>
  <polygon points="80,98 128,70 128,126 80,154" fill="#12203A"/>
  <g stroke="#FFF" stroke-width="1.5" opacity=".9" fill="none">
    <line x1="80" y1="42" x2="80" y2="98"/><line x1="32" y1="70" x2="80" y2="98"/>
    <line x1="128" y1="70" x2="80" y2="98"/><line x1="80" y1="98" x2="80" y2="154"/>
  </g>
  <g stroke="#E09B2D" stroke-width="1.8" fill="none">
    <line x1="146" y1="72" x2="146" y2="120"/>
    <path d="M146 66 l-4 8 h8 z" fill="#E09B2D" stroke="none"/>
    <path d="M146 126 l-4 -8 h8 z" fill="#E09B2D" stroke="none"/>
    <line x1="26" y1="50" x2="72" y2="24"/>
    <path d="M22 52 l8.5 -1.5 l-3.5 7.5 z" fill="#E09B2D" stroke="none"/>
    <path d="M76 22 l-8.5 1.5 l3.5 -7.5 z" fill="#E09B2D" stroke="none"/>
  </g>
</svg>"""
