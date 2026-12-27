"""Interfaz Qt opcional para los motores de Véspera Migración 0.3 (Linux)."""
import argparse
import copy
from datetime import datetime
import os
from pathlib import Path
import sys

from PySide6.QtCore import Qt, QThread, QTimer, Slot
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QFileDialog, QFormLayout,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow, QMessageBox,
    QPlainTextEdit, QProgressBar, QPushButton, QSplitter, QTabWidget,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

import planificador
import prioridades
import transferir
from gui_usbhelper import PanelUSBHelper


def visible(value):
    return planificador.visible(value)


def multilinea(value):
    return "\n".join(visible(line) for line in str(value).split("\n"))


TIPOS = {"candidata": "Aplicación candidata", "componente_o_actualizacion": "Componente / actualización",
         "paquete_appx_por_revisar": "Paquete de Windows", "dependencia_appx": "Dependencia de Windows",
         "por_revisar": "Por revisar"}


def cantidad(n):
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if n < 1024 or unit == "TiB":
            return f"{n:,.1f} {unit}"
        n /= 1024


def etiqueta(text):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    return label


def tabla(headers):
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setAlternatingRowColors(True)
    table.setWordWrap(False)
    table.verticalHeader().hide()
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    table.horizontalHeader().setStretchLastSection(True)
    return table


def rellenar(table, rows):
    table.setUpdatesEnabled(False)
    try:
        table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            for j, text in enumerate(row):
                item = QTableWidgetItem(visible(text))
                item.setToolTip(visible(text))
                table.setItem(i, j, item)
    finally:
        table.setUpdatesEnabled(True)


class Trabajo(QThread):
    """Una llamada al motor; los widgets se actualizan solo en el hilo principal."""
    def __init__(self, operation, parent):
        super().__init__(parent)
        self.operation = operation
        self.resultado = None
        self.error = None

    def run(self):
        try:
            self.resultado = self.operation()
        except Exception as error:
            self.error = f"{type(error).__name__}: {error}"


class Ventana(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Véspera · Migración")
        self.resize(1080, 790)
        self.plan_apps = None
        self.prioridades_modificadas = False
        self.plan_copia = None
        self.apps_visibles = []
        self.trabajo = None
        self.al_completar = None
        self.al_fallar = None
        self.controles = []
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(24, 20, 24, 18)
        title = etiqueta("Véspera  /  Migración")
        font = title.font()
        font.setPointSize(23)
        font.setBold(True)
        title.setFont(font)
        layout.addWidget(title)
        layout.addWidget(etiqueta("Tus aplicaciones y tus archivos, paso a paso."))
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)
        self.crear_apps()
        self.crear_copia()
        self.usbhelper = PanelUSBHelper(self)
        self.tabs.addTab(self.usbhelper, "3 · Preferencias de USB Helper")
        self.controles.append(self.usbhelper)
        self.progreso = QProgressBar()
        self.progreso.setRange(0, 0)
        self.progreso.setTextVisible(False)
        self.progreso.setFixedHeight(5)
        self.progreso.hide()
        layout.addWidget(self.progreso)
        self.estado = etiqueta("Listo. Abre un inventario o prueba el ejemplo.")
        self.estado.setAccessibleName("Estado de la operación")
        layout.addWidget(self.estado)
        self.actualizar_controles()

    def boton(self, text, slot, layout):
        button = QPushButton(text)
        button.clicked.connect(slot)
        layout.addWidget(button)
        self.controles.append(button)
        return button

    def crear_apps(self):
        page = QWidget()
        self.tabs.addTab(page, "1 · Aplicaciones")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 18, 16, 16)
        layout.addWidget(etiqueta(
            "Abre el informe JSON del inventario de Windows. Las propuestas son orientativas; "
            "esta ventana todavía no instala aplicaciones ni configura Bottles."))
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        self.boton("Abrir inventario…", self.elegir_inventario, buttons)
        self.boton("Ver ejemplo", self.cargar_ejemplo, buttons)
        self.importar_prioridades = self.boton("Recuperar prioridades…", self.recuperar_prioridades, buttons)
        buttons.addStretch()
        self.exportar_apps = self.boton("Guardar propuestas…", self.guardar_apps, buttons)
        self.fuente_apps = etiqueta("Ningún inventario abierto.")
        layout.addWidget(self.fuente_apps)
        self.resumen_apps = etiqueta("Las coincidencias del catálogo se muestran como propuestas; lo desconocido queda por investigar.")
        layout.addWidget(self.resumen_apps)
        self.estado_prioridades = etiqueta("Marca Prioridad en las aplicaciones que más te interesen. No autoriza instalaciones.")
        layout.addWidget(self.estado_prioridades)
        filters = QHBoxLayout()
        layout.addLayout(filters)
        self.buscar = QLineEdit()
        self.buscar.setPlaceholderText("Buscar por nombre o editor…")
        self.buscar.setAccessibleName("Buscar aplicaciones por nombre o editor")
        self.buscar.textChanged.connect(self.filtrar_apps)
        filters.addWidget(self.buscar, 1)
        self.filtro = QComboBox()
        self.filtro.setAccessibleName("Filtrar entradas del inventario")
        for name, key in (("Todas las entradas", "todas"), ("Candidatas a aplicaciones", "candidata"),
                          ("Con propuesta Linux", "linux"), ("Pendientes de investigación", "pendiente"),
                          ("Solo prioritarias", "prioritarias")):
            self.filtro.addItem(name, key)
        self.filtro.currentIndexChanged.connect(self.filtrar_apps)
        filters.addWidget(self.filtro)
        self.controles.extend([self.buscar, self.filtro])
        split = QSplitter(Qt.Orientation.Vertical)
        self.apps = tabla(["Nombre", "Editor", "Tipo de entrada", "Propuesta", "Prioridad"])
        self.apps.horizontalHeader().setStretchLastSection(False)
        self.apps.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.apps.setColumnWidth(0, 235)
        self.apps.setColumnWidth(1, 190)
        self.apps.setColumnWidth(2, 195)
        self.apps.setColumnWidth(3, 210)
        self.apps.setColumnWidth(4, 80)
        self.apps.itemSelectionChanged.connect(self.detalle_app)
        self.apps.itemChanged.connect(self.cambiar_prioridad)
        split.addWidget(self.apps)
        self.detalles = QPlainTextEdit()
        self.detalles.setReadOnly(True)
        self.detalles.setPlaceholderText("Selecciona una entrada para consultar sus detalles.")
        self.detalles.setAccessibleName("Detalles de la aplicación seleccionada")
        split.addWidget(self.detalles)
        split.setSizes([330, 150])
        layout.addWidget(split, 1)
        self.carpetas_apps = etiqueta("Las rutas de Windows no se convierten automáticamente en carpetas locales.")
        layout.addWidget(self.carpetas_apps)

    def crear_copia(self):
        page = QWidget()
        self.tabs.addTab(page, "2 · Copia local")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 18, 16, 16)
        layout.addWidget(etiqueta(
            "Copia una carpeta local completa en un destino nuevo. Primero analiza y revisa "
            "la lista; después podrás confirmar la copia. Los originales se conservan."))
        form = QFormLayout()
        layout.addLayout(form)
        self.origen = QLineEdit()
        self.origen.setPlaceholderText("Elige una carpeta de prueba")
        self.origen.setAccessibleName("Carpeta de origen")
        source_row = QHBoxLayout()
        source_row.addWidget(self.origen)
        self.boton("Elegir…", self.elegir_origen, source_row)
        form.addRow("Origen", source_row)
        self.padre = QLineEdit()
        self.padre.setPlaceholderText("Carpeta existente donde guardar la copia")
        self.padre.setAccessibleName("Carpeta contenedora del destino")
        parent_row = QHBoxLayout()
        parent_row.addWidget(self.padre)
        self.boton("Elegir…", self.elegir_padre, parent_row)
        form.addRow("Guardar dentro de", parent_row)
        self.nombre = QLineEdit("copia-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
        self.nombre.setAccessibleName("Nombre de la nueva carpeta de destino")
        form.addRow("Nombre nuevo", self.nombre)
        for edit in (self.origen, self.padre, self.nombre):
            edit.textChanged.connect(self.invalidar_plan)
            self.controles.append(edit)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        self.analizar = self.boton("Analizar carpeta", self.analizar_copia, buttons)
        self.exportar_copia = self.boton("Guardar plan…", self.guardar_copia, buttons)
        buttons.addStretch()
        self.ejecutar = self.boton("Revisar y copiar…", self.confirmar_copia, buttons)
        self.resumen_copia = etiqueta("Aún no hay un plan. Analizar no copia archivos.")
        self.resumen_copia.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.resumen_copia)
        self.archivos = tabla(["Archivo relativo al origen", "Tamaño"])
        self.archivos.setColumnWidth(0, 650)
        layout.addWidget(self.archivos, 1)
        layout.addWidget(etiqueta(
            "Primera versión: una carpeta por operación, hasta 10 000 archivos y carpetas. "
            "No admite enlaces ni comprueba archivos disponibles solo en la nube. "
            "Conserva contenido y fecha de modificación de los archivos; "
            "no conserva permisos, propietarios ni metadatos extendidos."))

    def actualizar_controles(self):
        idle = self.trabajo is None
        for widget in self.controles:
            widget.setEnabled(idle)
        self.exportar_apps.setEnabled(idle and self.plan_apps is not None)
        self.importar_prioridades.setEnabled(idle and self.plan_apps is not None)
        self.apps.setEnabled(idle)
        ready = idle and self.plan_copia is not None
        self.exportar_copia.setEnabled(ready)
        enough = bool(self.plan_copia and self.plan_copia["libres_al_planificar"] >=
                      self.plan_copia["bytes"] + self.plan_copia["margen_bytes"])
        self.ejecutar.setEnabled(ready and enough)

    def informar(self, title, text):
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(title)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(multilinea(text))
        box.setStandardButtons(QMessageBox.StandardButton.Ok)
        box.exec()

    def iniciar(self, operation, success, status, failure=None):
        if self.trabajo is not None:
            return
        self.al_completar, self.al_fallar = success, failure
        self.trabajo = Trabajo(operation, self)
        self.trabajo.finished.connect(self.terminar)
        self.estado.setText(status)
        self.progreso.show()
        self.actualizar_controles()
        self.trabajo.start()

    @Slot()
    def terminar(self):
        job = self.trabajo
        if job is None:
            return
        # finished se emite al salir de run; wait completa la limpieza del hilo.
        job.wait()
        success, failure = self.al_completar, self.al_fallar
        self.trabajo = None
        self.al_completar = self.al_fallar = None
        self.progreso.hide()
        try:
            if job.error is not None:
                self.estado.setText("La operación no se completó.")
                if failure:
                    failure(job.error)
                else:
                    self.informar("No se pudo completar", job.error)
            else:
                success(job.resultado)
        finally:
            job.deleteLater()
            self.actualizar_controles()

    def elegir_inventario(self):
        path, _ = QFileDialog.getOpenFileName(self, "Abrir inventario de Windows", str(Path.home()), "Inventarios (*.json)")
        if path:
            self.cargar_inventario(path)

    def cargar_inventario(self, path=None):
        if self.trabajo is not None or not self.permitir_descartar():
            return
        self.prioridades_modificadas = False
        self.plan_apps = None
        self.apps_visibles = []
        self.apps.setRowCount(0)
        self.detalles.clear()
        source = str(path) if path is not None else "Ejemplo ficticio · no contiene tus datos"
        self.fuente_apps.setText(visible(source))
        self.resumen_apps.setText("Leyendo inventario…")
        self.carpetas_apps.setText("")
        self.actualizar_prioridades()

        def operation():
            data = planificador.cargar_json(path) if path is not None else planificador.demo()
            catalog = planificador.cargar_json(Path(__file__).with_name("catalogo.json"))
            return planificador.crear_plan(data, catalog)

        def failed(error):
            self.resumen_apps.setText("No se cargó el informe. Se admite el inventario Windows 0.1.")
            self.informar("Inventario no disponible", error)

        self.iniciar(operation, self.mostrar_apps, "Leyendo el informe y preparando propuestas…", failed)

    def cargar_ejemplo(self):
        self.cargar_inventario()

    def mostrar_apps(self, plan):
        self.plan_apps = plan
        r = plan["resumen"]
        prefix = "EJEMPLO · " if plan["simulacion"] else ""
        self.resumen_apps.setText(
            f"{prefix}{r['registros_consolidados']} registros · {r['propuestas_linux']} propuestas Linux · "
            f"{r['pendientes_investigacion']} pendientes. No es un recuento de programas únicos.")
        self.carpetas_apps.setText(
            f"Carpetas declaradas: {r['carpetas']} · Solapamientos: {r['solapamientos']}. "
            "Su disponibilidad y tamaño aún no se han comprobado.")
        self.filtrar_apps()
        self.actualizar_prioridades()
        self.estado.setText("Propuestas listas. No se ha instalado ni copiado nada.")

    def filtrar_apps(self, *_):
        if self.plan_apps is None:
            return
        query, mode = self.buscar.text().casefold(), self.filtro.currentData()
        found = []
        for app in self.plan_apps["aplicaciones"]:
            original = app["original"]
            group = original.get("clasificacion", {}).get("grupo", "por_revisar")
            if query not in (original["nombre"] + " " + original.get("editor", "")).casefold():
                continue
            if mode == "candidata" and group != "candidata":
                continue
            if mode == "linux" and app["ruta_propuesta"] != "version_linux":
                continue
            if mode == "pendiente" and app["ruta_propuesta"] != "pendiente_investigacion":
                continue
            if mode == "prioritarias" and not app["prioritaria"]:
                continue
            found.append(app)
        self.apps_visibles = sorted(found, key=lambda a: (a["ruta_propuesta"] != "version_linux", a["original"]["nombre"].casefold()))
        self.apps.blockSignals(True)
        try:
            rellenar(self.apps, [(a["original"]["nombre"], a["original"].get("editor", ""),
                                 TIPOS.get(a["original"].get("clasificacion", {}).get("grupo", "por_revisar"), "Por revisar"),
                                 "Linux documentado · por probar" if a["ruta_propuesta"] == "version_linux" else "Por investigar", "")
                                for a in self.apps_visibles])
            for row, app in enumerate(self.apps_visibles):
                item = self.apps.item(row, 4)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked if app["prioritaria"] else Qt.CheckState.Unchecked)
                item.setToolTip("Investigar primero: " + visible(app["original"]["nombre"]))
        finally:
            self.apps.blockSignals(False)
        self.apps.clearSelection()
        self.detalles.clear()

    def cambiar_prioridad(self, item):
        if self.trabajo is not None or item.column() != 4 or item.row() >= len(self.apps_visibles):
            return
        app = self.apps_visibles[item.row()]
        selected = item.checkState() == Qt.CheckState.Checked
        if selected == app["prioritaria"]:
            return
        app["prioritaria"] = selected
        self.prioridades_modificadas = True
        self.actualizar_prioridades()
        self.detalle_app()
        if self.filtro.currentData() == "prioritarias":
            QTimer.singleShot(0, self.filtrar_apps)

    def actualizar_prioridades(self):
        count = sum(a["prioritaria"] for a in self.plan_apps["aplicaciones"]) if self.plan_apps else 0
        suffix = " · Cambios sin guardar" if self.prioridades_modificadas else ""
        self.estado_prioridades.setText(f"Prioritarias: {count}{suffix}. Marcar prioridad no autoriza instalaciones.")

    def permitir_descartar(self):
        if not self.prioridades_modificadas:
            return True
        box = QMessageBox(self)
        box.setWindowTitle("Prioridades sin guardar")
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText("Hay cambios de prioridad sin guardar. Usa Guardar propuestas para conservarlos antes de continuar.")
        leave = box.addButton("Descartar cambios", QMessageBox.ButtonRole.DestructiveRole)
        back = box.addButton("Volver", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(back)
        box.setEscapeButton(back)
        box.exec()
        return box.clickedButton() == leave

    def recuperar_prioridades(self):
        if self.plan_apps is None or self.trabajo is not None:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Recuperar prioridades desde plan.json", str(Path.home()), "Planes (*.json)")
        if not path:
            return

        def ready(saved):
            try:
                result = prioridades.recuperar(self.plan_apps, saved)
            except (ValueError, TypeError, KeyError, RecursionError) as error:
                self.informar("No se recuperaron las prioridades", str(error))
                self.estado.setText("El archivo no contiene prioridades válidas.")
                return
            self.prioridades_modificadas |= bool(result["agregadas"])
            self.filtrar_apps()
            self.actualizar_prioridades()
            self.estado.setText(
                f"Prioridades añadidas: {result['agregadas']} · Sin coincidencia exacta: {result['sin_coincidencia']}. "
                "Se conservaron las prioridades actuales; las propuestas proceden del catálogo actual.")

        self.iniciar(lambda: planificador.cargar_json(path), ready, "Leyendo las prioridades guardadas…")

    def detalle_app(self):
        rows = self.apps.selectionModel().selectedRows()
        if not rows or rows[0].row() >= len(self.apps_visibles):
            return
        app = self.apps_visibles[rows[0].row()]
        original = app["original"]
        lines = [original["nombre"], "Versión registrada: " + original.get("version", ""),
                 "Prioridad: " + ("sí" if app["prioritaria"] else "no"),
                 "", app["pendiente"], "", "Compatibilidad y ajustes todavía sin probar.",
                 "Disponibilidad Linux: " + ("documentada" if app["coincidencia_catalogo"] else "pendiente de investigación")]
        if app.get("fuente_revisada"):
            lines.append("Referencia revisada: " + app["fuente_revisada"])
        for source in app["fuentes"]:
            lines.append("Referencia: " + str(source))
        lines.append("Registros del inventario: " + ", ".join(map(str, app["entradas_origen"])))
        self.detalles.setPlainText("\n".join(visible(line) for line in lines))

    def guardar_apps(self):
        if self.plan_apps is None or self.trabajo is not None:
            return
        parent = QFileDialog.getExistingDirectory(self, "Elige dónde guardar las propuestas", str(Path.home()))
        if not parent:
            return
        dest = Path(parent) / ("vespera-propuestas-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
        snapshot = copy.deepcopy(self.plan_apps)

        def operation():
            planificador.guardar(snapshot, dest)
            return dest

        def ready(result):
            self.prioridades_modificadas = False
            self.actualizar_prioridades()
            self.estado.setText("Propuestas y prioridades guardadas en: " + visible(result))

        self.iniciar(operation, ready, "Guardando propuestas y prioridades…")

    def elegir_origen(self):
        path = QFileDialog.getExistingDirectory(self, "Carpeta de origen", self.origen.text() or str(Path.home()))
        if path:
            self.origen.setText(path)

    def elegir_padre(self):
        path = QFileDialog.getExistingDirectory(self, "Guardar la copia dentro de…", self.padre.text() or str(Path.home()))
        if path:
            self.padre.setText(path)

    def invalidar_plan(self, *_):
        self.plan_copia = None
        self.archivos.setRowCount(0)
        self.resumen_copia.setText("Analiza estas rutas para preparar un plan nuevo.")
        self.actualizar_controles()

    def rutas_copia(self):
        if not self.origen.text().strip() or not self.padre.text().strip():
            raise ValueError("Elige el origen y una carpeta existente donde guardar la copia.")
        name = self.nombre.text()
        if not name.strip() or name in (".", "..") or "/" in name or "\\" in name or "\x00" in name:
            raise ValueError("Escribe un nombre de carpeta nuevo, sin barras ni '..'.")
        return transferir.absoluta(self.origen.text()), transferir.absoluta(self.padre.text()) / name

    def analizar_copia(self):
        if self.trabajo is not None:
            return
        self.invalidar_plan()
        try:
            source, dest = self.rutas_copia()
        except (ValueError, OSError) as error:
            self.informar("Revisa las carpetas", str(error))
            return
        self.iniciar(lambda: transferir.crear_plan(source, dest), self.mostrar_copia,
                     "Analizando la carpeta y leyendo sus archivos. Puede tardar; todavía no se está copiando.")

    def mostrar_copia(self, plan):
        self.plan_copia = plan
        files = plan["contenido"]["archivos"]
        enough = plan["libres_al_planificar"] >= plan["bytes"] + plan["margen_bytes"]
        self.resumen_copia.setText(multilinea(
            f"Origen: {plan['origen']}\nArchivos de destino: {plan['destino']}/archivos\n"
            f"{len(files)} archivos · {len(plan['contenido']['carpetas'])} subcarpetas · {cantidad(plan['bytes'])}\n"
            f"Espacio libre: {cantidad(plan['libres_al_planificar'])}. "
            + ("Se copiará toda la lista y las carpetas vacías." if enough else "Espacio insuficiente; copia bloqueada.")))
        rellenar(self.archivos, [(f["ruta"], cantidad(f["estado"]["bytes"])) for f in files])
        self.estado.setText("Plan listo para revisar. Aún no se ha copiado nada.")

    def guardar_copia(self):
        if self.plan_copia is None or self.trabajo is not None:
            return
        name = "vespera-plan-copia-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".json"
        path, _ = QFileDialog.getSaveFileName(self, "Guardar plan fuera del origen y destino", str(Path.home() / name), "JSON (*.json)")
        if not path:
            return
        snapshot = copy.deepcopy(self.plan_copia)

        def operation():
            output = transferir.absoluta(path)
            if any(transferir.dentro(output, Path(snapshot[k])) for k in ("origen", "destino")):
                raise ValueError("Guarda el plan fuera de la carpeta de origen y del destino.")
            transferir.escribir_json_nuevo(output, snapshot)
            return output

        self.iniciar(operation, lambda result: self.estado.setText("Plan guardado en: " + visible(result)), "Guardando plan…")

    def pedir_confirmacion(self, plan):
        box = QMessageBox(self)
        box.setWindowTitle("Revisar la copia")
        box.setIcon(QMessageBox.Icon.Question)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(multilinea(
            f"Copiar {len(plan['contenido']['archivos'])} archivos ({cantidad(plan['bytes'])}).\n\n"
            f"Desde:\n{plan['origen']}\n\nHacia:\n{plan['destino']}/archivos\n\n"
            "Los originales se conservan. Si el origen cambió, tendrás que analizarlo de nuevo."))
        accept = box.addButton("Copiar y verificar", QMessageBox.ButtonRole.AcceptRole)
        cancel = box.addButton("Volver", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
        box.exec()
        return box.clickedButton() == accept

    def confirmar_copia(self):
        if self.plan_copia is None or self.trabajo is not None or not self.ejecutar.isEnabled():
            return
        snapshot = copy.deepcopy(self.plan_copia)
        if not self.pedir_confirmacion(snapshot):
            return
        # Consumir el plan impide repetir una copia o usarlo tras un fallo parcial.
        self.plan_copia = None
        self.resumen_copia.setText("Comprobando el origen, copiando y verificando el contenido…")

        def failed(error):
            self.resumen_copia.setText("La copia no se completó. Los originales se conservan.")
            self.informar("Copia no completada", error + "\n\nSi se creó el destino, puede contener una copia parcial. "
                          "Consulta resultado.json dentro de él. No se ha borrado nada; elige un destino nuevo para reintentar.")

        self.iniciar(lambda: transferir.copiar(snapshot), self.copia_completa,
                     "Copiando y verificando. Deja la aplicación abierta hasta terminar.", failed)

    def copia_completa(self, report):
        self.resumen_copia.setText(multilinea(
            f"COPIA VERIFICADA · {report['archivos_verificados']} archivos · {cantidad(report['bytes'])}\n"
            f"Destino: {report['destino']}\nInforme: {Path(report['destino']).parent / 'resultado.json'}"))
        self.estado.setText("La copia terminó y se verificó su contenido. Los originales se conservan.")

    def closeEvent(self, event):
        if self.trabajo is not None:
            self.estado.setText("Hay una operación en curso. Espera a que termine para cerrar la ventana.")
            event.ignore()
        elif self.permitir_descartar():
            event.accept()
        else:
            event.ignore()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Véspera Migración · interfaz gráfica para Linux")
    parser.add_argument("--demo", action="store_true", help="Abrir propuestas ficticias; no copia archivos.")
    args = parser.parse_args(argv)
    if sys.platform != "linux":
        parser.error("Esta interfaz se ejecuta en Linux. Usa el colector PowerShell para inventariar Windows.")
    if os.geteuid() == 0:
        parser.error("Abre la interfaz con tu usuario normal, sin sudo.")
    app = QApplication([sys.argv[0]])
    app.setApplicationName("Véspera Migración")
    window = Ventana()
    window.show()
    if args.demo:
        window.cargar_ejemplo()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
