"""
Lógica financiera: catálogo de cuentas, totales, razones financieras,
interpretación en lenguaje natural, análisis vertical/horizontal y
construcción de los diagramas de Sankey.

No depende de Flask: se puede probar o reutilizar por separado.
"""
import unicodedata

# ---------------------------------------------------------------------------
# Catálogo de cuentas
# (clave, etiqueta, sección, alias para importar desde Excel/CSV)
# ---------------------------------------------------------------------------
ER = "Estado de resultados"
AC = "Activo circulante"
ANC = "Activo no circulante"
PC = "Pasivo a corto plazo"
PLP = "Pasivo a largo plazo"
CAP = "Capital contable"

CUENTAS = [
    ("ventas", "Ventas netas", ER, ["ventas", "ingresos", "ingresos por ventas", "ventas totales", "ingresos netos"]),
    ("costo_ventas", "Costo de ventas", ER, ["costo de lo vendido", "costo de venta", "costo de ventas"]),
    ("gastos_venta", "Gastos de venta", ER, ["gastos de venta", "gastos de ventas", "gastos de comercializacion"]),
    ("gastos_admin", "Gastos de administración", ER, ["gastos de administracion", "gastos administrativos", "gastos generales"]),
    ("otros_ingresos", "Otros ingresos", ER, ["otros ingresos", "otros productos", "productos financieros"]),
    ("otros_gastos", "Otros gastos", ER, ["otros gastos"]),
    ("gastos_financieros", "Gastos financieros (intereses)", ER, ["gastos financieros", "intereses", "intereses pagados", "costo financiero"]),
    ("isr", "Impuestos a la utilidad (ISR)", ER, ["isr", "impuestos", "impuesto sobre la renta", "impuestos a la utilidad"]),
    ("depreciacion", "Depreciación y amortización (ya incluida en costos/gastos)", ER, ["depreciacion", "amortizacion", "depreciacion y amortizacion"]),

    ("efectivo", "Efectivo y equivalentes", AC, ["efectivo", "caja", "bancos", "caja y bancos", "efectivo y equivalentes"]),
    ("clientes", "Cuentas por cobrar (clientes)", AC, ["clientes", "cuentas por cobrar", "deudores"]),
    ("inventarios", "Inventarios", AC, ["inventarios", "inventario", "almacen"]),
    ("otros_ac", "Otros activos circulantes", AC, ["otros activos circulantes", "pagos anticipados", "iva acreditable"]),

    ("activo_fijo", "Propiedades, planta y equipo (neto)", ANC, ["activo fijo", "propiedades planta y equipo", "maquinaria y equipo", "inmuebles"]),
    ("otros_anc", "Otros activos no circulantes", ANC, ["otros activos no circulantes", "intangibles", "depositos en garantia"]),

    ("proveedores", "Proveedores", PC, ["proveedores", "cuentas por pagar"]),
    ("deuda_cp", "Préstamos bancarios a corto plazo", PC, ["prestamos a corto plazo", "deuda a corto plazo", "creditos bancarios corto plazo"]),
    ("otros_pc", "Otros pasivos a corto plazo", PC, ["acreedores diversos", "impuestos por pagar", "otros pasivos circulantes", "otros pasivos a corto plazo"]),

    ("deuda_lp", "Préstamos bancarios a largo plazo", PLP, ["prestamos a largo plazo", "deuda a largo plazo", "creditos bancarios largo plazo"]),
    ("otros_plp", "Otros pasivos a largo plazo", PLP, ["otros pasivos a largo plazo", "otros pasivos no circulantes"]),

    ("capital_social", "Capital social", CAP, ["capital social", "aportaciones", "capital aportado"]),
    ("utilidades_retenidas", "Resultados acumulados (incluye el del ejercicio)", CAP,
     ["utilidades retenidas", "resultados acumulados", "resultado de ejercicios anteriores", "utilidades acumuladas"]),
]

CLAVES = [c[0] for c in CUENTAS]
ETIQUETAS = {c[0]: c[1] for c in CUENTAS}
SECCIONES = [ER, AC, ANC, PC, PLP, CAP]

TIPOS_PERIODO = {"anual": 365, "trimestral": 90, "mensual": 30}

# Referencias orientativas de márgenes por giro: (bueno_desde, regular_desde)
GIROS = {
    "general": {"nombre": "General", "margen_bruto": (0.40, 0.20), "margen_neto": (0.10, 0.04)},
    "comercio": {"nombre": "Comercio / distribución", "margen_bruto": (0.25, 0.12), "margen_neto": (0.05, 0.02)},
    "restaurante": {"nombre": "Restaurante / alimentos preparados", "margen_bruto": (0.65, 0.55), "margen_neto": (0.10, 0.04)},
    "produccion": {"nombre": "Producción / manufactura", "margen_bruto": (0.35, 0.20), "margen_neto": (0.08, 0.03)},
    "servicios": {"nombre": "Servicios", "margen_bruto": (0.55, 0.35), "margen_neto": (0.15, 0.06)},
}


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
def normalizar(texto):
    """Minúsculas, sin acentos ni signos, para emparejar conceptos importados."""
    texto = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    texto = "".join(ch if ch.isalnum() else " " for ch in texto.lower())
    return " ".join(texto.split())


_INDICE_ALIAS = {}
for _clave, _etq, _sec, _alias in CUENTAS:
    for _a in [_clave.replace("_", " "), _etq] + _alias:
        _INDICE_ALIAS[normalizar(_a)] = _clave


_PREFIJOS_TOTALES = ("total", "suma", "subtotal", "utilidad bruta", "utilidad de operacion", "utilidad neta",
                     "utilidad antes", "perdida bruta", "perdida de operacion", "perdida neta", "ebitda")


def identificar_cuenta(concepto):
    """Devuelve la clave de cuenta que corresponde a un concepto escrito libremente."""
    n = normalizar(concepto)
    if not n:
        return None
    if n in _INDICE_ALIAS:
        return _INDICE_ALIAS[n]
    # Totales y subtotales del archivo no son cuentas: se ignoran para no duplicar importes
    if n.startswith(_PREFIJOS_TOTALES):
        return None
    # Coincidencia parcial: el alias más largo contenido en el concepto
    candidatos = [(len(a), c) for a, c in _INDICE_ALIAS.items() if a and a in n]
    return max(candidatos)[1] if candidatos else None


def a_numero(valor):
    """Convierte '$1,234.50', '(1,000)' o 1234 a float. Devuelve None si no es número."""
    if valor is None:
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    s = str(valor).strip()
    if not s:
        return None
    negativo = s.startswith("(") and s.endswith(")")
    s = s.strip("()").replace("$", "").replace(",", "").replace(" ", "")
    if s.startswith("-"):
        negativo, s = True, s[1:]
    try:
        n = float(s)
    except ValueError:
        return None
    return -n if negativo else n


def div(a, b):
    return a / b if b else None


# ---------------------------------------------------------------------------
# Totales
# ---------------------------------------------------------------------------
def totales(d):
    g = lambda k: float(d.get(k) or 0)
    t = {}
    t["utilidad_bruta"] = g("ventas") - g("costo_ventas")
    t["gastos_operacion"] = g("gastos_venta") + g("gastos_admin")
    t["utilidad_operacion"] = t["utilidad_bruta"] - t["gastos_operacion"]
    t["uai"] = t["utilidad_operacion"] + g("otros_ingresos") - g("otros_gastos") - g("gastos_financieros")
    t["utilidad_neta"] = t["uai"] - g("isr")
    t["ebitda"] = t["utilidad_operacion"] + g("depreciacion")

    t["activo_circulante"] = sum(g(k) for k in ("efectivo", "clientes", "inventarios", "otros_ac"))
    t["activo_no_circulante"] = g("activo_fijo") + g("otros_anc")
    t["activo_total"] = t["activo_circulante"] + t["activo_no_circulante"]
    t["pasivo_cp"] = g("proveedores") + g("deuda_cp") + g("otros_pc")
    t["pasivo_lp"] = g("deuda_lp") + g("otros_plp")
    t["pasivo_total"] = t["pasivo_cp"] + t["pasivo_lp"]
    t["capital"] = g("capital_social") + g("utilidades_retenidas")
    t["pasivo_mas_capital"] = t["pasivo_total"] + t["capital"]
    t["diferencia_balance"] = t["activo_total"] - t["pasivo_mas_capital"]
    t["deuda_con_costo"] = g("deuda_cp") + g("deuda_lp")
    t["capital_trabajo"] = t["activo_circulante"] - t["pasivo_cp"]
    return t


# ---------------------------------------------------------------------------
# Razones financieras e interpretación
# ---------------------------------------------------------------------------
def _semaforo(valor, bueno, regular, mayor_es_mejor=True):
    if valor is None:
        return "na"
    if mayor_es_mejor:
        return "bueno" if valor >= bueno else "regular" if valor >= regular else "malo"
    return "bueno" if valor <= bueno else "regular" if valor <= regular else "malo"


def _pesos(x):
    return f"${x:,.2f}"


def razones(d, tipo_periodo="anual", giro="general"):
    g = lambda k: float(d.get(k) or 0)
    t = totales(d)
    dias = TIPOS_PERIODO.get(tipo_periodo, 365)
    anualizar = 365 / dias
    ref = GIROS.get(giro, GIROS["general"])
    ventas, costo = g("ventas"), g("costo_ventas")
    r = []

    def agrega(grupo, clave, nombre, valor, formato, formula, semaforo, texto):
        r.append(dict(grupo=grupo, clave=clave, nombre=nombre, valor=valor, formato=formato,
                      formula=formula, semaforo=semaforo if valor is not None else "na",
                      interpretacion=texto if valor is not None else "No se puede calcular con los datos capturados."))

    # --- Rentabilidad ---
    mb = div(t["utilidad_bruta"], ventas)
    b, rg = ref["margen_bruto"]
    agrega("Rentabilidad", "margen_bruto", "Margen bruto", mb, "%", "Utilidad bruta ÷ Ventas",
           _semaforo(mb, b, rg),
           mb is not None and f"De cada peso vendido quedan {_pesos(mb)} después de pagar lo vendido. "
           f"Referencia para {ref['nombre'].lower()}: {b:.0%} o más es sano; menos de {rg:.0%} es estrecho.")

    mo = div(t["utilidad_operacion"], ventas)
    agrega("Rentabilidad", "margen_operativo", "Margen de operación", mo, "%", "Utilidad de operación ÷ Ventas",
           _semaforo(mo, 0.10, 0.04),
           mo is not None and (f"La operación genera {_pesos(mo)} por peso vendido antes de intereses e impuestos."
                               if mo >= 0 else "La operación pierde dinero: los gastos de venta y administración "
                               "superan la utilidad bruta."))

    me = div(t["ebitda"], ventas)
    agrega("Rentabilidad", "margen_ebitda", "Margen EBITDA", me, "%",
           "(Utilidad de operación + Depreciación) ÷ Ventas", _semaforo(me, 0.12, 0.05),
           me is not None and "Mide el flujo que genera la operación antes de depreciación, intereses e impuestos. "
           "Es la base para pagar deuda e invertir.")

    mn = div(t["utilidad_neta"], ventas)
    b, rg = ref["margen_neto"]
    agrega("Rentabilidad", "margen_neto", "Margen neto", mn, "%", "Utilidad neta ÷ Ventas",
           _semaforo(mn, b, rg),
           mn is not None and (f"Al final queda {_pesos(mn)} de utilidad por cada peso vendido."
                               if mn >= 0 else f"Se pierden {_pesos(-mn)} por cada peso vendido."))

    roa = div(t["utilidad_neta"], t["activo_total"])
    roa = roa * anualizar if roa is not None else None
    agrega("Rentabilidad", "roa", "Rendimiento sobre activos (ROA)", roa, "%",
           "Utilidad neta ÷ Activo total (anualizado)", _semaforo(roa, 0.08, 0.03),
           roa is not None and f"Los recursos del negocio rinden {roa:.1%} al año. Compáralo con lo que pagaría "
           "una inversión sin riesgo: si es menor, los activos están poco aprovechados.")

    roe = div(t["utilidad_neta"], t["capital"]) if t["capital"] > 0 else None
    roe = roe * anualizar if roe is not None else None
    agrega("Rentabilidad", "roe", "Rendimiento sobre capital (ROE)", roe, "%",
           "Utilidad neta ÷ Capital contable (anualizado)", _semaforo(roe, 0.15, 0.08),
           roe is not None and f"El dinero de los dueños rinde {roe:.1%} al año.")

    # --- Liquidez ---
    lc = div(t["activo_circulante"], t["pasivo_cp"])
    agrega("Liquidez", "liquidez", "Liquidez corriente", lc, "x", "Activo circulante ÷ Pasivo a corto plazo",
           _semaforo(lc, 1.5, 1.0),
           lc is not None and f"Por cada peso que se debe a corto plazo hay {_pesos(lc)} de activos circulantes. "
           + ("Holgura suficiente." if lc >= 1.5 else "Margen justo; vigila los pagos próximos." if lc >= 1
              else "No alcanza para cubrir las deudas de corto plazo."))

    pa = div(t["activo_circulante"] - g("inventarios"), t["pasivo_cp"])
    agrega("Liquidez", "prueba_acida", "Prueba ácida", pa, "x",
           "(Activo circulante − Inventarios) ÷ Pasivo a corto plazo", _semaforo(pa, 1.0, 0.7),
           pa is not None and "Igual que la liquidez, pero sin contar inventarios, que tardan en volverse efectivo. "
           + ("Se podrían cubrir las deudas inmediatas sin vender inventario." if pa >= 1
              else "Se depende de vender inventario para pagar las deudas de corto plazo."))

    ef = div(g("efectivo"), t["pasivo_cp"])
    agrega("Liquidez", "efectivo", "Razón de efectivo", ef, "x", "Efectivo ÷ Pasivo a corto plazo",
           _semaforo(ef, 0.5, 0.2),
           ef is not None and f"El efectivo disponible cubre {ef:.0%} de las deudas de corto plazo.")

    # --- Endeudamiento ---
    en = div(t["pasivo_total"], t["activo_total"])
    agrega("Endeudamiento", "endeudamiento", "Endeudamiento", en, "%", "Pasivo total ÷ Activo total",
           _semaforo(en, 0.50, 0.70, mayor_es_mejor=False),
           en is not None and f"Los acreedores financian {en:.0%} de los activos; los dueños, el {1 - en:.0%}.")

    if t["capital"] > 0:
        apal = div(t["pasivo_total"], t["capital"])
        texto = apal is not None and f"Por cada peso de los dueños se deben {_pesos(apal)} a terceros."
    else:
        apal, texto = None, None
    agrega("Endeudamiento", "apalancamiento", "Pasivo / Capital", apal, "x", "Pasivo total ÷ Capital contable",
           _semaforo(apal, 1.0, 2.0, mayor_es_mejor=False), texto)
    if t["capital"] <= 0 and t["activo_total"]:
        r[-1]["semaforo"] = "malo"
        r[-1]["interpretacion"] = "El capital contable es cero o negativo: las pérdidas acumuladas ya consumieron la inversión de los dueños."

    if g("gastos_financieros") > 0:
        cob = div(t["utilidad_operacion"], g("gastos_financieros"))
        agrega("Endeudamiento", "cobertura", "Cobertura de intereses", cob, "x",
               "Utilidad de operación ÷ Gastos financieros", _semaforo(cob, 3.0, 1.5),
               f"La utilidad de operación alcanza para pagar {cob:.1f} veces los intereses." if cob >= 1 else
               "La utilidad de operación no alcanza para cubrir los intereses del periodo.")
    else:
        agrega("Endeudamiento", "cobertura", "Cobertura de intereses", None, "x",
               "Utilidad de operación ÷ Gastos financieros", "na", "")
        r[-1]["interpretacion"] = "No hay gastos financieros registrados en el periodo."

    # --- Eficiencia ---
    rot = div(ventas, t["activo_total"])
    rot = rot * anualizar if rot is not None else None
    agrega("Eficiencia", "rotacion_activos", "Rotación de activos", rot, "x", "Ventas ÷ Activo total (anualizado)",
           "na", rot is not None and f"Cada peso invertido en activos genera {_pesos(rot)} de ventas al año.")

    dso = div(g("clientes"), ventas)
    dso = dso * dias if dso is not None else None
    agrega("Eficiencia", "dias_cobro", "Días de cobro", dso, "días", "Clientes ÷ Ventas × días del periodo",
           _semaforo(dso, 30, 60, mayor_es_mejor=False),
           dso is not None and f"Los clientes tardan en promedio {dso:.0f} días en pagar.")

    dio = div(g("inventarios"), costo)
    dio = dio * dias if dio is not None else None
    agrega("Eficiencia", "dias_inventario", "Días de inventario", dio, "días",
           "Inventarios ÷ Costo de ventas × días del periodo", _semaforo(dio, 45, 90, mayor_es_mejor=False),
           dio is not None and f"La mercancía permanece en promedio {dio:.0f} días antes de venderse.")

    dpo = div(g("proveedores"), costo)
    dpo = dpo * dias if dpo is not None else None
    agrega("Eficiencia", "dias_pago", "Días de pago a proveedores", dpo, "días",
           "Proveedores ÷ Costo de ventas × días del periodo", "na",
           dpo is not None and f"Se paga a los proveedores en promedio a {dpo:.0f} días.")

    if None not in (dso, dio, dpo):
        ccc = dso + dio - dpo
        agrega("Eficiencia", "ciclo_efectivo", "Ciclo de conversión de efectivo", ccc, "días",
               "Días de cobro + Días de inventario − Días de pago", _semaforo(ccc, 30, 75, mayor_es_mejor=False),
               f"Pasan {ccc:.0f} días desde que se paga al proveedor hasta que se cobra al cliente; "
               "ese lapso se financia con recursos propios o deuda." if ccc > 0 else
               "Se cobra a los clientes antes de pagar a los proveedores: los proveedores financian la operación.")
    return r


def diagnostico(d, rz, anterior=None):
    """Resumen en lenguaje natural: fortalezas, alertas y observaciones."""
    t = totales(d)
    fortalezas, alertas, notas = [], [], []

    if abs(t["diferencia_balance"]) > 1:
        alertas.append(f"El balance no cuadra: activo total {_pesos(t['activo_total'])} contra pasivo más capital "
                       f"{_pesos(t['pasivo_mas_capital'])} (diferencia {_pesos(t['diferencia_balance'])}). "
                       "Revisa la captura antes de confiar en las razones.")
    if t["utilidad_neta"] < 0:
        alertas.append(f"El periodo cerró con pérdida neta de {_pesos(-t['utilidad_neta'])}.")
    elif t["utilidad_neta"] > 0:
        fortalezas.append(f"El periodo cerró con utilidad neta de {_pesos(t['utilidad_neta'])}.")
    if t["capital_trabajo"] < 0:
        alertas.append(f"Capital de trabajo negativo ({_pesos(t['capital_trabajo'])}): las deudas de corto plazo "
                       "superan los recursos de corto plazo.")

    for x in rz:
        if x["semaforo"] == "bueno" and x["clave"] in ("margen_bruto", "margen_neto", "liquidez", "endeudamiento", "cobertura", "roe"):
            fortalezas.append(f"{x['nombre']}: {formatear(x['valor'], x['formato'])}.")
        elif x["semaforo"] == "malo":
            alertas.append(f"{x['nombre']} ({formatear(x['valor'], x['formato'])}): {x['interpretacion']}")

    if anterior:
        ta = totales(anterior)
        va, vb = float(anterior.get("ventas") or 0), float(d.get("ventas") or 0)
        if va:
            cambio = (vb - va) / va
            (fortalezas if cambio > 0 else alertas).append(
                f"Las ventas {'crecieron' if cambio > 0 else 'cayeron'} {abs(cambio):.1%} respecto al periodo anterior.")
            if ta["utilidad_bruta"] and va and vb:
                mb_a, mb_b = ta["utilidad_bruta"] / va, t["utilidad_bruta"] / vb
                if abs(mb_b - mb_a) >= 0.01:
                    notas.append(f"El margen bruto pasó de {mb_a:.1%} a {mb_b:.1%}: "
                                 + ("los costos crecieron menos que las ventas." if mb_b > mb_a
                                    else "los costos crecieron más rápido que las ventas o bajaron los precios."))
        if ta["utilidad_neta"] and t["utilidad_neta"]:
            c = (t["utilidad_neta"] - ta["utilidad_neta"]) / abs(ta["utilidad_neta"])
            notas.append(f"La utilidad neta varió {c:+.1%} contra el periodo anterior.")

    notas.append("Las referencias de los semáforos son orientativas y generales; compáralas con tu historia "
                 "y con negocios de tu mismo giro y tamaño.")
    return {"fortalezas": fortalezas, "alertas": alertas, "notas": notas}


def formatear(valor, formato):
    if valor is None:
        return "—"
    if formato == "%":
        return f"{valor:.1%}"
    if formato == "x":
        return f"{valor:,.2f}x"
    if formato == "días":
        return f"{valor:,.0f} días"
    return f"${valor:,.2f}"


# ---------------------------------------------------------------------------
# Análisis vertical y horizontal
# ---------------------------------------------------------------------------
def renglones_resultados(d):
    t = totales(d)
    g = lambda k: float(d.get(k) or 0)
    return [
        ("Ventas netas", g("ventas"), "total"),
        ("Costo de ventas", -g("costo_ventas"), ""),
        ("Utilidad bruta", t["utilidad_bruta"], "subtotal"),
        ("Gastos de venta", -g("gastos_venta"), ""),
        ("Gastos de administración", -g("gastos_admin"), ""),
        ("Utilidad de operación", t["utilidad_operacion"], "subtotal"),
        ("Otros ingresos", g("otros_ingresos"), ""),
        ("Otros gastos", -g("otros_gastos"), ""),
        ("Gastos financieros", -g("gastos_financieros"), ""),
        ("Utilidad antes de impuestos", t["uai"], "subtotal"),
        ("Impuestos a la utilidad", -g("isr"), ""),
        ("Utilidad neta", t["utilidad_neta"], "total"),
        ("EBITDA (informativo)", t["ebitda"], "info"),
    ]


def renglones_balance(d):
    t = totales(d)
    g = lambda k: float(d.get(k) or 0)
    filas = []
    for sec, total_key, total_nombre in ((AC, "activo_circulante", "Total activo circulante"),
                                          (ANC, "activo_no_circulante", "Total activo no circulante")):
        filas += [(ETIQUETAS[k], g(k), "") for k, _, s, _ in CUENTAS if s == sec]
        filas.append((total_nombre, t[total_key], "subtotal"))
    filas.append(("ACTIVO TOTAL", t["activo_total"], "total"))
    for sec, total_key, total_nombre in ((PC, "pasivo_cp", "Total pasivo a corto plazo"),
                                          (PLP, "pasivo_lp", "Total pasivo a largo plazo")):
        filas += [(ETIQUETAS[k], g(k), "") for k, _, s, _ in CUENTAS if s == sec]
        filas.append((total_nombre, t[total_key], "subtotal"))
    filas.append(("PASIVO TOTAL", t["pasivo_total"], "subtotal"))
    filas += [(ETIQUETAS[k], g(k), "") for k, _, s, _ in CUENTAS if s == CAP]
    filas.append(("CAPITAL CONTABLE", t["capital"], "subtotal"))
    filas.append(("PASIVO + CAPITAL", t["pasivo_mas_capital"], "total"))
    return filas


def analisis(d, anterior=None):
    """Agrega % vertical y variación horizontal a cada renglón."""
    def armar(filas, filas_ant, base):
        salida = []
        for i, (nombre, valor, tipo) in enumerate(filas):
            fila = {"nombre": nombre, "valor": valor, "tipo": tipo,
                    "vertical": div(valor, base) if base else None,
                    "anterior": None, "var_abs": None, "var_pct": None}
            if filas_ant:
                va = filas_ant[i][1]
                fila["anterior"] = va
                fila["var_abs"] = valor - va
                fila["var_pct"] = div(valor - va, abs(va)) if va else None
            salida.append(fila)
        return salida

    t = totales(d)
    return {
        "resultados": armar(renglones_resultados(d), renglones_resultados(anterior) if anterior else None,
                            float(d.get("ventas") or 0)),
        "balance": armar(renglones_balance(d), renglones_balance(anterior) if anterior else None,
                         t["activo_total"]),
    }


# ---------------------------------------------------------------------------
# Diagramas de Sankey
# ---------------------------------------------------------------------------
COLORES = {
    "ingreso": "#2f6fdb",
    "utilidad": "#1f9d6b",
    "costo": "#d9534f",
    "gasto": "#e8833a",
    "impuesto": "#8e5cc7",
    "perdida": "#a61b1b",
    "activo": "#2f6fdb",
    "pasivo": "#d9534f",
    "capital": "#1f9d6b",
    "neutro": "#6b7280",
}


class _Sankey:
    def __init__(self):
        self.nodos, self.colores, self.indice = [], [], {}
        self.src, self.tgt, self.val, self.lcol = [], [], [], []

    def nodo(self, nombre, tipo):
        if nombre not in self.indice:
            self.indice[nombre] = len(self.nodos)
            self.nodos.append(nombre)
            self.colores.append(COLORES[tipo])
        return self.indice[nombre]

    def flujo(self, origen, destino, valor, tipo_destino):
        if valor <= 0.005:
            return
        self.src.append(origen)
        self.tgt.append(destino)
        self.val.append(round(valor, 2))
        self.lcol.append(_rgba(COLORES[tipo_destino], 0.35))

    def repartir(self, origen, entrada, salidas, nombre_resto, tipo_resto, nombre_perdida):
        """Reparte `entrada` entre `salidas`; lo que sobra va a `nombre_resto`.
        Si las salidas superan la entrada, la diferencia entra como pérdida."""
        total = sum(v for _, v, _ in salidas if v > 0)
        for nombre, valor, tipo in salidas:
            if valor > 0:
                self.flujo(origen, self.nodo(nombre, tipo), valor, tipo)
        resto = entrada - total
        if resto > 0.005:
            destino = self.nodo(nombre_resto, tipo_resto)
            self.flujo(origen, destino, resto, tipo_resto)
            return destino, resto
        if resto < -0.005:
            p = self.nodo(nombre_perdida, "perdida")
            self.flujo(p, origen, -resto, "perdida")
        return None, 0.0

    def a_dict(self, titulo, advertencias=None):
        return {"titulo": titulo, "nodos": self.nodos, "colores": self.colores,
                "source": self.src, "target": self.tgt, "value": self.val, "link_colores": self.lcol,
                "advertencias": advertencias or []}


def _rgba(hex_color, alfa):
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alfa})"


def sankey_resultados(d):
    g = lambda k: max(float(d.get(k) or 0), 0.0)
    s = _Sankey()
    advertencias = []
    ventas = g("ventas")
    if ventas <= 0:
        return s.a_dict("Estado de resultados", ["Captura las ventas para generar el diagrama."])

    n_ventas = s.nodo("Ventas netas", "ingreso")
    n_ub, ub = s.repartir(n_ventas, ventas, [("Costo de ventas", g("costo_ventas"), "costo")],
                          "Utilidad bruta", "utilidad", "Pérdida bruta")

    uo, n_uo = 0.0, None
    if n_ub is not None:
        n_uo, uo = s.repartir(n_ub, ub, [("Gastos de venta", g("gastos_venta"), "gasto"),
                                         ("Gastos de administración", g("gastos_admin"), "gasto")],
                              "Utilidad de operación", "utilidad", "Pérdida de operación")
    else:
        for nombre, k in (("Gastos de venta", "gastos_venta"), ("Gastos de administración", "gastos_admin")):
            if g(k):
                p = s.nodo("Pérdida de operación", "perdida")
                s.flujo(p, s.nodo(nombre, "gasto"), g(k), "gasto")

    # Utilidad antes de impuestos: utilidad de operación + otros ingresos
    entrada_uai = uo + g("otros_ingresos")
    salidas_uai = [("Gastos financieros", g("gastos_financieros"), "gasto"),
                   ("Otros gastos", g("otros_gastos"), "gasto"),
                   ("ISR", g("isr"), "impuesto")]
    if entrada_uai > 0:
        n_uai = s.nodo("Utilidad antes de otros conceptos", "utilidad")
        if n_uo is not None:
            s.flujo(n_uo, n_uai, uo, "utilidad")
        if g("otros_ingresos"):
            n_oi = s.nodo("Otros ingresos", "ingreso")
            s.flujo(n_oi, n_uai, g("otros_ingresos"), "utilidad")
        s.repartir(n_uai, entrada_uai, salidas_uai, "Utilidad neta", "utilidad", "Pérdida neta")
    else:
        p = s.nodo("Pérdida neta", "perdida")
        for nombre, v, tipo in salidas_uai:
            if v:
                s.flujo(p, s.nodo(nombre, tipo), v, tipo)

    for k in ("ventas", "costo_ventas", "gastos_venta", "gastos_admin", "otros_ingresos", "otros_gastos",
              "gastos_financieros", "isr"):
        if float(d.get(k) or 0) < 0:
            advertencias.append(f"{ETIQUETAS[k]} tiene un valor negativo; en el diagrama se tomó como cero.")
    return s.a_dict("¿A dónde se van las ventas?", advertencias)


def sankey_balance(d):
    """Fuentes de financiamiento (pasivo y capital) → Activo total → en qué está invertido."""
    s = _Sankey()
    advertencias = []
    t = totales(d)
    g = lambda k: float(d.get(k) or 0)
    if t["activo_total"] <= 0:
        return s.a_dict("Balance general", ["Captura los activos para generar el diagrama."])

    n_total = s.nodo("Activo total", "neutro")
    grupos_fuente = [
        ("Pasivo a corto plazo", "pasivo", ["proveedores", "deuda_cp", "otros_pc"]),
        ("Pasivo a largo plazo", "pasivo", ["deuda_lp", "otros_plp"]),
        ("Capital contable", "capital", ["capital_social", "utilidades_retenidas"]),
    ]
    for grupo, tipo, claves in grupos_fuente:
        positivos = [(k, g(k)) for k in claves if g(k) > 0]
        negativos = [(k, -g(k)) for k in claves if g(k) < 0]
        pos, neg = sum(v for _, v in positivos), sum(v for _, v in negativos)
        if pos <= 0 and neg <= 0:
            continue
        n_grupo = s.nodo(grupo, tipo)
        for k, v in positivos:
            s.flujo(s.nodo(ETIQUETAS[k], tipo), n_grupo, v, tipo)
        # Partidas negativas (p. ej. pérdidas acumuladas) restan dentro de su grupo;
        # si superan al grupo, el excedente se cubre con el activo.
        parte_grupo = min(1.0, pos / neg) if neg else 0.0
        for k, v in negativos:
            nombre = "Pérdidas acumuladas" if k == "utilidades_retenidas" else f"{ETIQUETAS[k]} (negativo)"
            n_neg = s.nodo(nombre, "perdida")
            s.flujo(n_grupo, n_neg, v * parte_grupo, "perdida")
            s.flujo(n_total, n_neg, v * (1 - parte_grupo), "perdida")
        if pos - neg > 0:
            s.flujo(n_grupo, n_total, pos - neg, tipo)
        if tipo == "capital" and pos - neg < 0:
            advertencias.append("El capital contable es negativo: las pérdidas acumuladas superan la inversión "
                                "de los dueños y se cubren con recursos de terceros.")

    grupos_uso = [
        ("Activo circulante", ["efectivo", "clientes", "inventarios", "otros_ac"]),
        ("Activo no circulante", ["activo_fijo", "otros_anc"]),
    ]
    for grupo, claves in grupos_uso:
        positivos = [(k, g(k)) for k in claves if g(k) > 0]
        suma = sum(v for _, v in positivos)
        if suma <= 0:
            continue
        n_grupo = s.nodo(grupo, "activo")
        s.flujo(n_total, n_grupo, suma, "activo")
        for k, v in positivos:
            s.flujo(n_grupo, s.nodo(ETIQUETAS[k], "activo"), v, "activo")

    if abs(t["diferencia_balance"]) > 1:
        advertencias.append(f"El balance no cuadra por {_pesos(t['diferencia_balance'])}; el diagrama refleja "
                            "los datos tal como se capturaron.")
    return s.a_dict("¿Con qué se financia y en qué está invertido?", advertencias)
