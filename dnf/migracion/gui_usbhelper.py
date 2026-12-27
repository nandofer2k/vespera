"""Panel opcional de región de USB Helper; no inicia ni instala aplicaciones."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget,
)

import usbhelper


class PanelUSBHelper(QWidget):
    def __init__(self, ventana):
        super().__init__(ventana)
        self.ventana = ventana
        self.plan = None
        layout = QVBoxLayout(self)
        texto = QLabel('USB Helper · Importar región (experimental)\n'
                       'Prueba primero en una copia de la botella. Solo se importa Region; '
                       'la configuración inicial debe haber guardado ya una región.\n'
                       'No se importan los filtros KOR/JPN/EUR/USA, rutas ni enlaces. '
                       'La prueba realizada cubre el arranque hasta la pantalla del enlace.')
        texto.setWordWrap(True)
        texto.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(texto)
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        layout.addLayout(form)
        self.json = QLineEdit()
        self.json.setReadOnly(True)
        self.json.setAccessibleName('JSON de preferencias exportado de Windows')
        row = QHBoxLayout()
        row.addWidget(self.json)
        boton = QPushButton('Abrir JSON…')
        boton.clicked.connect(self.elegir_json)
        row.addWidget(boton)
        form.addRow('Preferencias', row)
        self.botella = QLineEdit()
        self.botella.setReadOnly(True)
        self.botella.setAccessibleName('Carpeta de la botella de destino')
        row = QHBoxLayout()
        row.addWidget(self.botella)
        boton = QPushButton('Elegir botella…')
        boton.clicked.connect(self.elegir_botella)
        row.addWidget(boton)
        form.addRow('Botella de destino', row)
        self.configs = QComboBox()
        self.configs.setMinimumContentsLength(35)
        self.configs.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.configs.setAccessibleName('Configuración de USB Helper que se modificará')
        form.addRow('Configuración', self.configs)
        self.configs.currentIndexChanged.connect(self.invalidar)
        self.json.textChanged.connect(self.invalidar)
        self.botella.textChanged.connect(self.invalidar)
        self.revisar = QPushButton('Ver cambio propuesto')
        self.revisar.clicked.connect(self.analizar)
        layout.addWidget(self.revisar)
        self.detalle = QPlainTextEdit()
        self.detalle.setReadOnly(True)
        self.detalle.setAccessibleName('Vista previa y resultado de importación de región')
        self.detalle.setPlaceholderText('Elige un JSON, una botella y una configuración.')
        layout.addWidget(self.detalle, 1)
        self.cerrado = QCheckBox('He cerrado USB Helper en esta botella')
        self.cerrado.toggled.connect(self.actualizar)
        layout.addWidget(self.cerrado)
        self.guardar = QPushButton('Revisar y aplicar con respaldo…')
        self.guardar.clicked.connect(self.confirmar)
        layout.addWidget(self.guardar)
        self.actualizar()

    def actualizar(self, *_):
        self.guardar.setEnabled(bool(self.plan and self.plan.cambia and self.cerrado.isChecked()))
        self.revisar.setEnabled(bool(self.json.text() and self.configs.currentData()))

    def invalidar(self, *_):
        self.plan = None
        self.cerrado.setChecked(False)
        self.detalle.clear()
        seleccionado = self.configs.currentData()
        self.configs.setToolTip(seleccionado or 'Elige el archivo de configuración de destino.')
        if seleccionado:
            self.detalle.setPlainText('Configuración seleccionada:\n' + seleccionado +
                                      '\n\nPulsa «Ver cambio propuesto» para comparar las regiones.')
        self.actualizar()

    def elegir_json(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Preferencias de USB Helper', str(Path.home()), 'JSON (*.json)')
        if path:
            self.json.setText(path)

    def elegir_botella(self):
        path = QFileDialog.getExistingDirectory(self, 'Elige la carpeta de la copia de la botella',
                                                str(usbhelper.ruta_botellas()))
        if path:
            self.cargar_botella(path)

    def cargar_botella(self, path):
        if self.ventana.trabajo is not None:
            return
        self.invalidar()
        self.botella.setText(str(path))
        self.configs.clear()
        self.configs.addItem('Selecciona una configuración…', None)

        def listo(paths):
            for p in paths:
                relativa = p.relative_to(Path(path))
                usuario = relativa.parts[2]
                self.configs.addItem(f'user.config · {usuario} · {p.parent.parent.name}', str(p))
                self.configs.setItemData(self.configs.count() - 1, str(p), Qt.ItemDataRole.ToolTipRole)
            self.detalle.setPlainText(f'Configuraciones encontradas: {len(paths)}. '
                                     'Selecciona explícitamente el destino.' if paths else
                                     'No se encontró user.config. Abre USB Helper y guarda una región primero.')
            self.ventana.estado.setText(
                'Búsqueda terminada. Elige una configuración y pulsa «Ver cambio propuesto».' if paths else
                'Búsqueda terminada. No se encontraron configuraciones de USB Helper.')
            self.actualizar()

        self.ventana.iniciar(lambda: usbhelper.candidatos(path), listo, 'Buscando configuraciones en la botella elegida…')

    def analizar(self):
        if self.ventana.trabajo is not None or not self.configs.currentData():
            return
        botella, config, json = self.botella.text(), self.configs.currentData(), self.json.text()
        self.invalidar()
        self.ventana.iniciar(lambda: usbhelper.preparar(botella, config, json), self.mostrar,
                             'Leyendo la región actual y la exportada…')

    def mostrar(self, plan):
        self.plan = plan
        self.detalle.setPlainText(
            f'Botella: {plan.botella.name}\nDestino: {plan.config}\n\n'
            f'Region: {plan.antes} → {plan.despues}\n\n' +
            ('Se guardará un respaldo exacto junto a user.config antes de aplicar.\n'
             'El respaldo contiene la configuración completa; consérvalo en privado.' if plan.cambia else
             'La región ya coincide. No se escribirá ni se creará un respaldo.'))
        self.ventana.estado.setText('Vista previa lista. No se ha modificado ningún archivo.')
        self.actualizar()

    def pedir_confirmacion(self, plan):
        box = QMessageBox(self)
        box.setWindowTitle('Aplicar región a la botella elegida')
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(f'Botella: {plan.botella.name}\n\n{plan.config}\n\n'
                    f'Region: {plan.antes} → {plan.despues}\n'
                    'Se guardará un respaldo del archivo original. USB Helper debe estar cerrado.')
        aplicar = box.addButton('Crear respaldo y aplicar', QMessageBox.ButtonRole.AcceptRole)
        volver = box.addButton('Volver', QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(volver)
        box.setEscapeButton(volver)
        box.exec()
        return box.clickedButton() == aplicar

    def confirmar(self):
        if self.ventana.trabajo is not None or not self.guardar.isEnabled() or self.plan is None:
            return
        plan = self.plan
        if not self.pedir_confirmacion(plan):
            return
        self.invalidar()

        def listo(resultado):
            self.detalle.setPlainText(resultado['registro'] + '\n\n'
                'Abre USB Helper mediante el acceso que apunta a esta botella y comprueba el arranque. '
                'La actualización del archivo no verifica el funcionamiento completo de la aplicación.')
            self.ventana.estado.setText('Región actualizada y archivo comprobado. Falta comprobar el arranque.')

        def fallo(error):
            self.detalle.setPlainText(error)
            self.ventana.informar('No se completó la importación', error)

        self.ventana.iniciar(lambda: usbhelper.aplicar(plan), listo,
                             'Creando respaldo y aplicando la región…', fallo)
