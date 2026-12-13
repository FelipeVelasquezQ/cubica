"""
CUBICA — Programa unico

Reune las cuatro herramientas en un solo ejecutable.

    cubica inventario  <plano.dxf> [...]        que se puede cuantificar y que no
    cubica clasificar  <plano.dxf>               que hay en el plano
    cubica diagnostico <plano.dxf>               decisiones que requieren criterio
    cubica leer        <plano.dxf> <mapeo.json>  medicion segun mapeo de capas
    cubica puente      <medicion> <enlace>       arma el paquete del proyecto
    cubica cantidades  <paquete.json>            genera el libro de cantidades
    cubica validar     [biblioteca.json]         revisa la biblioteca

Sin argumentos muestra esta ayuda.
"""
import sys

VERSION = "0.1"

AYUDA = """
  CUBICA v{v} — cantidades de obra a partir de planos

  RECONOCER EL PLANO
    cubica inventario  <plano.dxf> [<plano2.dxf> ...] [-o salida.json]
        Que hay, que se deduce y que no se puede saber con ese paquete.

    cubica clasificar  <plano.dxf> [-a aprendido.json]
        Que representa cada capa, sin depender de como se llame.

    cubica diagnostico <plano.dxf> [decisiones.json]
        Situaciones que requieren criterio, con respuesta sugerida.

  CUANTIFICAR
    cubica leer        <plano.dxf> <mapeo.json> [medicion.json]
        Mide segun el mapeo de capas y las reglas definidas.

    cubica puente      <medicion.json> <enlace.json> [paquete.json]
        Convierte la medicion en paquete de proyecto.

    cubica cantidades  <paquete.json> [salida.xlsx]
        Genera el libro de cantidades de obra.

  MANTENIMIENTO
    cubica validar     [biblioteca.json]
        Revisa la biblioteca de tipologias y reporta los problemas.

  FLUJO HABITUAL
    1. inventario   ¿alcanza la informacion para cotizar?
    2. clasificar   ¿que hay en el plano?
    3. diagnostico  ¿que decisiones tengo que tomar?
    4. leer / puente / cantidades

  Los archivos biblioteca.json y aprendido.json se leen de la misma
  carpeta que este programa. Son archivos de datos: se pueden editar
  sin volver a compilar.
"""


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help", "/?", "ayuda"):
        print(AYUDA.format(v=VERSION))
        return 0

    orden = sys.argv[1].lower()
    sys.argv = [sys.argv[0]] + sys.argv[2:]

    try:
        if orden in ("validar", "biblioteca"):
            import biblioteca; biblioteca.main()
        elif orden in ("inventario", "inv"):
            import inventario; inventario.main()
        elif orden in ("clasificar", "clasificador"):
            import clasificador; clasificador.main()
        elif orden in ("diagnostico", "diag"):
            import diagnostico; diagnostico.main()
        elif orden in ("leer", "lector"):
            import lector; lector.main()
        elif orden == "puente":
            import puente; puente.main()
        elif orden in ("cantidades", "cubicar"):
            import cubica; cubica.main()
        else:
            print(f"\n  Orden no reconocida: '{orden}'")
            print(AYUDA.format(v=VERSION))
            return 1
    except SystemExit as e:
        return e.code or 0
    except Exception as e:
        print(f"\n  ERROR: {e}\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
