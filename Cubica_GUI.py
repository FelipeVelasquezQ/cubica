"""
CUBICA — Cantidades de obra a partir de planos de diseno

Ventana unica: se abren los planos, se procesan y se ve el resultado.

Uso:
    python Cubica_GUI.py
    (o doble clic en Cubica.exe una vez compilado)
"""
from __future__ import annotations
import os, sys, io, json, threading, traceback, subprocess, contextlib

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext

VERSION = "0.1"
APP = "CUBICA"

from marca import (TINTA, TINTA_2, LINEA, COTA, COTA_OSC, RETICULA,
                   RETICULA_O, PAPEL, PAPEL_2, AMBAR, VERDE, ROJO,
                   dibujar_logo, DISPLAY, TITULO, CUERPO, MENUDA, DATOS)


def carpeta_base() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


class Cubica(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP} — cantidades de obra a partir de planos")
        self.geometry("1180x780")
        self.minsize(1000, 660)
        self.configure(bg=PAPEL)

        self.planos: list[str] = []
        self.supuestos: dict = {}
        self._cantidades: list = []
        self._clasif: list = []
        self._avisos: list = []
        self.salida_dir = carpeta_base()
        self._construir()
        self._log(f"{APP} v{VERSION}\n", "titulo")
        self._log("Abra uno o varios planos en formato DWG o DXF para comenzar.\n\n")
        self._verificar_entorno()

    # ------------------------------------------------------------------
    def _construir(self):
        est = ttk.Style(self)
        try: est.theme_use("clam")
        except Exception: pass
        est.configure("TFrame", background=PAPEL)
        est.configure("Panel.TFrame", background=TINTA)
        est.configure("Bloque.TFrame", background=TINTA_2)
        est.configure("TLabel", background=PAPEL, foreground=TINTA, font=CUERPO)
        est.configure("Marca.TLabel", background=TINTA, foreground="white",
                      font=DISPLAY)
        est.configure("Sub.TLabel", background=TINTA, foreground=COTA_OSC,
                      font=MENUDA)
        est.configure("Seccion.TLabel", background=TINTA, foreground=AMBAR,
                      font=("Segoe UI Semibold", 9))
        est.configure("Pie.TLabel", background=TINTA, foreground=COTA_OSC,
                      font=MENUDA)
        est.configure("Nota.TLabel", background=TINTA, foreground=COTA_OSC,
                      font=("Segoe UI", 9))

        # botones del panel oscuro: contorno claro sobre tinta
        est.configure("TButton", font=CUERPO, padding=(14, 11),
                      background=TINTA_2, foreground="#E8EEF8",
                      borderwidth=0, relief="flat")
        est.map("TButton",
                background=[("active", LINEA), ("disabled", TINTA)],
                foreground=[("disabled", RETICULA_O)])
        # accion principal: el ambar, el unico color pleno de la interfaz
        est.configure("Accion.TButton", font=("Segoe UI Semibold", 11),
                      padding=(14, 13), background=AMBAR, foreground=TINTA,
                      borderwidth=0, relief="flat")
        est.map("Accion.TButton",
                background=[("active", "#F0AC3E"), ("disabled", TINTA_2)],
                foreground=[("disabled", COTA_OSC)])
        est.configure("Claro.TButton", font=CUERPO, padding=(12, 8),
                      background=PAPEL, foreground=TINTA, borderwidth=1,
                      relief="solid")
        est.map("Claro.TButton", background=[("active", PAPEL_2)])
        est.configure("TProgressbar", background=AMBAR, troughcolor=TINTA_2,
                      borderwidth=0, thickness=3)

        # el pie se reserva primero para que el panel lateral nunca lo tape
        pie = ttk.Frame(self, style="Panel.TFrame", height=34)
        pie.pack(fill="x", side="bottom"); pie.pack_propagate(False)
        self.estado = ttk.Label(pie, text="Listo", style="Pie.TLabel")
        self.estado.pack(side="left", padx=26)
        self.prog = ttk.Progressbar(pie, mode="indeterminate", length=170)

        cuerpo = ttk.Frame(self); cuerpo.pack(fill="both", expand=True)

        # panel izquierdo
        izq = ttk.Frame(cuerpo, style="Panel.TFrame", width=318)
        izq.pack(side="left", fill="y"); izq.pack_propagate(False)

        # marca dentro del panel: logo sobre reticula y nombre
        lienzo = tk.Canvas(izq, width=318, height=118, bg=TINTA,
                           highlightthickness=0)
        lienzo.pack(fill="x")
        dibujar_logo(lienzo, 52, 22, lado=21, fondo=TINTA,
                     reticula=RETICULA_O, tinta="#0C1729", linea=LINEA)
        lienzo.create_text(110, 46, text="CÚBICA", anchor="w", fill="white",
                           font=("Segoe UI Semibold", 22))
        lienzo.create_text(111, 70, text="cantidades de obra", anchor="w",
                           fill=COTA_OSC, font=("Segoe UI", 10))
        lienzo.create_line(24, 100, 294, 100, fill=RETICULA_O)

        def sec(txt):
            ttk.Label(izq, text=txt, style="Seccion.TLabel").pack(
                anchor="w", padx=24, pady=(15, 6))

        sec("PLANOS")
        ttk.Button(izq, text="Abrir planos…", style="Accion.TButton",
                   command=self.abrir).pack(fill="x", padx=24)
        ttk.Label(izq, text="Formatos DWG y DXF",
                  style="Nota.TLabel").pack(anchor="w", padx=24, pady=(6,0))
        ttk.Button(izq, text="Quitar todos",
                   command=self.limpiar).pack(fill="x", padx=24, pady=(7,0))

        self.lista = tk.Listbox(izq, height=4, font=MENUDA,
                                bg=PAPEL, fg=TINTA, relief="flat",
                                highlightthickness=1, highlightbackground=RETICULA,
                                selectbackground="#E7EDF7", selectforeground=TINTA,
                                activestyle="none")
        self.lista.pack(fill="x", padx=24, pady=(12, 0))

        sec("ANÁLISIS")
        self.b_inv = ttk.Button(izq, text="¿Qué se puede cuantificar?",
                                command=lambda: self.correr("inventario"))
        self.b_inv.pack(fill="x", padx=24)
        self.b_cla = ttk.Button(izq, text="¿Qué hay en el plano?",
                                command=lambda: self.correr("clasificar"))
        self.b_cla.pack(fill="x", padx=24, pady=(7,0))
        self.b_dia = ttk.Button(izq, text="Decisiones pendientes",
                                command=lambda: self.correr("diagnostico"))
        self.b_dia.pack(fill="x", padx=24, pady=(7,0))

        sec("CANTIDADES")
        self.b_can = ttk.Button(izq, text="Calcular cantidades",
                                style="Accion.TButton", command=self.cantidades)
        self.b_can.pack(fill="x", padx=24)

        self.b_exp = ttk.Button(izq, text="Exportar a Excel", state="disabled",
                                command=self.exportar)
        self.b_exp.pack(fill="x", padx=24, pady=(9,0))
        ttk.Button(izq, text="Revisar supuestos",
                   command=self.supuestos_dialogo).pack(fill="x", padx=24, pady=(7,0))

        ttk.Label(izq, text=f"v{VERSION}",
                  style="Nota.TLabel").pack(side="bottom", pady=(0, 14))

        # panel derecho
        der = ttk.Frame(cuerpo); der.pack(side="left", fill="both", expand=True)
        cab = ttk.Frame(der); cab.pack(fill="x", padx=26, pady=(22, 10))
        ttk.Label(cab, text="Resultado", font=TITULO).pack(side="left")
        ttk.Button(cab, text="Guardar…", style="Claro.TButton",
                   command=self.guardar_texto).pack(side="right")
        ttk.Button(cab, text="Limpiar", style="Claro.TButton",
                   command=lambda: self._limpiar_log()).pack(side="right", padx=(0,8))

        self.txt = scrolledtext.ScrolledText(
            der, wrap="none", font=DATOS, bg=PAPEL, fg=TINTA,
            relief="flat", highlightthickness=1, highlightbackground=RETICULA,
            padx=20, pady=16, insertbackground=TINTA, spacing1=1)
        self.txt.pack(fill="both", expand=True, padx=26, pady=(0, 16))
        self.txt.tag_config("titulo", foreground=TINTA,
                            font=("Segoe UI Semibold", 16))
        self.txt.tag_config("ok",   foreground=VERDE, font=("Consolas", 11, "bold"))
        self.txt.tag_config("mal",  foreground=ROJO,  font=("Consolas", 11, "bold"))
        self.txt.tag_config("aviso",foreground=AMBAR, font=("Consolas", 11, "bold"))
        self.txt.tag_config("tenue", foreground=COTA)

    # ------------------------------------------------------------------
    def _log(self, s, tag=None):
        self.txt.insert("end", s, tag or ())
        self.txt.see("end"); self.update_idletasks()

    def _limpiar_log(self):
        self.txt.delete("1.0", "end")

    def _estado(self, s):
        self.estado.config(text=s); self.update_idletasks()

    def _botones(self, activos: bool):
        est = "normal" if activos else "disabled"
        for b in (self.b_inv, self.b_cla, self.b_dia, self.b_can):
            b.config(state=est)

    def _verificar_entorno(self):
        faltan = []
        for m in ("ezdxf", "openpyxl"):
            try: __import__(m)
            except ImportError: faltan.append(m)
        bib = os.path.join(carpeta_base(), "biblioteca.json")
        if not os.path.exists(bib):
            faltan.append("biblioteca.json")
        if faltan:
            self._log("  FALTA: " + ", ".join(faltan) + "\n", "mal")
            self._log("  Instale las librerías con:  pip install ezdxf openpyxl\n\n", "tenue")
        else:
            try:
                import biblioteca
                n = len(biblioteca.cargar())
                self._log(f"  Biblioteca cargada: {n} tipologías.\n", "ok")
            except Exception as e:
                self._log(f"  Aviso al cargar la biblioteca: {e}\n", "mal")
            try:
                import conversor
                if conversor.buscar_oda():
                    self._log("  Conversión de DWG disponible.\n\n", "ok")
                else:
                    self._log("  Conversión de DWG no disponible: instale "
                              "ODA File Converter\n", "tenue")
                    self._log("  para poder abrir planos DWG directamente.\n\n", "tenue")
            except Exception:
                pass

    # ------------------------------------------------------------------
    def abrir(self):
        rs = filedialog.askopenfilenames(
            title="Seleccione los planos",
            filetypes=[("Planos de AutoCAD", "*.dwg *.dxf"),
                       ("Planos DWG", "*.dwg"), ("Planos DXF", "*.dxf"),
                       ("Todos los archivos", "*.*")])
        if not rs: return
        self.salida_dir = os.path.dirname(rs[0])
        hay_dwg = any(r.lower().endswith(".dwg") for r in rs)
        if hay_dwg:
            self._botones(False)
            self.prog.pack(side="right", padx=24); self.prog.start(12)
            self._estado("Convirtiendo DWG a DXF…")
            self._log("Convirtiendo los planos DWG…\n", "tenue")
            threading.Thread(target=self._convertir, args=(list(rs),),
                             daemon=True).start()
        else:
            self._cargar(list(rs))

    def _convertir(self, rutas):
        """Los DWG se convierten en segundo plano: puede tardar minutos."""
        try:
            import conversor
            listos = conversor.preparar(
                rutas, aviso=lambda m: self.after(0, self._log, m + "\n", "tenue"))
            self.after(0, self._cargar, listos)
        except Exception as e:
            self.after(0, self._error_conversion, str(e))

    def _error_conversion(self, msg):
        self.prog.stop(); self.prog.pack_forget(); self._botones(True)
        self._log("\n  " + msg + "\n\n", "mal")
        self._estado("No se pudo convertir")
        messagebox.showwarning(APP, msg)

    def _cargar(self, rutas):
        self.prog.stop(); self.prog.pack_forget(); self._botones(True)
        self._clasif = []
        for r in rutas:
            if r not in self.planos:
                self.planos.append(r)
                self.lista.insert("end", "  " + os.path.basename(r))
        if not self.planos: return
        self._log(f"{len(self.planos)} plano(s) listo(s).\n", "ok")
        for p in self.planos:
            self._log(f"    {os.path.basename(p)}\n", "tenue")
        self._log("\n")
        self._estado("Listo")

    def limpiar(self):
        self.planos.clear(); self.lista.delete(0, "end")
        self.supuestos.clear(); self._clasif = []; self._cantidades = []
        self._estado("Listo")

    def abrir_carpeta(self):
        d = self.salida_dir
        try:
            if sys.platform.startswith("win"): os.startfile(d)
            elif sys.platform == "darwin": subprocess.run(["open", d])
            else: subprocess.run(["xdg-open", d])
        except Exception as e:
            messagebox.showerror(APP, f"No se pudo abrir la carpeta:\n{e}")

    def guardar_texto(self):
        r = filedialog.asksaveasfilename(
            defaultextension=".txt", initialdir=self.salida_dir,
            filetypes=[("Texto", "*.txt")], title="Guardar el resultado")
        if not r: return
        open(r, "w", encoding="utf-8").write(self.txt.get("1.0", "end"))
        self._estado(f"Guardado en {os.path.basename(r)}")

    # ------------------------------------------------------------------
    def correr(self, accion):
        if not self.planos:
            messagebox.showinfo(APP, "Abra primero uno o varios planos.")
            return
        self._botones(False)
        self.prog.pack(side="right", padx=24); self.prog.start(12)
        self._estado("Procesando…")
        threading.Thread(target=self._trabajo, args=(accion,), daemon=True).start()

    def _trabajo(self, accion):
        try:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                if accion == "inventario":
                    import inventario as M
                    datos = [M.leer(p) for p in self.planos]
                    M.imprimir(M.inventariar(datos))
                elif accion == "clasificar":
                    import clasificador as M
                    apf = os.path.join(carpeta_base(), "aprendido.json")
                    apr = json.load(open(apf, encoding="utf-8")) if os.path.exists(apf) else {}
                    for p in self.planos:
                        print(f"\n  {os.path.basename(p)}")
                        res, _ = M.clasificar(p, apr)
                        esp = M.resumen_especialidad(res)
                        print(f"  ESPECIALIDAD: " +
                              ", ".join(f"{k} ({v})" for k, v in list(esp.items())[:3]))
                        print(f"\n  {'CAPA':26s}{'COMPORTA.':16s}{'UND':5s}"
                              f"{'CANT':>7s}{'MEDIDA':>11s}  QUE ES")
                        print("  " + "-"*84)
                        for r in res:
                            med = f"{r['longitud']:,.1f}" if r["longitud"] else str(r["entidades"])
                            marca = "" if r["confianza"] >= 3 else "   <-- confirmar"
                            print(f"  {r['capa'][:25]:26s}{r['comportamiento']:16s}"
                                  f"{r['unidad']:5s}{r['entidades']:7d}{med:>11s}"
                                  f"  {r['concepto'] or '?'}{marca}")
                elif accion == "diagnostico":
                    import diagnostico as M
                    for p in self.planos:
                        print(f"\n  {os.path.basename(p)}")
                        r = M.analizar(p)
                        d = r["decisiones"]
                        if not d:
                            print("  Sin decisiones pendientes.")
                            continue
                        print(f"  DECISIONES REQUERIDAS: {len(d)}\n")
                        for i, x in enumerate(d, 1):
                            reg = M.REGLAS[x["regla"]]
                            print(f"  {i}. {reg['titulo']} — {x['capa']}")
                            print(f"     {x['detalle']}")
                            if x["impacto_m"]:
                                print(f"     impacto: {x['impacto_m']:,.1f} m")
                            if reg["opciones"]:
                                print("     " + "  ".join(
                                    f"[{o}]" + (" <- sugerido" if o == x["sugerido"] else "")
                                    for o in reg["opciones"]))
                            print()
            self.after(0, self._fin, buf.getvalue(), None)
        except Exception:
            self.after(0, self._fin, None, traceback.format_exc())

    def _fin(self, texto, error):
        self.prog.stop(); self.prog.pack_forget()
        self._botones(True)
        if error:
            self._log("\n  ERROR\n", "mal")
            self._log(error + "\n", "tenue")
            self._estado("Terminó con error")
        else:
            self._log(texto + "\n")
            self._estado("Listo")

    # ------------------------------------------------------------------
    def cantidades(self):
        """Mide los planos y arma el cuadro de cantidades, sin archivos intermedios."""
        if not self.planos:
            messagebox.showinfo(APP, "Abra primero uno o varios planos.")
            return
        self._botones(False)
        self.prog.pack(side="right", padx=26); self.prog.start(12)
        self._estado("Leyendo los planos…")
        threading.Thread(target=self._preguntar_y_calcular, daemon=True).start()

    def _preguntar_y_calcular(self):
        """Antes de calcular, pide los datos que el plano no contiene."""
        try:
            import clasificador, armador
            apf = os.path.join(carpeta_base(), "aprendido.json")
            apr = json.load(open(apf, encoding="utf-8")) if os.path.exists(apf) else {}
            self._clasif = []
            faltan = []
            for p in self.planos:
                res, _ = clasificador.clasificar(p, apr)
                self._clasif.append(res)
                for k in armador.supuestos_necesarios(res):
                    if k not in faltan and k not in self.supuestos:
                        faltan.append(k)
            self.after(0, self._pedir_datos, faltan)
        except Exception:
            self.after(0, self._fin, None, traceback.format_exc())

    def _pedir_datos(self, faltan):
        """Ventana con los datos que hacen falta para este plano."""
        self.prog.stop(); self.prog.pack_forget(); self._botones(True)
        if not faltan:
            self._seguir_calculo(); return
        import armador
        v = tk.Toplevel(self); v.title("Datos que el plano no contiene")
        v.configure(bg=PAPEL); v.resizable(False, False)
        v.transient(self); v.grab_set()
        ttk.Label(v, text="Estos datos no están en el plano",
                  font=TITULO).grid(row=0, column=0, columnspan=3, sticky="w",
                                    padx=24, pady=(22, 4))
        ttk.Label(v, text="Confirme cada valor o cámbielo. El sugerido es el "
                          "usual del oficio.", foreground=COTA).grid(
            row=1, column=0, columnspan=3, sticky="w", padx=24, pady=(0, 16))
        campos = {}
        for i, k in enumerate(faltan, 2):
            val, und, por = armador.SUPUESTOS[k]
            ttk.Label(v, text=k.replace("_", " ").capitalize()).grid(
                row=i, column=0, sticky="w", padx=(24, 12), pady=5)
            e = ttk.Entry(v, width=10, font=CUERPO)
            e.insert(0, str(val)); e.grid(row=i, column=1, pady=5)
            ttk.Label(v, text=f"{und}    {por}", foreground=COTA,
                      font=MENUDA).grid(row=i, column=2, sticky="w",
                                        padx=(12, 24))
            campos[k] = e
        if faltan: campos[faltan[0]].focus_set()

        def aceptar():
            for k, e in campos.items():
                try: self.supuestos[k] = float(e.get().replace(",", "."))
                except ValueError: self.supuestos[k] = armador.SUPUESTOS[k][0]
            v.destroy(); self._seguir_calculo()

        z = ttk.Frame(v); z.grid(row=len(faltan)+2, column=0, columnspan=3,
                                 sticky="e", padx=24, pady=(20, 22))
        ttk.Button(z, text="Cancelar", style="Claro.TButton",
                   command=v.destroy).pack(side="left", padx=(0, 8))
        ttk.Button(z, text="Calcular", style="Accion.TButton",
                   command=aceptar).pack(side="left")
        v.bind("<Return>", lambda _e: aceptar())
        v.update_idletasks()
        x = self.winfo_rootx() + (self.winfo_width() - v.winfo_width()) // 2
        y = self.winfo_rooty() + 140
        v.geometry(f"+{x}+{y}")

    def _seguir_calculo(self):
        self._botones(False)
        self.prog.pack(side="right", padx=26); self.prog.start(12)
        self._estado("Calculando cantidades…")
        threading.Thread(target=self._calcular, daemon=True).start()

    def _calcular(self):
        try:
            import clasificador, armador
            if not getattr(self, "_clasif", None):
                apf = os.path.join(carpeta_base(), "aprendido.json")
                apr = json.load(open(apf, encoding="utf-8")) if os.path.exists(apf) else {}
                self._clasif = [clasificador.clasificar(p, apr)[0] for p in self.planos]
            todas, avisos = [], []
            for p, res in zip(self.planos, self._clasif):
                part, av = armador.armar(res, self.supuestos)
                todas += part
                avisos += [f"{os.path.basename(p)}: {a}" for a in av]
            cons = armador.consolidar(todas)
            self.after(0, self._mostrar_cantidades, cons, avisos)
        except Exception:
            self.after(0, self._fin, None, traceback.format_exc())

    def _mostrar_cantidades(self, cons, avisos):
        self.prog.stop(); self.prog.pack_forget(); self._botones(True)
        self._cantidades = cons
        self._avisos = avisos
        if not cons:
            self._log("\n  No se obtuvieron cantidades de estos planos.\n", "mal")
            self._log("  Revise la clasificación: puede que las capas no se hayan "
                      "reconocido.\n\n", "tenue")
            self._estado("Sin cantidades")
            return
        self._log("\n  CANTIDADES DE OBRA\n", "titulo")
        self._log(f"  {'DESCRIPCIÓN':38s}{'UND':6s}{'CANTIDAD':>14s}   ORIGEN\n")
        self._log("  " + "-"*86 + "\n")
        n_as = 0
        for c in cons:
            org = ("medido en el plano" if not c["asumidos"]
                   else "usa " + ", ".join(c["asumidos"]))
            if c["asumidos"]: n_as += 1
            self._log(f"  {c['descripcion'][:37]:38s}{c['unidad']:6s}"
                      f"{c['cantidad']:14,.2f}   ")
            self._log(org + "\n", "tenue" if not c["asumidos"] else "aviso")
        self._log("\n")
        if n_as:
            self._log(f"  {n_as} partida(s) usan un dato que no está en el plano "
                      f"y usted confirmó.\n", "aviso")
            self._log("  Puede cambiarlo en «Revisar supuestos» y volver a calcular.\n\n",
                      "tenue")
        if avisos:
            self._log(f"  {len(avisos)} punto(s) a revisar:\n", "aviso")
            for a in avisos[:6]:
                self._log(f"    {a}\n", "tenue")
            self._log("\n")
        self._estado(f"{len(cons)} partidas calculadas")
        self.b_exp.config(state="normal")

    def supuestos_dialogo(self):
        """Deja cambiar los valores que no salen del plano."""
        import armador
        v = tk.Toplevel(self); v.title("Supuestos"); v.configure(bg=PAPEL)
        v.resizable(False, False); v.transient(self); v.grab_set()
        ttk.Label(v, text="Valores que no están en el plano",
                  font=TITULO).grid(row=0, column=0, columnspan=3,
                                    sticky="w", padx=22, pady=(20, 4))
        ttk.Label(v, text="Cámbielos si el proyecto define otros.",
                  foreground=COTA).grid(row=1, column=0, columnspan=3,
                                        sticky="w", padx=22, pady=(0, 14))
        campos = {}
        for i, (k, (val, und, por)) in enumerate(armador.SUPUESTOS.items(), 2):
            ttk.Label(v, text=k.replace("_", " ")).grid(
                row=i, column=0, sticky="w", padx=(22, 10), pady=3)
            e = ttk.Entry(v, width=9, font=CUERPO)
            e.insert(0, str(self.supuestos.get(k, val)))
            e.grid(row=i, column=1, pady=3)
            ttk.Label(v, text=f"{und}   {por}", foreground=COTA,
                      font=MENUDA).grid(row=i, column=2, sticky="w", padx=(10, 22))
            campos[k] = e

        def guardar():
            for k, e in campos.items():
                try: self.supuestos[k] = float(e.get().replace(",", "."))
                except ValueError: pass
            v.destroy()
            self._estado("Supuestos actualizados — vuelva a calcular")

        z = ttk.Frame(v); z.grid(row=len(campos)+2, column=0, columnspan=3,
                                 sticky="e", padx=22, pady=(16, 20))
        ttk.Button(z, text="Cancelar", style="Claro.TButton",
                   command=v.destroy).pack(side="left", padx=(0, 8))
        ttk.Button(z, text="Guardar", style="Accion.TButton",
                   command=guardar).pack(side="left")

    def exportar(self):
        if not getattr(self, "_cantidades", None):
            messagebox.showinfo(APP, "Calcule primero las cantidades.")
            return
        sal = filedialog.asksaveasfilename(
            title="Guardar el cuadro de cantidades", defaultextension=".xlsx",
            initialdir=self.salida_dir, initialfile="Cantidades.xlsx",
            filetypes=[("Libro de Excel", "*.xlsx")])
        if not sal: return
        try:
            import armador
            nombre = os.path.basename(self.planos[0]) if self.planos else ""
            n = armador.a_excel(self._cantidades, self._avisos, self.supuestos,
                                sal, proyecto=f"Obtenidas de {nombre}")
            self._log(f"\n  Cuadro exportado: {n} partidas\n", "ok")
            self._log(f"    {sal}\n\n", "tenue")
            self._estado("Cuadro exportado")
            if messagebox.askyesno(APP, "Cuadro exportado.\n\n¿Abrirlo ahora?"):
                try:
                    if sys.platform.startswith("win"): os.startfile(sal)
                    else: subprocess.run(["xdg-open", sal])
                except Exception: pass
        except Exception as e:
            messagebox.showerror(APP, f"No se pudo exportar:\n\n{e}")


if __name__ == "__main__":
    Cubica().mainloop()
