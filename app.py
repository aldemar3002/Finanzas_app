"""
Estados financieros con Flask.

Ejecutar:
    pip install -r requirements.txt
    python app.py
Abrir http://127.0.0.1:5000
"""
import csv
import io
import os
from datetime import date, datetime

from flask import Flask, flash, redirect, render_template, request, send_file, url_for, abort
from flask_sqlalchemy import SQLAlchemy
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill

import finanzas as fz

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "cambia-esta-clave-en-produccion")
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get(
    "DATABASE_URL", "sqlite:///" + os.path.join(BASE_DIR, "finanzas.db"))
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB por archivo
db = SQLAlchemy(app)


# ---------------------------------------------------------------------------
# Modelos
# ---------------------------------------------------------------------------
class Empresa(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(150), nullable=False, unique=True)
    giro = db.Column(db.String(30), default="general")
    periodos = db.relationship("Periodo", backref="empresa", cascade="all, delete-orphan",
                               order_by="Periodo.fecha_cierre.desc()")


class Periodo(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    empresa_id = db.Column(db.Integer, db.ForeignKey("empresa.id"), nullable=False)
    nombre = db.Column(db.String(80), nullable=False)          # p. ej. "Ejercicio 2025"
    tipo = db.Column(db.String(15), default="anual")           # anual | trimestral | mensual
    fecha_cierre = db.Column(db.Date, nullable=False)
    notas = db.Column(db.Text, default="")
    creado = db.Column(db.DateTime, default=datetime.utcnow)


# Una columna numérica por cada cuenta del catálogo
for _clave in fz.CLAVES:
    setattr(Periodo, _clave, db.Column(db.Float, default=0.0))


def datos(periodo):
    return {k: getattr(periodo, k) or 0.0 for k in fz.CLAVES} if periodo else None


def periodo_anterior(p):
    return (Periodo.query.filter(Periodo.empresa_id == p.empresa_id, Periodo.tipo == p.tipo,
                                 Periodo.fecha_cierre < p.fecha_cierre)
            .order_by(Periodo.fecha_cierre.desc()).first())


# ---------------------------------------------------------------------------
# Filtros de plantilla
# ---------------------------------------------------------------------------
@app.template_filter("pesos")
def f_pesos(v):
    if v is None:
        return "—"
    return f"-${abs(v):,.2f}" if v < 0 else f"${v:,.2f}"


@app.template_filter("pct")
def f_pct(v):
    return "—" if v is None else f"{v:.1%}"


@app.template_filter("fmt")
def f_fmt(v, formato):
    return fz.formatear(v, formato)


@app.context_processor
def globales():
    return {"GIROS": fz.GIROS, "TIPOS": fz.TIPOS_PERIODO, "anio": date.today().year}


# ---------------------------------------------------------------------------
# Rutas: empresas y periodos
# ---------------------------------------------------------------------------
@app.route("/")
def inicio():
    empresas = Empresa.query.order_by(Empresa.nombre).all()
    return render_template("index.html", empresas=empresas)


@app.post("/empresas")
def crear_empresa():
    nombre = request.form.get("nombre", "").strip()
    giro = request.form.get("giro", "general")
    if not nombre:
        flash("Escribe el nombre de la empresa.", "error")
    elif Empresa.query.filter_by(nombre=nombre).first():
        flash("Ya existe una empresa con ese nombre.", "error")
    else:
        db.session.add(Empresa(nombre=nombre, giro=giro if giro in fz.GIROS else "general"))
        db.session.commit()
        flash(f"Empresa «{nombre}» creada.", "ok")
    return redirect(url_for("inicio"))


@app.post("/empresas/<int:eid>/giro")
def cambiar_giro(eid):
    e = db.get_or_404(Empresa, eid)
    giro = request.form.get("giro", "general")
    e.giro = giro if giro in fz.GIROS else "general"
    db.session.commit()
    flash("Giro actualizado; los semáforos de márgenes se recalcularon.", "ok")
    return redirect(request.referrer or url_for("inicio"))


@app.post("/empresas/<int:eid>/eliminar")
def eliminar_empresa(eid):
    e = db.get_or_404(Empresa, eid)
    db.session.delete(e)
    db.session.commit()
    flash(f"Empresa «{e.nombre}» eliminada con todos sus periodos.", "ok")
    return redirect(url_for("inicio"))


def _leer_formulario(p):
    p.nombre = request.form.get("nombre", "").strip() or "Periodo sin nombre"
    p.tipo = request.form.get("tipo", "anual") if request.form.get("tipo") in fz.TIPOS_PERIODO else "anual"
    try:
        p.fecha_cierre = datetime.strptime(request.form.get("fecha_cierre", ""), "%Y-%m-%d").date()
    except ValueError:
        p.fecha_cierre = date.today()
    p.notas = request.form.get("notas", "")
    errores = []
    for k in fz.CLAVES:
        bruto = request.form.get(k, "")
        n = fz.a_numero(bruto)
        if bruto.strip() and n is None:
            errores.append(fz.ETIQUETAS[k])
        setattr(p, k, n or 0.0)
    return errores


@app.route("/empresas/<int:eid>/periodos/nuevo", methods=["GET", "POST"])
def nuevo_periodo(eid):
    e = db.get_or_404(Empresa, eid)
    p = Periodo(empresa_id=e.id, tipo="anual", fecha_cierre=date(date.today().year - 1, 12, 31),
                nombre=f"Ejercicio {date.today().year - 1}")
    if request.method == "POST":
        errores = _leer_formulario(p)
        if errores:
            flash("No se entendieron estos importes: " + ", ".join(errores), "error")
            return render_template("form.html", e=e, p=p, cuentas=fz.CUENTAS, secciones=fz.SECCIONES)
        db.session.add(p)
        db.session.commit()
        flash("Periodo guardado.", "ok")
        return redirect(url_for("detalle", pid=p.id))
    return render_template("form.html", e=e, p=p, cuentas=fz.CUENTAS, secciones=fz.SECCIONES)


@app.route("/periodos/<int:pid>/editar", methods=["GET", "POST"])
def editar_periodo(pid):
    p = db.get_or_404(Periodo, pid)
    if request.method == "POST":
        errores = _leer_formulario(p)
        if errores:
            db.session.rollback()
            flash("No se entendieron estos importes: " + ", ".join(errores), "error")
        else:
            db.session.commit()
            flash("Cambios guardados.", "ok")
            return redirect(url_for("detalle", pid=p.id))
    return render_template("form.html", e=p.empresa, p=p, cuentas=fz.CUENTAS, secciones=fz.SECCIONES)


@app.post("/periodos/<int:pid>/eliminar")
def eliminar_periodo(pid):
    p = db.get_or_404(Periodo, pid)
    eid = p.empresa_id
    db.session.delete(p)
    db.session.commit()
    flash("Periodo eliminado.", "ok")
    return redirect(url_for("inicio") + f"#empresa-{eid}")


# ---------------------------------------------------------------------------
# Análisis e interpretación
# ---------------------------------------------------------------------------
@app.route("/periodos/<int:pid>")
def detalle(pid):
    p = db.get_or_404(Periodo, pid)
    d = datos(p)
    ant = periodo_anterior(p)
    da = datos(ant)
    rz = fz.razones(d, p.tipo, p.empresa.giro)
    grupos = {}
    for x in rz:
        grupos.setdefault(x["grupo"], []).append(x)
    return render_template(
        "detalle.html", p=p, ant=ant, t=fz.totales(d),
        grupos=grupos, diag=fz.diagnostico(d, rz, da), an=fz.analisis(d, da),
        sankey_er=fz.sankey_resultados(d), sankey_bg=fz.sankey_balance(d))


@app.route("/empresas/<int:eid>/tendencia")
def tendencia(eid):
    e = db.get_or_404(Empresa, eid)
    periodos = sorted(e.periodos, key=lambda x: x.fecha_cierre)
    filas = []
    for p in periodos:
        d = datos(p)
        t = fz.totales(d)
        rz = {x["clave"]: x["valor"] for x in fz.razones(d, p.tipo, e.giro)}
        filas.append({"p": p, "t": t, "rz": rz})
    serie = {
        "etiquetas": [f["p"].nombre for f in filas],
        "ventas": [f["p"].ventas or 0 for f in filas],
        "utilidad_neta": [f["t"]["utilidad_neta"] for f in filas],
        "margen_neto": [(f["rz"].get("margen_neto") or 0) * 100 for f in filas],
        "liquidez": [f["rz"].get("liquidez") for f in filas],
    }
    return render_template("tendencia.html", e=e, filas=filas, serie=serie)


# ---------------------------------------------------------------------------
# Importación y plantilla
# ---------------------------------------------------------------------------
def _filas_de_archivo(archivo):
    nombre = (archivo.filename or "").lower()
    contenido = archivo.read()
    if nombre.endswith((".xlsx", ".xlsm")):
        wb = load_workbook(io.BytesIO(contenido), data_only=True, read_only=True)
        for hoja in wb.worksheets:
            for fila in hoja.iter_rows(values_only=True):
                yield [c for c in fila if c is not None and str(c).strip() != ""]
    elif nombre.endswith((".csv", ".txt")):
        texto = contenido.decode("utf-8-sig", errors="replace")
        dialecto = csv.Sniffer().sniff(texto[:2048], delimiters=",;\t") if texto.strip() else csv.excel
        for fila in csv.reader(io.StringIO(texto), dialecto):
            yield [c for c in fila if c.strip()]
    else:
        raise ValueError("Formato no admitido. Usa .xlsx o .csv.")


def interpretar_archivo(archivo):
    """Lee pares concepto-importe y los asigna a cuentas del catálogo."""
    valores, reconocidos, ignorados = {}, [], []
    for fila in _filas_de_archivo(archivo):
        if len(fila) < 2:
            continue
        concepto = next((c for c in fila if fz.a_numero(c) is None), None)
        importe = next((fz.a_numero(c) for c in reversed(fila) if fz.a_numero(c) is not None), None)
        if concepto is None or importe is None:
            continue
        clave = fz.identificar_cuenta(concepto)
        if clave:
            valores[clave] = valores.get(clave, 0.0) + importe
            reconocidos.append((str(concepto), fz.ETIQUETAS[clave], importe))
        else:
            ignorados.append((str(concepto), importe))
    return valores, reconocidos, ignorados


@app.route("/empresas/<int:eid>/importar", methods=["GET", "POST"])
def importar(eid):
    e = db.get_or_404(Empresa, eid)
    if request.method == "POST":
        archivo = request.files.get("archivo")
        if not archivo or not archivo.filename:
            flash("Selecciona un archivo.", "error")
            return redirect(request.url)
        try:
            valores, reconocidos, ignorados = interpretar_archivo(archivo)
        except Exception as ex:  # archivo dañado o formato no admitido
            flash(f"No se pudo leer el archivo: {ex}", "error")
            return redirect(request.url)
        if not valores:
            flash("No se reconoció ninguna cuenta. Descarga la plantilla para ver el formato esperado.", "error")
            return redirect(request.url)
        p = Periodo(empresa=e, nombre=request.form.get("nombre") or "Periodo importado",
                    tipo=request.form.get("tipo") if request.form.get("tipo") in fz.TIPOS_PERIODO else "anual")
        try:
            p.fecha_cierre = datetime.strptime(request.form.get("fecha_cierre", ""), "%Y-%m-%d").date()
        except ValueError:
            p.fecha_cierre = date.today()
        for k in fz.CLAVES:
            setattr(p, k, valores.get(k, 0.0))
        db.session.add(p)
        db.session.commit()
        return render_template("importado.html", p=p, reconocidos=reconocidos, ignorados=ignorados)
    return render_template("importar.html", e=e)


@app.route("/plantilla.xlsx")
def plantilla():
    wb = Workbook()
    ws = wb.active
    ws.title = "Estados financieros"
    ws.append(["Concepto", "Importe"])
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F3A5F")
    for seccion in fz.SECCIONES:
        ws.append([])
        ws.append([seccion.upper()])
        ws.cell(ws.max_row, 1).font = Font(bold=True)
        for clave, etiqueta, sec, _ in fz.CUENTAS:
            if sec == seccion:
                ws.append([etiqueta, 0])
                ws.cell(ws.max_row, 2).number_format = '"$"#,##0.00'
    ws.column_dimensions["A"].width = 58
    ws.column_dimensions["B"].width = 20
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(buf, as_attachment=True, download_name="plantilla_estados_financieros.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.route("/periodos/<int:pid>/exportar.xlsx")
def exportar(pid):
    p = db.get_or_404(Periodo, pid)
    d = datos(p)
    an = fz.analisis(d)
    wb = Workbook()
    for titulo, filas in (("Resultados", an["resultados"]), ("Balance", an["balance"])):
        ws = wb.create_sheet(titulo)
        ws.append([f"{p.empresa.nombre} — {p.nombre}"])
        ws.append(["Concepto", "Importe", "% vertical"])
        for f in filas:
            ws.append([f["nombre"], f["valor"], f["vertical"]])
            ws.cell(ws.max_row, 2).number_format = '"$"#,##0.00;[Red]-"$"#,##0.00'
            ws.cell(ws.max_row, 3).number_format = "0.0%"
            if f["tipo"] in ("subtotal", "total"):
                ws.cell(ws.max_row, 1).font = Font(bold=True)
        ws.column_dimensions["A"].width = 50
        ws.column_dimensions["B"].width = 20
    ws = wb.create_sheet("Razones")
    ws.append(["Razón", "Valor", "Fórmula", "Interpretación"])
    for x in fz.razones(d, p.tipo, p.empresa.giro):
        ws.append([x["nombre"], fz.formatear(x["valor"], x["formato"]), x["formula"], x["interpretacion"]])
    ws.column_dimensions["A"].width = 32
    ws.column_dimensions["C"].width = 45
    ws.column_dimensions["D"].width = 90
    del wb["Sheet"]
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    nombre = f"{p.empresa.nombre}_{p.nombre}".replace(" ", "_")
    return send_file(buf, as_attachment=True, download_name=f"{nombre}.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


# ---------------------------------------------------------------------------
# Datos de ejemplo
# ---------------------------------------------------------------------------
EJEMPLO = {
    "Ejercicio 2024": dict(ventas=4_850_000, costo_ventas=3_020_000, gastos_venta=610_000, gastos_admin=540_000,
                           otros_ingresos=35_000, otros_gastos=18_000, gastos_financieros=96_000, isr=181_000,
                           depreciacion=145_000, efectivo=310_000, clientes=420_000, inventarios=530_000,
                           otros_ac=60_000, activo_fijo=1_650_000, otros_anc=80_000, proveedores=390_000,
                           deuda_cp=220_000, otros_pc=110_000, deuda_lp=640_000, otros_plp=0,
                           capital_social=1_000_000, utilidades_retenidas=690_000),
    "Ejercicio 2025": dict(ventas=5_420_000, costo_ventas=3_470_000, gastos_venta=690_000, gastos_admin=575_000,
                           otros_ingresos=42_000, otros_gastos=25_000, gastos_financieros=88_000, isr=184_000,
                           depreciacion=160_000, efectivo=365_000, clientes=545_000, inventarios=610_000,
                           otros_ac=70_000, activo_fijo=1_780_000, otros_anc=80_000, proveedores=430_000,
                           deuda_cp=200_000, otros_pc=125_000, deuda_lp=560_000, otros_plp=0,
                           capital_social=1_000_000, utilidades_retenidas=1_135_000),
}


@app.post("/ejemplo")
def cargar_ejemplo():
    nombre = "Empresa de ejemplo, S.A. de C.V."
    if Empresa.query.filter_by(nombre=nombre).first():
        flash("La empresa de ejemplo ya existe.", "error")
        return redirect(url_for("inicio"))
    e = Empresa(nombre=nombre, giro="comercio")
    db.session.add(e)
    for i, (nom, vals) in enumerate(EJEMPLO.items()):
        p = Periodo(empresa=e, nombre=nom, tipo="anual", fecha_cierre=date(2024 + i, 12, 31))
        for k, v in vals.items():
            setattr(p, k, float(v))
        db.session.add(p)
    db.session.commit()
    flash("Se cargó una empresa de ejemplo con dos ejercicios.", "ok")
    return redirect(url_for("inicio"))


@app.errorhandler(413)
def demasiado_grande(_):
    flash("El archivo supera 5 MB.", "error")
    return redirect(request.referrer or url_for("inicio"))


with app.app_context():
    db.create_all()

if __name__ == "__main__":
    app.run(debug=True)
