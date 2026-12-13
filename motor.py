"""
CUBICA — Motor de tipologias parametricas

Cubicar: sacar cantidades de obra.

Separa geometria (formulas), criterios de medida (contrato) y precio (APU).
Las formulas se evaluan en un espacio de nombres restringido que contiene los
parametros de la tipologia, los criterios del proyecto y las cantidades ya
calculadas, lo que permite encadenamiento.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from math import floor, sqrt, ceil
from typing import Any


# --------------------------------------------------------------------------
# Tablas de referencia
# --------------------------------------------------------------------------

# Peso lineal de barra corrugada, kg/m — NTC 2289
PESO_BARRA = {3: 0.560, 4: 0.994, 5: 1.552, 6: 2.235, 7: 3.042, 8: 3.973}


def peso_acero(numero: int, longitud: float, cantidad: float) -> float:
    """kg de acero para 'cantidad' barras del '#numero' de 'longitud' metros."""
    return PESO_BARRA[int(numero)] * longitud * cantidad


ENTORNO_BASE = {
    "floor": floor, "ceil": ceil, "sqrt": sqrt,
    "min": min, "max": max, "abs": abs, "round": round, "sum": sum,
    "peso_acero": peso_acero, "PESO_BARRA": PESO_BARRA,
    "float": float, "int": int, "len": len,
}


# --------------------------------------------------------------------------
# Modelo
# --------------------------------------------------------------------------

@dataclass
class Parametro:
    codigo: str
    nombre: str
    unidad: str
    obligatorio: bool = True
    defecto: Any = None
    minimo: float | None = None
    maximo: float | None = None

    def validar(self, valor):
        if valor is None:
            if self.obligatorio:
                raise ValueError(f"Parametro obligatorio sin valor: {self.codigo} ({self.nombre})")
            return self.defecto
        if isinstance(valor, (int, float)):
            if self.minimo is not None and valor < self.minimo:
                raise ValueError(f"{self.codigo} = {valor} por debajo del minimo {self.minimo}")
            if self.maximo is not None and valor > self.maximo:
                raise ValueError(f"{self.codigo} = {valor} por encima del maximo {self.maximo}")
        return valor


@dataclass
class Criterio:
    """Decision del contrato. Se configura una vez por proyecto."""
    codigo: str
    pregunta: str
    opciones: list[str]
    defecto: str
    afecta: list[str] = field(default_factory=list)


@dataclass
class Cantidad:
    codigo: str
    nombre: str
    unidad: str
    formula: str
    item_apu: str | None = None
    facturable: bool = True   # False = cantidad intermedia de apoyo
    nota: str = ""
    # Codigo de APU alterno cuando el contrato agrupa items.
    # Formato: (codigo_criterio, valor_que_lo_activa, codigo_apu_alterno)
    item_apu_alt: tuple | None = None

    def apu_efectivo(self, criterios: dict) -> str | None:
        """Devuelve el codigo de APU que aplica segun los criterios del contrato."""
        if self.item_apu_alt:
            cod, valor, alterno = self.item_apu_alt
            if criterios.get(cod) == valor:
                return alterno
        return self.item_apu


@dataclass
class Catalogo:
    """Genera una cantidad por cada entrada de un parametro tipo diccionario.

    Sirve para los capitulos que se miden por conteo de dispositivos o por
    tramos de red, donde el numero de items no es fijo sino que depende de lo
    que traiga el proyecto: salidas electricas, aparatos sanitarios, tuberia
    por diametro.
    """
    parametro: str                 # parametro dict {clave: cantidad}
    unidad: str
    items: dict                    # clave -> (nombre, item_apu)
    factor: float | str = 1.0      # multiplicador comun; puede ser una formula

    def expandir(self, valores: dict) -> dict:
        f = self.factor
        if isinstance(f, str):
            try:
                f = eval(f, {"__builtins__": {}, **valores}, {})
            except Exception as e:
                raise ValueError(
                    f"fallo el factor del catalogo '{self.parametro}': {e}") from e
        datos = valores.get(self.parametro) or {}
        if not isinstance(datos, dict):
            raise ValueError(
                f"El parametro '{self.parametro}' debe ser un diccionario "
                f"{{clave: cantidad}}, llego {type(datos).__name__}")
        salida, desconocidas = {}, []
        for clave, cant in datos.items():
            if clave not in self.items:
                desconocidas.append(clave)
                continue
            nombre, apu = self.items[clave]
            salida[clave] = {
                "nombre": nombre, "unidad": self.unidad,
                "valor": cant * f, "item_apu": apu,
                "facturable": True, "formula": f"{self.parametro}['{clave}']",
                "nota": "",
            }
        if desconocidas:
            raise ValueError(
                f"Claves no reconocidas en '{self.parametro}': {', '.join(desconocidas)}. "
                f"Validas: {', '.join(sorted(self.items))}")
        return salida


@dataclass
class Tipologia:
    id: str
    nombre: str
    capitulo: str
    parametros: list[Parametro]
    cantidades: list[Cantidad]
    criterios: list[Criterio] = field(default_factory=list)
    catalogos: list[Catalogo] = field(default_factory=list)
    version: str = "1.0"

    def calcular(self, valores: dict, criterios_proyecto: dict) -> dict:
        ns = dict(ENTORNO_BASE)

        # 1. parametros validados
        for p in self.parametros:
            ns[p.codigo] = p.validar(valores.get(p.codigo, p.defecto))

        # 2. criterios: se toma el del proyecto, si no el defecto de la tipologia
        for c in self.criterios:
            ns[c.codigo] = criterios_proyecto.get(c.codigo, c.defecto)

        # 3. cantidades encadenadas, en orden de declaracion
        resultado = {}
        for q in self.cantidades:
            try:
                # ns va como globals: las expresiones generadoras no ven el ambito local
                valor = eval(q.formula, {"__builtins__": {}, **ns}, {})
            except Exception as e:
                raise ValueError(f"[{self.id}] fallo la formula de {q.codigo}: {e}") from e
            ns[q.codigo] = valor
            crit_efectivos = {c.codigo: ns[c.codigo] for c in self.criterios}
            resultado[q.codigo] = {
                "nombre": q.nombre, "unidad": q.unidad, "valor": valor,
                "item_apu": q.apu_efectivo(crit_efectivos), "facturable": q.facturable,
                "formula": q.formula, "nota": q.nota,
            }
        # 4. catalogos: una cantidad por cada entrada declarada en el proyecto
        for cat in self.catalogos:
            for clave, q in cat.expandir(ns).items():
                resultado[f"{cat.parametro}:{clave}"] = q

        return resultado

