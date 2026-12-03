"""Interfaz gráfica para cargar, revisar datasets y seleccionar variables."""

import logging
import sys
from string import Template
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
import pandas as pd
from PySide6.QtCore import (
    QAbstractTableModel,
    QEasingCurve,
    QEvent,
    QItemSelectionModel,
    QModelIndex,
    QObject,
    QPoint,
    QPropertyAnimation,
    Qt,
    QThread,
    QSettings,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import QAction, QColor, QGuiApplication, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QTableView,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from winamax.data_loader import DataLoaderError, load_data
from winamax.modelo_logica import ModeloInfo, entrenar_modelo_lineal
from winamax.persistencia import EXTENSION, asegurar_extension, guardar_modelo, cargar_modelo
from winamax.separacion_logica import realizar_separacion_datos
from winamax.selector_logic import validar_seleccion_columnas

# Importación de funciones de detección y preprocesamiento de nulos
from winamax.utilidades import (
    detectar_nulos,
    preprocesar_eliminar_filas,
    preprocesar_media,
    preprocesar_mediana,
    preprocesar_constante,
)

logger = logging.getLogger(__name__)

FILTRO_ARCHIVOS = "Datasets (*.csv *.xlsx *.xls *.sqlite *.db)"
EXTENSIONES_DATASET = {".csv", ".xlsx", ".xls", ".sqlite", ".db"}
TEXTO_SUBTITULO = "Pipeline de Machine Learning · Regresión lineal"

TEXTO_INICIO = (
    "Para empezar, cargue un dataset para crear un modelo "
    "o cargue un modelo guardado."
)


class ModeloTabla(QAbstractTableModel):
  """Adapta un DataFrame de pandas para mostrarlo en un QTableView.

  Técnica para datasets grandes: scroll virtual. QTableView + un modelo
  propio solo pide (data()) las celdas visibles en cada momento, por lo que
  no se crean widgets ni items para las decenas de miles de filas.
  """

  def __init__(self, datos: pd.DataFrame):
    super().__init__()
    self._datos = datos

  def rowCount(self, parent=QModelIndex()):
    return len(self._datos)

  def columnCount(self, parent=QModelIndex()):
    return len(self._datos.columns)

  def data(self, index, role=Qt.DisplayRole):
    if role != Qt.DisplayRole or not index.isValid():
      return None
    valor = self._datos.iat[index.row(), index.column()]
    return "NaN" if pd.isna(valor) else str(valor)

  def headerData(self, section, orientation, role=Qt.DisplayRole):
    if role != Qt.DisplayRole:
      return None
    if orientation == Qt.Horizontal:
      return str(self._datos.columns[section])
    return str(section + 1)


class TrabajadorCarga(QObject):
  """Carga un dataset en un hilo secundario para no bloquear la ventana."""

  terminado = Signal(object)  # DataFrame cargado
  fallido = Signal(str)       # mensaje apto para el usuario

  def __init__(self, ruta: Path):
    super().__init__()
    self._ruta = ruta

  def ejecutar(self):
    try:
      datos = load_data(self._ruta)
    except DataLoaderError as e:
      logger.warning("Error al cargar %s: %s", self._ruta, e)
      self.fallido.emit(str(e))
    except Exception:
      logger.exception("Error inesperado al cargar %s", self._ruta)
      self.fallido.emit("No se pudo leer el archivo.")
    else:
      self.terminado.emit(datos)


# ----------------------------------------------------------------------
# Temas visuales (claro y oscuro)
# ----------------------------------------------------------------------
TEMAS = {
    "claro": {
        "fondo": "#eef2f7", "tarjeta": "#ffffff", "borde": "#dbe3ee",
        "texto": "#1e293b", "texto_suave": "#64748b", "texto_off": "#94a3b8",
        "primario": "#4f46e5", "primario_hover": "#4338ca", "primario_press": "#3730a3",
        "acento_fondo": "#eef2ff", "acento_borde": "#c7d2fe", "acento_texto": "#3730a3",
        "input_fondo": "#ffffff", "input_borde": "#cbd5e1",
        "boton_off_fondo": "#cbd5e1", "boton_off_texto": "#64748b",
        "tabla_alterna": "#f8fafc", "rejilla": "#e2e8f0", "cabecera_tabla": "#f1f5f9",
        "seleccion_fondo": "#e0e7ff", "seleccion_texto": "#1e1b4b",
        "cabecera_ini": "#4f46e5", "cabecera_fin": "#7c3aed",
        "barra_fondo": "#1e293b", "barra_texto": "#e2e8f0",
        "resultado": "#4338ca",
        "graf_figura": "#ffffff", "graf_ejes": "#ffffff", "graf_texto": "#334155",
        "graf_rejilla": "#cbd5e1",
    },
    "oscuro": {
        "fondo": "#0f172a", "tarjeta": "#1e293b", "borde": "#334155",
        "texto": "#e2e8f0", "texto_suave": "#94a3b8", "texto_off": "#64748b",
        "primario": "#2563eb", "primario_hover": "#3b82f6", "primario_press": "#1d4ed8",
        "acento_fondo": "#0c1e3a", "acento_borde": "#1e40af", "acento_texto": "#bfdbfe",
        "input_fondo": "#0f172a", "input_borde": "#475569",
        "boton_off_fondo": "#334155", "boton_off_texto": "#64748b",
        "tabla_alterna": "#172033", "rejilla": "#334155", "cabecera_tabla": "#273449",
        "seleccion_fondo": "#1e3a8a", "seleccion_texto": "#dbeafe",
        "cabecera_ini": "#0f2b5b", "cabecera_fin": "#1e40af",
        "barra_fondo": "#020617", "barra_texto": "#cbd5e1",
        "resultado": "#93c5fd",
        "graf_figura": "#1e293b", "graf_ejes": "#0f172a", "graf_texto": "#cbd5e1",
        "graf_rejilla": "#475569",
    },
}

PLANTILLA_ESTILO = Template("""
  QMainWindow, QScrollArea, QWidget {
    background-color: $fondo;
    color: $texto;
    font-family: "Segoe UI", sans-serif;
    font-size: 10pt;
  }
  QScrollArea { border: none; }
  QFrame#cabecera {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 $cabecera_ini, stop:1 $cabecera_fin);
    border-radius: 12px;
  }
  QLabel#tituloApp { background: transparent; color: #ffffff; font-size: 18pt; font-weight: 800; }
  QLabel#subtituloApp { background: transparent; color: #e0e7ff; font-size: 9.5pt; }
  QToolButton#botonAjustes {
    background-color: rgba(255, 255, 255, 0.16);
    color: #ffffff;
    border: 1px solid rgba(255, 255, 255, 0.35);
    border-radius: 18px;
    font-size: 15pt;
    min-width: 36px; min-height: 36px;
  }
  QToolButton#botonAjustes:hover { background-color: rgba(255, 255, 255, 0.28); }
  QToolButton#botonAjustes::menu-indicator { image: none; width: 0px; }
  QMenu {
    background-color: $tarjeta; color: $texto;
    border: 1px solid $borde; border-radius: 8px; padding: 6px;
  }
  QMenu::item { padding: 7px 22px 7px 26px; border-radius: 5px; }
  QMenu::item:selected { background-color: $seleccion_fondo; color: $seleccion_texto; }
  QGroupBox {
    background-color: $tarjeta;
    border: 1px solid $borde;
    border-radius: 12px;
    margin-top: 16px;
    padding: 18px 14px 14px;
    font-weight: 600;
  }
  QGroupBox::title {
    subcontrol-origin: margin;
    left: 14px;
    padding: 3px 12px;
    background-color: $primario;
    color: #ffffff;
    border-radius: 9px;
  }
  QGroupBox:disabled { color: $texto_off; }
  QGroupBox::title:disabled { background-color: $boton_off_fondo; color: $boton_off_texto; }
  QPushButton {
    background-color: $primario;
    color: #ffffff;
    border: none;
    border-radius: 8px;
    padding: 8px 16px;
    min-height: 18px;
    font-weight: 600;
  }
  QPushButton:hover { background-color: $primario_hover; }
  QPushButton:pressed { background-color: $primario_press; }
  QPushButton:disabled { background-color: $boton_off_fondo; color: $boton_off_texto; }
  QLineEdit, QComboBox, QListWidget, QTableView, QTextEdit {
    background-color: $input_fondo;
    color: $texto;
    border: 1px solid $input_borde;
    border-radius: 8px;
    padding: 6px;
    selection-background-color: $seleccion_fondo;
    selection-color: $seleccion_texto;
  }
  QLineEdit:disabled, QComboBox:disabled, QListWidget:disabled, QTextEdit:disabled {
    color: $texto_off;
  }
  QLineEdit:focus, QComboBox:focus, QListWidget:focus, QTableView:focus, QTextEdit:focus {
    border: 2px solid $primario;
  }
  QComboBox QAbstractItemView {
    background-color: $tarjeta; color: $texto;
    selection-background-color: $primario; selection-color: #ffffff;
    border: 1px solid $borde;
  }
  QListWidget::item { padding: 3px 4px; }
  QListWidget::item:selected, QListWidget::item:selected:!active {
    background-color: $primario;
    color: #ffffff;
    border-radius: 4px;
  }
  QTableView {
    gridline-color: $rejilla;
    alternate-background-color: $tabla_alterna;
  }
  QTableCornerButton::section { background-color: $cabecera_tabla; border: none; }
  QHeaderView::section {
    background-color: $cabecera_tabla;
    color: $texto;
    border: none;
    border-right: 1px solid $borde;
    border-bottom: 1px solid $borde;
    padding: 7px;
    font-weight: 600;
  }
  QFrame#panelMetricas {
    background-color: $tabla_alterna;
    border: 1px solid $borde;
    border-radius: 10px;
  }
  QFrame#panelFormula {
    background-color: $acento_fondo;
    border: 1px solid $acento_borde;
    border-radius: 10px;
  }
  QToolButton#botonCopiar {
    background-color: transparent; color: $primario;
    border: 1px solid $acento_borde; border-radius: 6px;
    padding: 2px 10px; font-size: 8.5pt; font-weight: 600;
  }
  QToolButton#botonCopiar:hover { background-color: $seleccion_fondo; }
  QToolButton#botonCopiar:disabled { color: $texto_off; border-color: $borde; }
  QLabel#lblSubtituloFormula {
    background: transparent; color: $primario; font-size: 9pt; font-weight: 600;
  }
  QLabel#lblFormula {
    background: transparent; color: $acento_texto; font-size: 13pt; font-weight: 700;
  }
  QLabel#lblRuta { color: $texto_suave; }
  QToolTip {
    background-color: $tarjeta; color: $texto;
    border: 1px solid $borde; border-radius: 6px; padding: 6px;
  }
  QLabel#lblResumenDatos { color: $texto_suave; font-size: 9pt; padding-top: 4px; }
  QLabel#lblHistorial { color: $texto_suave; font-size: 9pt; }
  QLineEdit[invalido="true"] { border: 2px solid #ef4444; }
  QLabel#lblInfoNulos { margin-top: 6px; color: $texto; }
  QLabel#lblResultadoPrediccion {
    font-size: 22px; font-weight: bold; color: $resultado; padding: 12px;
    background: transparent;
  }
  QRadioButton { spacing: 8px; padding: 3px 0; background: transparent; }
  QRadioButton::indicator {
    width: 14px; height: 14px; border-radius: 8px;
    border: 2px solid $input_borde; background-color: $input_fondo;
  }
  QRadioButton::indicator:checked { border: 2px solid $primario; background-color: $primario; }
  QRadioButton:disabled { color: $texto_off; }
  QScrollBar:vertical { background: transparent; width: 12px; margin: 2px; }
  QScrollBar:horizontal { background: transparent; height: 12px; margin: 2px; }
  QScrollBar::handle:vertical, QScrollBar::handle:horizontal {
    background: $input_borde; border-radius: 4px; min-height: 30px; min-width: 30px;
  }
  QScrollBar::handle:hover { background: $texto_suave; }
  QScrollBar::add-line, QScrollBar::sub-line { width: 0px; height: 0px; }
  QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
  QStatusBar { background-color: $barra_fondo; color: $barra_texto; }
  QStatusBar QLabel { background: transparent; color: $barra_texto; padding: 2px 6px; }
  QProgressBar {
    border: 1px solid $input_borde; border-radius: 4px;
    background-color: $input_fondo; max-height: 14px;
  }
  QProgressBar::chunk { background-color: $primario; border-radius: 3px; }
  QGroupBox[completado="true"]::title { background-color: #16a34a; color: #ffffff; }
  QLabel[nivel="bueno"] { color: #16a34a; font-weight: 700; }
  QLabel[nivel="medio"] { color: #d97706; font-weight: 700; }
  QLabel[nivel="malo"] { color: #dc2626; font-weight: 700; }
  QLabel#lblInterpretacion { color: $texto_suave; font-size: 9pt; background: transparent; }
  QMessageBox { background-color: $tarjeta; }
  QMessageBox QLabel { background: transparent; color: $texto; }
""")


class VentanaPrincipal(QMainWindow):

  def __init__(self):
    super().__init__()
    self.setWindowTitle("WINAMAX - Pipeline de Machine Learning")

    # Tamaño inicial adaptado a la pantalla (válido para 1366x768).
    pantalla = QGuiApplication.primaryScreen().availableGeometry()
    self.resize(min(1000, pantalla.width()), min(720, pantalla.height()))
    self.setMinimumSize(640, 480)


    # Estado del pipeline
    self.datos: pd.DataFrame | None = None
    self.ruta_actual: Path | None = None
    self.nombre_dataset: str | None = None
    self.modelo_tabla: ModeloTabla | None = None
    self._sincronizando_columnas: bool = False
    self._columnas_marcadas: set[int] = set()
    self.features_seleccionadas: list[str] = []
    self.target_seleccionado: str | None = None
    self.train_df: pd.DataFrame | None = None
    self.test_df: pd.DataFrame | None = None

    # Datos preprocesados y modelo
    self.train_processed: pd.DataFrame | None = None
    self.test_processed: pd.DataFrame | None = None
    self.modelo_info: ModeloInfo | None = None
    self.modelo_origen: str | None = None   # "creado" | "cargado"
    self.cambios_sin_guardar: bool = False

    # Carga en segundo plano
    self._hilo: QThread | None = None
    self._trabajador: TrabajadorCarga | None = None
    self._ruta_en_carga: Path | None = None
    self._estados_previos: dict[QWidget, bool] = {}

    area_desplazable = QScrollArea()
    area_desplazable.setWidgetResizable(True)
    contenido = QWidget()
    area_desplazable.setWidget(contenido)
    self.setCentralWidget(area_desplazable)
    self.area_desplazable = area_desplazable
    self._contenido = contenido
    layout_principal = QVBoxLayout(contenido)
    layout_principal.setContentsMargins(18, 18, 18, 18)
    layout_principal.setSpacing(12)

    # --- Cabecera con ajustes (modo oscuro) ---
    self._ajustes = QSettings("WINAMAX", "WINAMAX")
    self.setAcceptDrops(True)
    self._tema_actual = "oscuro" if self._ajustes.value("tema", "claro") == "oscuro" else "claro"

    cabecera = QFrame()
    cabecera.setObjectName("cabecera")
    layout_cabecera = QHBoxLayout(cabecera)
    layout_cabecera.setContentsMargins(20, 14, 14, 14)
    textos_cabecera = QVBoxLayout()
    textos_cabecera.setSpacing(0)
    self.lbl_titulo_app = QLabel("WINAMAX")
    self.lbl_titulo_app.setObjectName("tituloApp")
    self.lbl_subtitulo_app = QLabel(TEXTO_SUBTITULO)
    self.lbl_subtitulo_app.setObjectName("subtituloApp")
    textos_cabecera.addWidget(self.lbl_titulo_app)
    textos_cabecera.addWidget(self.lbl_subtitulo_app)
    layout_cabecera.addLayout(textos_cabecera)
    layout_cabecera.addStretch(1)

    self.btn_ajustes = QToolButton()
    self.btn_ajustes.setObjectName("botonAjustes")
    self.btn_ajustes.setText("⚙")
    self.btn_ajustes.setToolTip("Ajustes")
    self.btn_ajustes.setPopupMode(QToolButton.InstantPopup)
    menu_ajustes = QMenu(self.btn_ajustes)
    self.accion_modo_oscuro = QAction("Modo oscuro", self)
    self.accion_modo_oscuro.setCheckable(True)
    self.accion_modo_oscuro.setChecked(self._tema_actual == "oscuro")
    self.accion_modo_oscuro.toggled.connect(self._cambiar_modo_oscuro)
    menu_ajustes.addAction(self.accion_modo_oscuro)

    menu_ajustes.addSeparator()
    self.accion_intro = QAction("Mostrar intro al iniciar", self)
    self.accion_intro.setCheckable(True)
    self.accion_intro.setChecked(self._ajustes.value("intro", True, type=bool))
    self.accion_intro.toggled.connect(lambda activo: self._ajustes.setValue("intro", activo))
    menu_ajustes.addAction(self.accion_intro)

    accion_ayuda = QAction("Ayuda y atajos", self)
    accion_ayuda.setShortcut(QKeySequence("F1"))
    accion_ayuda.triggered.connect(self._mostrar_ayuda)
    menu_ajustes.addAction(accion_ayuda)
    self.addAction(accion_ayuda)  # F1 funciona aunque el menú esté cerrado

    self.btn_ajustes.setMenu(menu_ajustes)
    layout_cabecera.addWidget(self.btn_ajustes, alignment=Qt.AlignVCenter)
    layout_principal.addWidget(cabecera)

    # --- 1. Selección de archivo y Carga de Modelo ---
    grupo_archivo = self.grupo_archivo = QGroupBox("1. Cargar datos (o cargar un modelo guardado)")
    layout_archivo = QHBoxLayout(grupo_archivo)

    self.btn_cargar = QPushButton("Cargar dataset")
    self.btn_cargar.setMinimumHeight(36)
    self.btn_cargar.setMaximumWidth(160)
    self.btn_cargar.clicked.connect(self.seleccionar_archivo)
    self.btn_cargar.setShortcut(QKeySequence("Ctrl+O"))
    self.btn_cargar.setToolTip(
        "Abrir un dataset CSV, Excel o SQLite (Ctrl+O).\n"
        "También puede arrastrar el archivo a la ventana."
    )
    layout_archivo.addWidget(self.btn_cargar)

    self.btn_cargar_modelo = QPushButton("Cargar modelo")
    self.btn_cargar_modelo.setMinimumHeight(36)
    self.btn_cargar_modelo.setMaximumWidth(160)
    self.btn_cargar_modelo.clicked.connect(self.dialogo_cargar_modelo)
    self.btn_cargar_modelo.setShortcut(QKeySequence("Ctrl+M"))
    self.btn_cargar_modelo.setToolTip("Abrir un modelo guardado (.joblib) (Ctrl+M)")
    layout_archivo.addWidget(self.btn_cargar_modelo)

    self.lbl_ruta = QLabel(TEXTO_INICIO)
    self.lbl_ruta.setObjectName("lblRuta")
    self.lbl_ruta.setWordWrap(True)
    self.lbl_ruta.setTextInteractionFlags(Qt.TextSelectableByMouse)
    layout_archivo.addWidget(self.lbl_ruta, stretch=1)

    layout_principal.addWidget(grupo_archivo)

    # --- Tabla de datos ---
    self.grupo_tabla = QGroupBox("Datos")
    layout_tabla = QVBoxLayout(self.grupo_tabla)

    self.tabla = QTableView()
    self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
    self.tabla.setSelectionBehavior(QAbstractItemView.SelectColumns)
    self.tabla.setSelectionMode(QAbstractItemView.MultiSelection)
    self.tabla.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
    self.tabla.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
    self.tabla.setAlternatingRowColors(True)
    self.tabla.setMinimumHeight(190)
    # Filas de alto fijo y muestreo reducido para ajustar columnas:
    # evita calcular el tamaño de decenas de miles de filas.
    self.tabla.verticalHeader().setSectionResizeMode(QHeaderView.Fixed)
    self.tabla.verticalHeader().setDefaultSectionSize(26)
    self.tabla.horizontalHeader().setResizeContentsPrecision(200)
    self.tabla.horizontalHeader().setSectionsClickable(True)
    self.tabla.viewport().installEventFilter(self)
    self.tabla.horizontalHeader().viewport().installEventFilter(self)
    layout_tabla.addWidget(self.tabla)

    self.lbl_resumen_datos = QLabel("")
    self.lbl_resumen_datos.setObjectName("lblResumenDatos")
    self.lbl_resumen_datos.setWordWrap(True)
    layout_tabla.addWidget(self.lbl_resumen_datos)

    layout_principal.addWidget(self.grupo_tabla, stretch=1)

    # --- 2. Selección de Variables ---
    self.grupo_variables = QGroupBox("2. Seleccionar columnas")
    self.grupo_variables.setEnabled(False)
    layout_grupo_vars = QVBoxLayout(self.grupo_variables)

    layout_dos_columnas = QHBoxLayout()

    # Columna Izquierda: Entradas (Features)
    layout_entradas = QVBoxLayout()
    layout_entradas.addWidget(QLabel("Entradas:"))
    self.list_features = QListWidget()
    self.list_features.setSelectionMode(QListWidget.MultiSelection)
    self.list_features.setMinimumHeight(110)
    self.list_features.itemSelectionChanged.connect(self._on_entradas_cambiadas)
    layout_entradas.addWidget(self.list_features)
    layout_dos_columnas.addLayout(layout_entradas, stretch=2)

    # Columna Derecha: Salida (Target) y Botón Aceptar
    layout_derecha = QVBoxLayout()
    layout_derecha.addWidget(QLabel("Salida:"))
    self.combo_target = QComboBox()
    self.combo_target.setMinimumHeight(34)
    layout_derecha.addWidget(self.combo_target)

    layout_derecha.addStretch(1)

    self.btn_confirmar_vars = QPushButton("Aceptar")
    self.btn_confirmar_vars.setMinimumHeight(36)
    self.btn_confirmar_vars.setMaximumWidth(180)
    self.btn_confirmar_vars.clicked.connect(self.confirmar_variables)
    layout_derecha.addWidget(self.btn_confirmar_vars, alignment=Qt.AlignLeft)

    layout_dos_columnas.addLayout(layout_derecha, stretch=1)
    layout_grupo_vars.addLayout(layout_dos_columnas)

    layout_principal.addWidget(self.grupo_variables)

    # --- 3. Separación de Datos (Train / Test) ---
    self.grupo_split = QGroupBox("3. Separar datos (Train / Test)")
    self.grupo_split.setEnabled(False)
    layout_split = QVBoxLayout(self.grupo_split)

    layout_params = QHBoxLayout()
    layout_params.addWidget(QLabel("% Test (1-99):"))
    self.input_test_pct = QLineEdit("20.0")
    self.input_test_pct.setMaximumWidth(100)
    layout_params.addWidget(self.input_test_pct)

    layout_params.addWidget(QLabel("Semilla (Seed):"))
    self.input_seed = QLineEdit("42")
    self.input_seed.setMaximumWidth(100)
    layout_params.addWidget(self.input_seed)
    layout_params.addStretch(1)

    layout_split.addLayout(layout_params)

    self.btn_separar = QPushButton("Separar datos")
    self.btn_separar.setMinimumHeight(32)
    self.btn_separar.setMaximumWidth(200)
    self.btn_separar.clicked.connect(self.ejecutar_separacion)
    layout_split.addWidget(self.btn_separar, alignment=Qt.AlignLeft)

    self.lbl_info_nulos = QLabel("Realice la separación de datos para ver el resumen y detectar valores inexistentes.")
    self.lbl_info_nulos.setWordWrap(True)
    self.lbl_info_nulos.setObjectName("lblInfoNulos")
    layout_split.addWidget(self.lbl_info_nulos)

    layout_principal.addWidget(self.grupo_split)

    # --- 4. Preprocesamiento de Valores Inexistentes ---
    self.grupo_preproc = QGroupBox("4. Preprocesar valores inexistentes")
    self.grupo_preproc.setEnabled(False)
    layout_preproc = QVBoxLayout(self.grupo_preproc)

    layout_estrategias = QVBoxLayout()
    self.rb_drop = QRadioButton("Eliminar las filas que contengan valores inexistentes")
    self.rb_mean = QRadioButton("Rellenar con la media de cada columna (Train)")
    self.rb_median = QRadioButton("Rellenar con la mediana de cada columna (Train)")
    self.rb_constant = QRadioButton("Rellenar con un valor constante:")

    self.rb_mean.setChecked(True)

    layout_estrategias.addWidget(self.rb_drop)
    layout_estrategias.addWidget(self.rb_mean)
    layout_estrategias.addWidget(self.rb_median)

    layout_constante = QHBoxLayout()
    layout_constante.addWidget(self.rb_constant)
    self.input_constante = QLineEdit()
    self.input_constante.setMaximumWidth(180)
    self.input_constante.setEnabled(False)
    layout_constante.addWidget(self.input_constante)
    layout_estrategias.addLayout(layout_constante)

    layout_preproc.addLayout(layout_estrategias)

    self.rb_constant.toggled.connect(self.input_constante.setEnabled)

    self.btn_aplicar_preproc = QPushButton("Aplicar preprocesado")
    self.btn_aplicar_preproc.setMinimumHeight(32)
    self.btn_aplicar_preproc.setMaximumWidth(220)
    self.btn_aplicar_preproc.clicked.connect(self.aplicar_preprocesamiento)
    layout_preproc.addWidget(self.btn_aplicar_preproc, alignment=Qt.AlignLeft)

    layout_principal.addWidget(self.grupo_preproc)

    # --- 5. Creación y Evaluación del Modelo ---
    self.grupo_modelo = QGroupBox("5. Crear modelo")
    self.grupo_modelo.setEnabled(False)
    layout_modelo = QVBoxLayout(self.grupo_modelo)

    self.btn_crear_modelo = QPushButton("Crear Modelo de Regresión Lineal")
    self.btn_crear_modelo.setMinimumHeight(36)
    self.btn_crear_modelo.setMaximumWidth(260)
    self.btn_crear_modelo.clicked.connect(self.crear_modelo)
    layout_modelo.addWidget(self.btn_crear_modelo, alignment=Qt.AlignLeft)

    # Área de texto ancha para Descripción del modelo
    layout_modelo.addWidget(QLabel("<b>Descripción (opcional):</b>"))
    self.txt_descripcion = QTextEdit()
    self.txt_descripcion.setPlaceholderText("Escriba aquí una descripción o propósito de este modelo...")
    self.txt_descripcion.setMaximumHeight(80)
    self.txt_descripcion.setEnabled(False)
    self.txt_descripcion.textChanged.connect(self.actualizar_descripcion_modelo)
    layout_modelo.addWidget(self.txt_descripcion)

    # Resultados: Métricas de error a la izquierda y Fórmula (Solución) destacada a la derecha
    layout_resultados = QHBoxLayout()
    layout_resultados.setSpacing(16)

    # Bloque izquierdo: Métricas de Error
    layout_bloque_metricas = QVBoxLayout()
    layout_bloque_metricas.addWidget(QLabel("<b>Métricas de Error:</b>"))

    self.panel_metricas = QFrame()
    self.panel_metricas.setObjectName("panelMetricas")
    grid_metricas = QGridLayout(self.panel_metricas)
    grid_metricas.setContentsMargins(14, 10, 14, 10)
    grid_metricas.setHorizontalSpacing(22)
    grid_metricas.setVerticalSpacing(8)

    lbl_hdr_train = QLabel("<b>Entrenamiento (Train)</b>")
    lbl_hdr_test = QLabel("<b>Test</b>")
    lbl_hdr_r2 = QLabel("<b>R² (Coeff):</b>")
    lbl_hdr_mse = QLabel("<b>MSE (Error):</b>")

    self.lbl_r2_train = QLabel("-")
    self.lbl_r2_test = QLabel("-")
    self.lbl_mse_train = QLabel("-")
    self.lbl_mse_test = QLabel("-")
    for etiqueta in (self.lbl_r2_train, self.lbl_r2_test, self.lbl_mse_train, self.lbl_mse_test):
      etiqueta.setMinimumWidth(130)
      etiqueta.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

    grid_metricas.addWidget(lbl_hdr_train, 0, 1)
    grid_metricas.addWidget(lbl_hdr_test, 0, 2)
    grid_metricas.addWidget(lbl_hdr_r2, 1, 0)
    grid_metricas.addWidget(self.lbl_r2_train, 1, 1)
    grid_metricas.addWidget(self.lbl_r2_test, 1, 2)
    grid_metricas.addWidget(lbl_hdr_mse, 2, 0)
    grid_metricas.addWidget(self.lbl_mse_train, 2, 1)
    grid_metricas.addWidget(self.lbl_mse_test, 2, 2)

    layout_bloque_metricas.addWidget(self.panel_metricas)
    self.lbl_interpretacion = QLabel("")
    self.lbl_interpretacion.setObjectName("lblInterpretacion")
    self.lbl_interpretacion.setWordWrap(True)
    self.lbl_interpretacion.setMaximumWidth(420)
    layout_bloque_metricas.addWidget(self.lbl_interpretacion)
    layout_resultados.addLayout(layout_bloque_metricas, stretch=0)

    # Bloque derecho: Fórmula (Solución del modelo)
    layout_bloque_formula = QVBoxLayout()
    layout_bloque_formula.addWidget(QLabel("<b>Solución del Modelo:</b>"))

    self.panel_formula = QFrame()
    self.panel_formula.setObjectName("panelFormula")
    layout_panel_formula = QVBoxLayout(self.panel_formula)
    layout_panel_formula.setContentsMargins(16, 12, 16, 12)
    layout_panel_formula.setSpacing(4)

    lbl_subtitulo_formula = QLabel("Fórmula de regresión obtenida:")
    lbl_subtitulo_formula.setObjectName("lblSubtituloFormula")
    fila_subtitulo_formula = QHBoxLayout()
    fila_subtitulo_formula.addWidget(lbl_subtitulo_formula)
    fila_subtitulo_formula.addStretch(1)
    self.btn_copiar_formula = QToolButton()
    self.btn_copiar_formula.setObjectName("botonCopiar")
    self.btn_copiar_formula.setText("Copiar")
    self.btn_copiar_formula.setToolTip("Copiar la fórmula al portapapeles")
    self.btn_copiar_formula.setEnabled(False)
    self.btn_copiar_formula.clicked.connect(self._copiar_formula)
    fila_subtitulo_formula.addWidget(self.btn_copiar_formula)
    layout_panel_formula.addLayout(fila_subtitulo_formula)

    self.lbl_formula = QLabel("-")
    self.lbl_formula.setWordWrap(True)
    self.lbl_formula.setTextInteractionFlags(Qt.TextSelectableByMouse)
    self.lbl_formula.setObjectName("lblFormula")
    layout_panel_formula.addWidget(self.lbl_formula)
    layout_panel_formula.addStretch(1)

    layout_bloque_formula.addWidget(self.panel_formula)
    layout_resultados.addLayout(layout_bloque_formula, stretch=1)

    layout_modelo.addLayout(layout_resultados)

    # Botón Guardar modelo debajo de la solución/métricas y justo antes de la gráfica
    self.btn_guardar = QPushButton("Guardar modelo")
    self.btn_guardar.setMinimumHeight(36)
    self.btn_guardar.setMaximumWidth(260)
    self.btn_guardar.setEnabled(False)
    self.btn_guardar.clicked.connect(self.guardar_modelo_disco)
    self.btn_guardar.setShortcut(QKeySequence("Ctrl+S"))
    self.btn_guardar.setToolTip("Guardar el modelo en disco (Ctrl+S)")
    self.btn_exportar_grafico = QPushButton("Exportar gráfico")
    self.btn_exportar_grafico.setMinimumHeight(36)
    self.btn_exportar_grafico.setMaximumWidth(200)
    self.btn_exportar_grafico.setEnabled(False)
    self.btn_exportar_grafico.setToolTip("Guardar el gráfico como imagen PNG, SVG o PDF")
    self.btn_exportar_grafico.clicked.connect(self._exportar_grafico)

    fila_botones_modelo = QHBoxLayout()
    fila_botones_modelo.addWidget(self.btn_guardar)
    fila_botones_modelo.addWidget(self.btn_exportar_grafico)
    fila_botones_modelo.addStretch(1)
    layout_modelo.addLayout(fila_botones_modelo)

    # Gráfico de ajuste embebido con Matplotlib
    self.fig, self.ax = plt.subplots(figsize=(6, 3.5))
    self.canvas = FigureCanvas(self.fig)
    self.canvas.setMinimumHeight(260)
    self._aplicar_tema()
    layout_modelo.addWidget(self.canvas)

    layout_principal.addWidget(self.grupo_modelo)

    self._inicializar_panel_prediccion()
    layout_principal.addWidget(self.grupo_prediccion)

    # --- Barra de estado ---
    self.lbl_estado = QLabel()
    self.statusBar().addWidget(self.lbl_estado, 1)
    self.progreso = QProgressBar()
    self.progreso.setRange(0, 0)  # indeterminada
    self.progreso.setTextVisible(False)
    self.progreso.setMaximumWidth(160)
    self.progreso.setVisible(False)
    self.statusBar().addPermanentWidget(self.progreso)
    self._actualizar_barra_estado()

    # Widgets que se bloquean mientras dura una operación larga
    self._widgets_bloqueables = [
        self.btn_cargar,
        self.btn_cargar_modelo,
        self.grupo_variables,
        self.grupo_split,
        self.grupo_preproc,
        self.grupo_modelo,
        self.grupo_prediccion,
    ]

    # Animaciones: contadores, pulso al desbloquear un paso y desplazamiento suave
    self._animaciones: dict[QLabel, QVariantAnimation] = {}
    self._pulsos: dict[QWidget, QVariantAnimation] = {}
    self._sin_animar = False
    self._pendientes_animar: list[QWidget] = []
    self._anim_scroll: QPropertyAnimation | None = None
    self._grupos_pasos = [
        self.grupo_variables,
        self.grupo_split,
        self.grupo_preproc,
        self.grupo_modelo,
        self.grupo_prediccion,
    ]
    for grupo in self._grupos_pasos:
      grupo.installEventFilter(self)

    # Marca en verde (con ✓) los pasos ya completados
    self._pasos_titulados = [self.grupo_archivo] + self._grupos_pasos
    self._titulos_base = {g: g.title() for g in self._pasos_titulados}
    self._estado_pasos: dict[QGroupBox, bool] = {}
    self._temporizador_pasos = QTimer(self)
    self._temporizador_pasos.setInterval(250)
    self._temporizador_pasos.timeout.connect(self._actualizar_pasos_completados)
    self._temporizador_pasos.start()

  # ------------------------------------------------------------------
  # Sincronización múltiple entre columnas de la tabla y Entradas
  # ------------------------------------------------------------------
  def eventFilter(self, source, event):
    if (
        event.type() == QEvent.EnabledChange
        and source in getattr(self, "_grupos_pasos", ())
        and source.isEnabled()
        and not self._sin_animar
        and self.isVisible()
    ):
      if source not in self._pendientes_animar:
        self._pendientes_animar.append(source)
        if len(self._pendientes_animar) == 1:
          QTimer.singleShot(0, self._animar_pasos_desbloqueados)
    if (
        event.type() == QEvent.MouseButtonPress
        and event.button() == Qt.LeftButton
        and self.datos is not None
        and self.modelo_tabla is not None
    ):
      pos = event.position().toPoint()
      if source is self.tabla.viewport():
        index = self.tabla.indexAt(pos)
        if index.isValid():
          self._alternar_columna_tabla(index.column())
          return True
      elif source is self.tabla.horizontalHeader().viewport():
        col = self.tabla.horizontalHeader().logicalIndexAt(pos)
        if 0 <= col < self.modelo_tabla.columnCount():
          self._alternar_columna_tabla(col)
          return True
    return super().eventFilter(source, event)

  def _alternar_columna_tabla(self, col: int):
    if col in self._columnas_marcadas:
      self._columnas_marcadas.remove(col)
    else:
      self._columnas_marcadas.add(col)

    self._aplicar_seleccion_columnas_tabla()
    self._sincronizar_entradas_desde_tabla()

  def _aplicar_seleccion_columnas_tabla(self):
    sel_model = self.tabla.selectionModel()
    if sel_model is None or self.modelo_tabla is None:
      return

    sel_model.clearSelection()
    for col in sorted(self._columnas_marcadas):
      top_left = self.modelo_tabla.index(0, col)
      sel_model.select(
          top_left,
          QItemSelectionModel.Select | QItemSelectionModel.Columns,
      )

  def _sincronizar_entradas_desde_tabla(self):
    if self.datos is None or self._sincronizando_columnas:
      return

    nombres_seleccionados = {
        str(self.datos.columns[c])
        for c in self._columnas_marcadas
        if 0 <= c < len(self.datos.columns)
    }

    self._sincronizando_columnas = True
    try:
      for i in range(self.list_features.count()):
        item = self.list_features.item(i)
        item.setSelected(item.text() in nombres_seleccionados)
    finally:
      self._sincronizando_columnas = False

  def _on_entradas_cambiadas(self):
    if self.datos is None or self._sincronizando_columnas:
      return

    seleccionados = {item.text() for item in self.list_features.selectedItems()}
    self._sincronizando_columnas = True
    try:
      self._columnas_marcadas = {
          col_idx
          for col_idx, col in enumerate(self.datos.columns)
          if str(col) in seleccionados
      }
      self._aplicar_seleccion_columnas_tabla()
    finally:
      self._sincronizando_columnas = False

  # ------------------------------------------------------------------
  # Tema visual
  # ------------------------------------------------------------------
  def _cambiar_modo_oscuro(self, activado: bool):
    self._tema_actual = "oscuro" if activado else "claro"
    self._ajustes.setValue("tema", self._tema_actual)
    self._aplicar_tema()

  def _colores_actuales(self) -> dict:
    return TEMAS[self._tema_actual]

  def _aplicar_tema(self):
    colores = self._colores_actuales()
    self.setStyleSheet(PLANTILLA_ESTILO.substitute(colores))
    self._estilizar_grafico()
    self.canvas.draw_idle()

  def _estilizar_grafico(self):
    colores = self._colores_actuales()
    texto = colores["graf_texto"]
    self.fig.set_facecolor(colores["graf_figura"])
    self.ax.set_facecolor(colores["graf_ejes"])
    self.ax.tick_params(colors=texto)
    self.ax.xaxis.label.set_color(texto)
    self.ax.yaxis.label.set_color(texto)
    self.ax.title.set_color(texto)
    for lado, borde in self.ax.spines.items():
      borde.set_color(colores["graf_rejilla"])
      borde.set_visible(lado in ("left", "bottom"))
    self.ax.grid(True, linestyle=":", alpha=0.7, color=colores["graf_rejilla"])
    leyenda = self.ax.get_legend()
    if leyenda is not None:
      leyenda.get_frame().set_facecolor(colores["graf_figura"])
      leyenda.get_frame().set_edgecolor(colores["graf_rejilla"])
      for t in leyenda.get_texts():
        t.set_color(texto)

  def _establecer_metricas(
      self,
      r2_train: str = "-",
      r2_test: str = "-",
      mse_train: str = "-",
      mse_test: str = "-",
  ):
    for etiqueta, texto in (
        (self.lbl_r2_train, r2_train),
        (self.lbl_r2_test, r2_test),
        (self.lbl_mse_train, mse_train),
        (self.lbl_mse_test, mse_test),
    ):
      try:
        valor = float(texto)
      except ValueError:
        self._parar_animacion(etiqueta)
        etiqueta.setText(texto)
        continue
      decimales = len(texto.split(".")[1]) if "." in texto else 0
      self._animar_numero(etiqueta, valor, decimales)
    self._actualizar_semaforo(r2_train, r2_test)

  # ------------------------------------------------------------------
  # Semáforo de calidad y pasos completados
  # ------------------------------------------------------------------
  @staticmethod
  def _nivel_r2(r2: float) -> str:
    if r2 >= 0.7:
      return "bueno"
    if r2 >= 0.4:
      return "medio"
    return "malo"

  @staticmethod
  def _repulir(widget: QWidget):
    widget.style().unpolish(widget)
    widget.style().polish(widget)

  def _actualizar_semaforo(self, r2_train: str, r2_test: str):
    """Colorea el R² (verde/ámbar/rojo) y explica en una frase qué significa."""
    try:
      v_train, v_test = float(r2_train), float(r2_test)
    except ValueError:
      for etiqueta in (self.lbl_r2_train, self.lbl_r2_test):
        etiqueta.setProperty("nivel", "")
        self._repulir(etiqueta)
      self.lbl_interpretacion.setText("")
      return

    for etiqueta, valor in ((self.lbl_r2_train, v_train), (self.lbl_r2_test, v_test)):
      etiqueta.setProperty("nivel", self._nivel_r2(valor))
      self._repulir(etiqueta)

    calificacion = {"bueno": "buen ajuste", "medio": "ajuste moderado", "malo": "ajuste débil"}
    objetivo = (getattr(self.modelo_info, "target", None) if self.modelo_info else None) \
        or self.target_seleccionado or "la salida"
    porcentaje = max(0.0, v_test) * 100
    frase = (
        f"En test, el modelo explica el {porcentaje:.0f} % de la variación de "
        f"{objetivo} ({calificacion[self._nivel_r2(v_test)]})."
    )
    if v_train - v_test > 0.1:
      frase += " Posible sobreajuste: funciona bastante mejor en Train que en Test."
    self.lbl_interpretacion.setText(frase)

  def _pasos_completados(self) -> dict:
    hay_modelo = self.modelo_info is not None
    return {
        self.grupo_archivo: self.datos is not None or hay_modelo,
        self.grupo_variables: self.datos is not None and self.grupo_split.isEnabled(),
        self.grupo_split: self.train_df is not None and self.grupo_preproc.isEnabled(),
        self.grupo_preproc: self.train_processed is not None,
        self.grupo_modelo: hay_modelo,
        self.grupo_prediccion: hay_modelo and bool(self._historial_predicciones),
    }

  def _actualizar_pasos_completados(self):
    if self._estados_previos:   # interfaz bloqueada durante una carga
      return
    for grupo, completado in self._pasos_completados().items():
      if self._estado_pasos.get(grupo) == completado:
        continue
      self._estado_pasos[grupo] = completado
      grupo.setTitle(self._titulos_base[grupo] + ("  ✓" if completado else ""))
      grupo.setProperty("completado", "true" if completado else "false")
      self._repulir(grupo)

  # ------------------------------------------------------------------
  # Animaciones
  # ------------------------------------------------------------------
  def _parar_animacion(self, etiqueta: QLabel):
    anterior = self._animaciones.pop(etiqueta, None)
    if anterior is not None:
      anterior.stop()

  def _animar_numero(self, etiqueta: QLabel, valor: float, decimales: int,
                     prefijo: str = "", duracion: int = 900):
    """Muestra `prefijo + valor` contando desde 0, como el bote de la intro.

    El texto final es exactamente el mismo que sin animación.
    """
    self._parar_animacion(etiqueta)
    texto_final = f"{prefijo}{valor:.{decimales}f}"
    if not self.isVisible():
      etiqueta.setText(texto_final)
      return
    anim = QVariantAnimation(self)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setDuration(duracion)
    anim.setEasingCurve(QEasingCurve.OutCubic)
    anim.valueChanged.connect(
        lambda t: etiqueta.setText(f"{prefijo}{valor * t:.{decimales}f}")
    )
    anim.finished.connect(lambda: etiqueta.setText(texto_final))
    self._animaciones[etiqueta] = anim
    anim.start()

  def _animar_pasos_desbloqueados(self):
    grupos = [g for g in self._pendientes_animar if g.isEnabled()]
    self._pendientes_animar = []
    if not grupos:
      return
    for grupo in grupos:
      self._pulso(grupo)
    primero = min(grupos, key=lambda g: g.mapTo(self._contenido, QPoint(0, 0)).y())
    self._desplazar_suave_a(primero)

  def _pulso(self, widget: QWidget):
    """Resplandor del color del tema que aparece y se apaga alrededor de un paso recién desbloqueado."""
    anterior = self._pulsos.pop(widget, None)
    if anterior is not None:
      anterior.stop()
    sombra = QGraphicsDropShadowEffect(widget)
    sombra.setOffset(0, 0)
    sombra.setBlurRadius(0)
    color_base = QColor(self._colores_actuales()["primario"])
    sombra.setColor(QColor(color_base.red(), color_base.green(), color_base.blue(), 0))
    widget.setGraphicsEffect(sombra)

    anim = QVariantAnimation(self)
    anim.setDuration(1100)
    anim.setStartValue(0.0)
    anim.setKeyValueAt(0.35, 1.0)
    anim.setEndValue(0.0)
    anim.setEasingCurve(QEasingCurve.InOutSine)

    def pintar(t):
      sombra.setBlurRadius(38 * t)
      sombra.setColor(QColor(color_base.red(), color_base.green(), color_base.blue(), int(220 * t)))

    def terminar():
      widget.setGraphicsEffect(None)
      self._pulsos.pop(widget, None)

    anim.valueChanged.connect(pintar)
    anim.finished.connect(terminar)
    self._pulsos[widget] = anim
    anim.start()

  def _desplazar_suave_a(self, widget: QWidget):
    """Desplaza la ventana con suavidad hasta un paso si no se ve."""
    barra = self.area_desplazable.verticalScrollBar()
    alto_visible = self.area_desplazable.viewport().height()
    y = widget.mapTo(self._contenido, QPoint(0, 0)).y()
    if barra.value() <= y <= barra.value() + alto_visible - 120:
      return
    destino = max(barra.minimum(), min(barra.maximum(), y - 12))
    if self._anim_scroll is not None:
      self._anim_scroll.stop()
    self._anim_scroll = QPropertyAnimation(barra, b"value", self)
    self._anim_scroll.setDuration(650)
    self._anim_scroll.setStartValue(barra.value())
    self._anim_scroll.setEndValue(destino)
    self._anim_scroll.setEasingCurve(QEasingCurve.OutCubic)
    self._anim_scroll.start()

  # ------------------------------------------------------------------
  # Mensajes al usuario (siempre mediante ventanas emergentes)
  # ------------------------------------------------------------------
  def _exito(self, titulo: str, texto: str):
    QMessageBox.information(self, titulo, texto)

  def _aviso(self, titulo: str, texto: str):
    QMessageBox.warning(self, titulo, texto)

  def _error(self, titulo: str, texto: str):
    QMessageBox.critical(self, titulo, texto)

  # ------------------------------------------------------------------
  # Estado de la aplicación
  # ------------------------------------------------------------------
  def _actualizar_barra_estado(self):
    if self.datos is not None:
      n_filas = f"{len(self.datos):,}".replace(",", ".")
      dataset = f"{self.nombre_dataset} ({n_filas} filas)"
    else:
      dataset = "ninguno"

    if self.modelo_info is not None:
      modelo = self.modelo_origen or "creado"
    else:
      modelo = "ninguno"

    if self.modelo_info is not None and self.cambios_sin_guardar:
      cambios = "Modelo con cambios sin guardar"
    else:
      cambios = "Sin cambios pendientes"

    self.lbl_estado.setText(
        f"Dataset: {dataset}  |  Modelo: {modelo}  |  {cambios}"
    )

  def _descartar_modelo(self):
    """Descarta el modelo actual y limpia los controles visuales asociados."""
    self.modelo_info = None
    self.modelo_origen = None
    self.cambios_sin_guardar = False
    self._actualizar_boton_guardar()

    self.txt_descripcion.blockSignals(True)
    self.txt_descripcion.clear()
    self.txt_descripcion.blockSignals(False)
    self.txt_descripcion.setEnabled(False)

    self.lbl_formula.setText("-")
    self.btn_copiar_formula.setEnabled(False)
    self.btn_exportar_grafico.setEnabled(False)
    self._establecer_metricas()

    self.ax.clear()
    self.ax.grid(True, linestyle=":", alpha=0.7)
    self._estilizar_grafico()
    self.fig.tight_layout()
    self.canvas.draw()

    self.configurar_campos_prediccion([])
    self.grupo_prediccion.setEnabled(False)

    self._actualizar_barra_estado()

  def _bloquear_interfaz(self, bloquear: bool):
    """Deshabilita (o restaura) los controles que iniciarían otra operación."""
    self._sin_animar = True
    try:
      self._bloquear_interfaz_sin_animar(bloquear)
    finally:
      self._sin_animar = False

  def _bloquear_interfaz_sin_animar(self, bloquear: bool):
    if bloquear:
      self._estados_previos = {w: w.isEnabled() for w in self._widgets_bloqueables}
      for w in self._widgets_bloqueables:
        w.setEnabled(False)
      self.progreso.setVisible(True)
    else:
      for w, estado in self._estados_previos.items():
        w.setEnabled(estado)
      self._estados_previos = {}
      self.progreso.setVisible(False)
      self._actualizar_barra_estado()

  # ------------------------------------------------------------------
  # Carga de dataset (en segundo plano)
  # ------------------------------------------------------------------
  def seleccionar_archivo(self):
    if self.modelo_info is not None:
      resp = QMessageBox.question(
          self,
          "Descartar modelo",
          "Tiene un modelo cargado o creado. Si carga un nuevo dataset se descartará. ¿Desea continuar?",
          QMessageBox.Yes | QMessageBox.Cancel,
          QMessageBox.Cancel
      )
      if resp != QMessageBox.Yes:
        return

    archivo, _ = QFileDialog.getOpenFileName(
        self, "Seleccionar dataset", self._ultima_carpeta(), FILTRO_ARCHIVOS
    )
    if not archivo:
      return
    self._recordar_carpeta(archivo)
    self.cargar_archivo(Path(archivo))

  def cargar_archivo(self, ruta: Path):
    ruta = ruta.resolve()

    # Por seguridad: si quedara un hilo anterior terminando, esperarlo.
    if self._hilo is not None and self._hilo.isRunning():
      self._hilo.wait()

    self._ruta_en_carga = ruta
    self._bloquear_interfaz(True)
    self.lbl_estado.setText(f"Cargando «{ruta.name}»... Espere, por favor.")

    self._hilo = QThread(self)
    self._trabajador = TrabajadorCarga(ruta)
    self._trabajador.moveToThread(self._hilo)

    self._hilo.started.connect(self._trabajador.ejecutar)
    self._trabajador.terminado.connect(self._carga_terminada)
    self._trabajador.fallido.connect(self._carga_fallida)
    self._trabajador.terminado.connect(self._hilo.quit)
    self._trabajador.fallido.connect(self._hilo.quit)
    self._hilo.start()

  def _carga_terminada(self, datos):
    self._bloquear_interfaz(False)
    self._aplicar_dataset(datos, self._ruta_en_carga)

  def _carga_fallida(self, mensaje: str):
    self._bloquear_interfaz(False)
    self._error(
        "No se pudo cargar el archivo",
        f"{mensaje}\n\nCompruebe que el archivo no está dañado ni abierto en "
        "otro programa y que su formato es compatible (CSV, Excel o SQLite). "
        "Si el problema continúa, pruebe con otro archivo."
    )

  def _aplicar_dataset(self, datos: pd.DataFrame, ruta: Path):
    self.datos = datos
    self.ruta_actual = ruta
    self.nombre_dataset = ruta.name
    self._columnas_marcadas.clear()

    self.lbl_ruta.setText(str(ruta))

    # Volver a mostrar secciones de datos
    self.grupo_tabla.setTitle(f"Datos ({len(datos):,} filas)".replace(",", "."))
    self.grupo_tabla.setVisible(True)
    self.btn_crear_modelo.setEnabled(True)
    self.grupo_variables.setEnabled(True)

    self.modelo_tabla = ModeloTabla(datos)
    self.tabla.setModel(self.modelo_tabla)
    self.tabla.resizeColumnsToContents()

    self._sincronizando_columnas = True
    try:
      self.list_features.clear()
      self.combo_target.clear()
      self.combo_target.addItem("-- Seleccionar Salida --", None)

      for col in datos.columns:
        col_str = str(col)
        ayuda = self._describir_columna(datos[col])
        item = QListWidgetItem(col_str)
        item.setToolTip(ayuda)
        self.list_features.addItem(item)
        self.combo_target.addItem(col_str, col_str)
        self.combo_target.setItemData(
            self.combo_target.count() - 1, ayuda, Qt.ToolTipRole
        )
    finally:
      self._sincronizando_columnas = False

    self.lbl_resumen_datos.setText(self._resumen_dataset(datos))

    self.features_seleccionadas = []
    self.target_seleccionado = None
    self.train_df = None
    self.test_df = None
    self.train_processed = None
    self.test_processed = None

    self.lbl_info_nulos.setText(
        "Realice la separación de datos para ver el resumen y detectar valores inexistentes."
    )

    self._descartar_modelo()  # Se descarta cualquier modelo anterior

    self.grupo_split.setEnabled(False)
    self.grupo_preproc.setEnabled(False)
    self.grupo_modelo.setEnabled(False)
    self.grupo_prediccion.setEnabled(False)

  # ------------------------------------------------------------------
  # Comodidades: carpeta recordada, arrastrar y soltar, copiar fórmula
  # ------------------------------------------------------------------
  def _ultima_carpeta(self) -> str:
    carpeta = self._ajustes.value("ultima_carpeta", "")
    return carpeta if carpeta and Path(carpeta).is_dir() else ""

  def _recordar_carpeta(self, ruta_archivo: str):
    self._ajustes.setValue("ultima_carpeta", str(Path(ruta_archivo).parent))

  def _ruta_arrastrada(self, evento) -> Path | None:
    urls = evento.mimeData().urls() if evento.mimeData().hasUrls() else []
    if len(urls) != 1 or not urls[0].isLocalFile():
      return None
    ruta = Path(urls[0].toLocalFile())
    sufijo = ruta.suffix.lower()
    if sufijo in EXTENSIONES_DATASET or sufijo == EXTENSION:
      return ruta
    return None

  def dragEnterEvent(self, event):
    if self._ruta_arrastrada(event) is not None and self.btn_cargar.isEnabled():
      event.acceptProposedAction()
    else:
      event.ignore()

  def dropEvent(self, event):
    ruta = self._ruta_arrastrada(event)
    if ruta is None:
      event.ignore()
      return
    event.acceptProposedAction()
    if ruta.suffix.lower() == EXTENSION:
      if self.modelo_info is not None or self.datos is not None:
        resp = QMessageBox.question(
            self,
            "Sustituir estado actual",
            "¿Desea cargar un modelo guardado? Se perderá el estado actual de trabajo.",
            QMessageBox.Yes | QMessageBox.Cancel,
            QMessageBox.Cancel
        )
        if resp != QMessageBox.Yes:
          return
      self._recordar_carpeta(str(ruta))
      self.cargar_modelo_desde_archivo(ruta)
    else:
      if self.modelo_info is not None:
        resp = QMessageBox.question(
            self,
            "Descartar modelo",
            "Tiene un modelo cargado o creado. Si carga un nuevo dataset se descartará. ¿Desea continuar?",
            QMessageBox.Yes | QMessageBox.Cancel,
            QMessageBox.Cancel
        )
        if resp != QMessageBox.Yes:
          return
      self._recordar_carpeta(str(ruta))
      self.cargar_archivo(ruta)

  def _copiar_formula(self):
    formula = self.lbl_formula.text().strip()
    if formula and formula != "-":
      QGuiApplication.clipboard().setText(formula)
      self.statusBar().showMessage("Fórmula copiada al portapapeles", 2500)

  # ------------------------------------------------------------------
  # Información del dataset, exportar gráfico y ayudas de predicción
  # ------------------------------------------------------------------
  @staticmethod
  def _formatear_numero(valor) -> str:
    return f"{valor:,.0f}".replace(",", ".") if abs(valor) >= 1e4 else f"{valor:.4g}"

  def _describir_columna(self, serie: pd.Series) -> str:
    vacios = int(serie.isna().sum())
    texto_vacios = f" · {vacios} vacíos" if vacios else ""
    if pd.api.types.is_numeric_dtype(serie):
      f = self._formatear_numero
      return (
          f"Numérica · mín {f(serie.min())} · máx {f(serie.max())} · "
          f"media {f(serie.mean())}{texto_vacios}"
      )
    return f"Texto · {serie.nunique()} valores distintos{texto_vacios} · no se puede usar en regresión"

  def _resumen_dataset(self, datos: pd.DataFrame) -> str:
    numericas = sum(pd.api.types.is_numeric_dtype(datos[c]) for c in datos.columns)
    vacios = datos.isna().sum()
    con_vacios = [f"{c} ({int(n)})" for c, n in vacios.items() if n > 0]
    texto = f"{len(datos.columns)} columnas · {numericas} numéricas · {len(datos.columns) - numericas} de texto"
    if con_vacios:
      texto += " · Valores inexistentes en: " + ", ".join(con_vacios)
    else:
      texto += " · Sin valores inexistentes"
    return texto + " · Pase el ratón sobre una columna en «Entradas:» para ver sus estadísticas."

  def _exportar_grafico(self):
    sugerencia = str(Path(self._ultima_carpeta() or ".") / "grafico_modelo.png")
    ruta, _ = QFileDialog.getSaveFileName(
        self, "Exportar gráfico", sugerencia,
        "Imagen PNG (*.png);;Imagen SVG (*.svg);;Documento PDF (*.pdf)"
    )
    if not ruta:
      return
    if Path(ruta).suffix.lower() not in {".png", ".svg", ".pdf"}:
      ruta += ".png"
    try:
      self.fig.savefig(ruta, dpi=150, facecolor=self.fig.get_facecolor(), bbox_inches="tight")
    except OSError:
      self._error(
          "No se pudo exportar",
          "No se pudo escribir el archivo. Elija otra carpeta e inténtelo de nuevo."
      )
      return
    self._recordar_carpeta(ruta)
    self.statusBar().showMessage(f"Gráfico exportado en {ruta}", 4000)

  def _validar_campo_prediccion(self, campo: QLineEdit, texto: str):
    texto = texto.strip()
    invalido = False
    if texto:
      try:
        float(texto.replace(",", "."))
      except ValueError:
        invalido = True
    if campo.property("invalido") != invalido:
      campo.setProperty("invalido", invalido)
      campo.style().unpolish(campo)
      campo.style().polish(campo)

  def _anadir_historial(self, valores: dict, resultado: float, decimales: int):
    entradas = ", ".join(f"{k} = {v:g}" for k, v in valores.items())
    self._historial_predicciones.insert(0, f"{entradas}  →  {resultado:.{decimales}f}")
    del self._historial_predicciones[5:]
    if len(self._historial_predicciones) > 1:
      self.lbl_historial.setText(
          "Últimas predicciones:\n" + "\n".join(self._historial_predicciones[1:])
      )

  def _mostrar_ayuda(self):
    QMessageBox.information(
        self,
        "Ayuda y atajos",
        "<b>Cómo usar WINAMAX</b>"
        "<ol>"
        "<li>Carga un dataset (CSV, Excel o SQLite) o un modelo guardado.</li>"
        "<li>Elige las columnas de entrada y la de salida y pulsa «Aceptar».</li>"
        "<li>Indica el porcentaje de test y la semilla y pulsa «Separar datos».</li>"
        "<li>Si hay valores inexistentes, elige cómo tratarlos.</li>"
        "<li>Crea el modelo y revisa la fórmula, las métricas y el gráfico.</li>"
        "<li>Escribe valores en la sección 6 para hacer predicciones.</li>"
        "</ol>"
        "<b>Atajos de teclado</b>"
        "<table cellpadding='3'>"
        "<tr><td><b>Ctrl+O</b></td><td>Cargar dataset</td></tr>"
        "<tr><td><b>Ctrl+M</b></td><td>Cargar modelo</td></tr>"
        "<tr><td><b>Ctrl+S</b></td><td>Guardar modelo</td></tr>"
        "<tr><td><b>Enter</b></td><td>Predecir (en los campos de la sección 6)</td></tr>"
        "<tr><td><b>F1</b></td><td>Mostrar esta ayuda</td></tr>"
        "</table>"
        "<p>También puedes arrastrar un dataset o un modelo a la ventana.</p>",
    )

  def closeEvent(self, event):
    if self._hilo is not None and self._hilo.isRunning():
      self._hilo.quit()
      self._hilo.wait()
    super().closeEvent(event)

  # ------------------------------------------------------------------
  # Carga de modelo
  # ------------------------------------------------------------------
  def dialogo_cargar_modelo(self):
    if self.modelo_info is not None or self.datos is not None:
      resp = QMessageBox.question(
          self,
          "Sustituir estado actual",
          "¿Desea cargar un modelo guardado? Se perderá el estado actual de trabajo.",
          QMessageBox.Yes | QMessageBox.Cancel,
          QMessageBox.Cancel
      )
      if resp != QMessageBox.Yes:
        return

    archivo, _ = QFileDialog.getOpenFileName(
        self, "Cargar modelo", self._ultima_carpeta(), f"Modelo (*{EXTENSION})"
    )
    if not archivo:
      return

    self._recordar_carpeta(archivo)
    self.cargar_modelo_desde_archivo(Path(archivo))

  def cargar_modelo_desde_archivo(self, ruta: Path):
    ruta = ruta.resolve()
    try:
      modelo_info = cargar_modelo(ruta)
    except Exception:
      logger.exception("Error al cargar el modelo %s", ruta)
      self._error(
          "No se pudo cargar el modelo",
          "El archivo está dañado, no tiene el formato esperado o le falta "
          "parte de la información. Seleccione otro archivo de modelo."
      )
      return

    # Actualizar estado interno
    self.modelo_info = modelo_info
    self.modelo_origen = "cargado"
    self.cambios_sin_guardar = False
    self.ruta_actual = ruta
    self.datos = None
    self.nombre_dataset = None
    self._columnas_marcadas.clear()
    self.train_df = None
    self.test_df = None
    self.train_processed = None
    self.test_processed = None

    self.lbl_ruta.setText(f"Modelo cargado: {ruta}")

    # Ocultar secciones relacionadas con datos
    self.grupo_tabla.setVisible(False)
    self.grupo_variables.setEnabled(False)
    self.grupo_split.setEnabled(False)
    self.grupo_preproc.setEnabled(False)

    # Mostrar información del modelo
    self.lbl_formula.setText(modelo_info.formula)
    self.btn_copiar_formula.setEnabled(True)

    self.txt_descripcion.blockSignals(True)
    self.txt_descripcion.setText(modelo_info.descripcion or "")
    self.txt_descripcion.blockSignals(False)
    self.txt_descripcion.setEnabled(True)

    metricas = modelo_info.metricas
    self._establecer_metricas(
        r2_train=f"{metricas.get('r2_train', 0):.4f}",
        r2_test=f"{metricas.get('r2_test', 0):.4f}",
        mse_train=f"{metricas.get('mse_train', 0):.4f}",
        mse_test=f"{metricas.get('mse_test', 0):.4f}",
    )

    self.grupo_modelo.setEnabled(True)
    self.btn_crear_modelo.setEnabled(False)  # Un modelo cargado no tiene datos para reentrenar
    self.btn_exportar_grafico.setEnabled(False)
    self.btn_guardar.setEnabled(True)

    # Configurar panel de predicción con las variables del modelo
    columnas_entrada = getattr(modelo_info, "features", [])
    if not columnas_entrada and "columnas_entrada" in modelo_info:
        columnas_entrada = modelo_info["columnas_entrada"]
    self.configurar_campos_prediccion(columnas_entrada)

    self._actualizar_barra_estado()
    self._exito("Modelo cargado", "El modelo se ha cargado correctamente.")

  # ------------------------------------------------------------------
  # Pasos del pipeline
  # ------------------------------------------------------------------
  def confirmar_variables(self):
    if self.datos is None:
      self._aviso(
          "Falta el dataset",
          "Primero cargue un dataset (paso 1) y después seleccione las columnas."
      )
      return

    features = [item.text() for item in self.list_features.selectedItems()]
    target = self.combo_target.currentData()

    valido, mensaje = validar_seleccion_columnas(self.datos, features, target)

    if not valido:
      self._error("Error de selección", mensaje)
      self.grupo_split.setEnabled(False)
      self.grupo_preproc.setEnabled(False)
      self.grupo_modelo.setEnabled(False)
    else:
      self.features_seleccionadas = features
      self.target_seleccionado = target
      self.train_df = None
      self.test_df = None
      self.train_processed = None
      self.test_processed = None
      self._descartar_modelo()
      self.lbl_info_nulos.setText(
          "Realice la separación de datos para ver el resumen y detectar valores inexistentes."
      )

      self.grupo_split.setEnabled(True)
      self.grupo_preproc.setEnabled(False)
      self.grupo_modelo.setEnabled(False)

      self._exito(
          "Selección confirmada",
          f"<b>Variables confirmadas correctamente.</b><br><br>"
          f"<b>Entradas:</b> {', '.join(features)}<br>"
          f"<b>Salida:</b> {target}",
      )

  def ejecutar_separacion(self):
    if self.datos is None:
      self._aviso(
          "Falta el dataset",
          "No hay ningún dataset cargado. Cárguelo en el paso 1 antes de separar los datos."
      )
      return

    try:
      test_pct = float(self.input_test_pct.text())
    except ValueError:
      self._error(
          "Porcentaje de test no válido",
          "El porcentaje de test debe ser un número (por ejemplo 20). "
          "Corríjalo e inténtelo de nuevo."
      )
      return

    try:
      seed = int(self.input_seed.text())
    except ValueError:
      self._error(
          "Semilla no válida",
          "La semilla debe ser un número entero (por ejemplo 42). "
          "Corríjala e inténtelo de nuevo."
      )
      return

    train_df, test_df, mensaje = realizar_separacion_datos(
        self.datos, test_size_pct=test_pct, random_state=seed
    )

    if train_df is None or test_df is None:
      self._error("Error en la separación", mensaje)
      return

    self.train_df = train_df
    self.test_df = test_df
    self.train_processed = None
    self.test_processed = None
    self._descartar_modelo()
    self.grupo_modelo.setEnabled(False)

    columnas_modelo = self.features_seleccionadas + [self.target_seleccionado]
    resultado_nulos = detectar_nulos(self.train_df, self.test_df, columnas_modelo)
    train_m = resultado_nulos["train"]
    test_m = resultado_nulos["test"]

    total_train_nulos = sum(train_m.values())
    total_test_nulos = sum(test_m.values())

    info_texto = (
        f"<b>{mensaje}</b><br>"
        f"Entrenamiento: {len(self.train_df)} filas | Test: {len(self.test_df)} filas<br><br>"
        f"<b>Valores inexistentes detectados:</b><br>"
    )
    for col in columnas_modelo:
      info_texto += f"- <b>{col}</b> -> Train: {train_m[col]} | Test: {test_m[col]}<br>"

    if total_train_nulos == 0 and total_test_nulos == 0:
      info_texto += "<br><i>No hay valores inexistentes. Puede continuar sin preprocesar o aplicar una estrategia.</i>"
      self.train_processed = self.train_df
      self.test_processed = self.test_df
      self.grupo_modelo.setEnabled(True)

    self.lbl_info_nulos.setText(info_texto)
    self.grupo_preproc.setEnabled(True)

    self._exito("Separación y detección exitosa", info_texto)

  def aplicar_preprocesamiento(self):
    if self.train_df is None or self.test_df is None:
      self._aviso(
          "Faltan datos separados",
          "Debe separar los datos (paso 3) antes de preprocesar."
      )
      return

    columnas_modelo = self.features_seleccionadas + [self.target_seleccionado]

    try:
      if self.rb_drop.isChecked():
        train_res, test_res = preprocesar_eliminar_filas(self.train_df, self.test_df, columnas_modelo)

        if train_res.empty or test_res.empty:
          self._aviso(
              "Aviso de preprocesamiento",
              "La eliminación de filas dejaría vacío el conjunto de entrenamiento o el de test. "
              "No se aplicó el cambio. Pruebe con otra estrategia, por ejemplo rellenar con la media."
          )
          return

        dropped_train = len(self.train_df) - len(train_res)
        dropped_test = len(self.test_df) - len(test_res)
        msg_exito = (
            f"<b>Preprocesamiento aplicado con éxito (Eliminación de filas):</b><br>"
            f"- Filas eliminadas en Train: {dropped_train}<br>"
            f"- Filas eliminadas en Test: {dropped_test}"
        )

      elif self.rb_mean.isChecked():
        train_res, test_res = preprocesar_media(self.train_df, self.test_df, columnas_modelo)
        msg_exito = "<b>Preprocesamiento aplicado con éxito:</b><br>Valores rellenados usando la <b>MEDIA</b> calculada en el conjunto de entrenamiento."

      elif self.rb_median.isChecked():
        train_res, test_res = preprocesar_mediana(self.train_df, self.test_df, columnas_modelo)
        msg_exito = "<b>Preprocesamiento aplicado con éxito:</b><br>Valores rellenados usando la <b>MEDIANA</b> calculada en el conjunto de entrenamiento."

      elif self.rb_constant.isChecked():
        try:
          const_val = float(self.input_constante.text())
        except ValueError:
          self._error(
              "Valor constante no válido",
              "El valor constante debe ser un número (por ejemplo 0 o 3.5). "
              "Corríjalo e inténtelo de nuevo."
          )
          return

        train_res, test_res = preprocesar_constante(self.train_df, self.test_df, columnas_modelo, const_val)
        msg_exito = f"<b>Preprocesamiento aplicado con éxito:</b><br>Valores rellenados con el valor constante: <b>{const_val}</b>"
      else:
        return

    except Exception:
      logger.exception("Error durante el preprocesamiento")
      self._error(
          "Error de preprocesamiento",
          "No se pudo aplicar el preprocesado. Compruebe que las columnas "
          "seleccionadas son numéricas o pruebe con otra estrategia."
      )
      return

    self.train_processed = train_res
    self.test_processed = test_res
    self._descartar_modelo()

    self._exito("Preprocesamiento exitoso", msg_exito)

    nulos_restantes_train = train_res[columnas_modelo].isna().sum().sum()
    nulos_restantes_test = test_res[columnas_modelo].isna().sum().sum()

    if nulos_restantes_train == 0 and nulos_restantes_test == 0:
      self.grupo_modelo.setEnabled(True)
    else:
      self.grupo_modelo.setEnabled(False)

  def actualizar_descripcion_modelo(self):
    """Sincroniza el contenido del área de texto con la estructura de datos del modelo."""
    if self.modelo_info is not None:
      self.modelo_info.descripcion = self.txt_descripcion.toPlainText()
      self.cambios_sin_guardar = True
      self._actualizar_barra_estado()

  def _actualizar_boton_guardar(self):
      self.btn_guardar.setEnabled(self.modelo_info is not None)

  def guardar_modelo_disco(self):
    if self.modelo_info is None:
      return

    if not self.modelo_info.descripcion.strip():
      r = QMessageBox.question(
          self, "Descripción vacía",
          "El modelo no tiene descripción. ¿Guardar igualmente?",
          QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Yes)
      if r != QMessageBox.Yes:
        return

    # Si se cargó desde un archivo, propone por defecto su carpeta y nombre
    sugerencia = (
        str(self.ruta_actual)
        if (self.ruta_actual is not None and self.datos is None)
        else str(Path(self._ultima_carpeta() or ".") / ("modelo" + EXTENSION))
    )

    ruta, _ = QFileDialog.getSaveFileName(
        self, "Guardar modelo", sugerencia,
        f"Modelo (*{EXTENSION})")
    if not ruta:
      return

    self._recordar_carpeta(ruta)
    ruta_final = asegurar_extension(ruta)
    if ruta_final != Path(ruta) and ruta_final.exists():
      r = QMessageBox.question(
          self, "Sobrescribir",
          f"«{ruta_final.name}» ya existe. ¿Desea sobrescribirlo?")
      if r != QMessageBox.Yes:
        return

    try:
      guardada = guardar_modelo(self.modelo_info, ruta_final)
      self.ruta_actual = guardada
    except PermissionError:
      self._error(
          "No se pudo guardar",
          "No tiene permisos para escribir en esa carpeta. "
          "Elija otra carpeta e inténtelo de nuevo.")
      return
    except OSError:
      self._error(
          "No se pudo guardar",
          "No se pudo escribir el archivo. Compruebe que la carpeta existe "
          "y que hay espacio en disco, o elija otra ubicación.")
      return
    except Exception:
      logger.exception("Error inesperado al guardar el modelo")
      self._error(
          "No se pudo guardar",
          "Ocurrió un error inesperado al guardar el modelo. "
          "Inténtelo de nuevo o elija otra ubicación.")
      return

    self.cambios_sin_guardar = False
    self._actualizar_barra_estado()
    self._exito("Modelo guardado", f"Modelo guardado en:\n{guardada}")

  def crear_modelo(self):
    if self.train_processed is None or self.test_processed is None:
      self._aviso(
          "Datos no preparados",
          "Los datos procesados no están listos. Complete antes los pasos 3 y 4."
      )
      return

    try:
      modelo_info, (y_train, y_pred_train, y_test, y_pred_test) = (
          entrenar_modelo_lineal(
              self.train_processed,
              self.test_processed,
              self.features_seleccionadas,
              self.target_seleccionado,
          )
      )
      self.modelo_info = modelo_info
      self.modelo_origen = "creado"
      self.cambios_sin_guardar = True
      self.ruta_actual = None

      self.txt_descripcion.blockSignals(True)
      self.txt_descripcion.setText(self.modelo_info.descripcion)
      self.txt_descripcion.blockSignals(False)
      self.txt_descripcion.setEnabled(True)
      self._actualizar_boton_guardar()
      self._actualizar_barra_estado()

      self.lbl_formula.setText(modelo_info.formula)
      self.btn_copiar_formula.setEnabled(True)

      metricas = modelo_info.metricas
      self._establecer_metricas(
          r2_train=f"{metricas['r2_train']:.4f}",
          r2_test=f"{metricas['r2_test']:.4f}",
          mse_train=f"{metricas['mse_train']:.4f}",
          mse_test=f"{metricas['mse_test']:.4f}",
      )

      self.ax.clear()
      if len(self.features_seleccionadas) == 1:
        feat = self.features_seleccionadas[0]
        self.ax.scatter(
            self.train_processed[feat],
            y_train,
            color="#2563a6",
            alpha=0.6,
            label="Train",
        )
        self.ax.scatter(
            self.test_processed[feat],
            y_test,
            color="#f97316",
            alpha=0.6,
            label="Test",
        )
        X_line = pd.DataFrame({feat: sorted(self.train_processed[feat].tolist())})
        y_line = modelo_info.modelo.predict(X_line)
        self.ax.plot(X_line, y_line, color="#dc2626", linewidth=2, label="Ajuste")
        self.ax.set_xlabel(feat)
        self.ax.set_ylabel(self.target_seleccionado)
      else:
        self.ax.scatter(
            y_train, y_pred_train, color="#2563a6", alpha=0.6, label="Train"
        )
        self.ax.scatter(
            y_test, y_pred_test, color="#f97316", alpha=0.6, label="Test"
        )
        min_val = min(y_train.min(), y_test.min())
        max_val = max(y_train.max(), y_test.max())
        self.ax.plot(
            [min_val, max_val],
            [min_val, max_val],
            color="#64748b",
            linestyle="--",
            label="Ideal (y=x)",
        )
        self.ax.set_xlabel("Valor Real")
        self.ax.set_ylabel("Valor Predicho")

      self.ax.legend()
      self.ax.grid(True, linestyle=":", alpha=0.7)
      self._estilizar_grafico()
      self.fig.tight_layout()
      self.canvas.draw()
      self.btn_exportar_grafico.setEnabled(True)

      # Configurar panel de predicción
      self.configurar_campos_prediccion(self.features_seleccionadas)

      self._exito(
          "Modelo creado", "Modelo de regresión lineal creado y evaluado correctamente."
      )

    except Exception:
      logger.exception("Error al crear el modelo")
      self._error(
          "No se pudo crear el modelo",
          "Ocurrió un error durante el entrenamiento. Compruebe que las columnas "
          "seleccionadas son numéricas y que hay datos suficientes en entrenamiento "
          "y test. Si el problema continúa, repita los pasos desde la selección de columnas."
      )

  # ------------------------------------------------------------------
  # Predicción
  # ------------------------------------------------------------------
  def _inicializar_panel_prediccion(self):
      self.grupo_prediccion = QGroupBox("6. Realizar predicción")
      self.grupo_prediccion.setEnabled(False)

      layout_principal_pred = QVBoxLayout(self.grupo_prediccion)
      layout_principal_pred.setSpacing(10)

      self.layout_campos_prediccion = QVBoxLayout()
      self.layout_campos_prediccion.setSpacing(8)
      layout_principal_pred.addLayout(self.layout_campos_prediccion)

      self.btn_predecir = QPushButton("Realizar predicción")
      self.btn_predecir.setMinimumHeight(36)
      self.btn_predecir.setMaximumWidth(220)
      self.btn_predecir.clicked.connect(self._on_click_realizar_prediccion)
      layout_principal_pred.addWidget(self.btn_predecir, alignment=Qt.AlignmentFlag.AlignHCenter)

      self.lbl_resultado_prediccion = QLabel("")
      self.lbl_resultado_prediccion.setAlignment(Qt.AlignmentFlag.AlignCenter)
      self.lbl_resultado_prediccion.setObjectName("lblResultadoPrediccion")
      layout_principal_pred.addWidget(self.lbl_resultado_prediccion)

      self.lbl_historial = QLabel("")
      self.lbl_historial.setObjectName("lblHistorial")
      self.lbl_historial.setAlignment(Qt.AlignmentFlag.AlignCenter)
      self.lbl_historial.setWordWrap(True)
      layout_principal_pred.addWidget(self.lbl_historial)
      self._historial_predicciones: list[str] = []

      self.inputs_prediccion: dict[str, QLineEdit] = {}

  def _limpiar_layout(self, layout):
      while layout.count() > 0:
          item = layout.takeAt(0)
          if item.widget() is not None:
              item.widget().deleteLater()
          elif item.layout() is not None:
              self._limpiar_layout(item.layout())

  def configurar_campos_prediccion(self, columnas_entrada: list[str]):
      self._limpiar_layout(self.layout_campos_prediccion)
      self.inputs_prediccion.clear()
      self.lbl_resultado_prediccion.setText("")
      self._historial_predicciones = []
      self.lbl_historial.setText("")

      for col in columnas_entrada:
          bloque_campo = QVBoxLayout()
          bloque_campo.setSpacing(3)

          lbl_col = QLabel(f"{col}:")
          lbl_col.setAlignment(Qt.AlignmentFlag.AlignCenter)
          bloque_campo.addWidget(lbl_col, alignment=Qt.AlignmentFlag.AlignHCenter)

          campo = QLineEdit()
          campo.setPlaceholderText(f"Valor para {col}")
          campo.setAlignment(Qt.AlignmentFlag.AlignCenter)
          campo.setFixedWidth(220)
          campo.returnPressed.connect(self._on_click_realizar_prediccion)
          campo.setToolTip("Introduzca un número (se admite la coma decimal)")
          campo.textChanged.connect(
              lambda texto, c=campo: self._validar_campo_prediccion(c, texto)
          )
          bloque_campo.addWidget(campo, alignment=Qt.AlignmentFlag.AlignHCenter)

          self.layout_campos_prediccion.addLayout(bloque_campo)
          self.inputs_prediccion[col] = campo

      self.grupo_prediccion.setEnabled(True)

  def _on_click_realizar_prediccion(self):
      if not hasattr(self, "modelo_info") or not self.modelo_info:
          return

      from winamax.prediccion import calcular_prediccion

      valores_validos = {}
      faltantes = []
      invalidos = []

      for col, campo in self.inputs_prediccion.items():
          texto = campo.text().strip()
          if not texto:
              faltantes.append(col)
              continue

          texto_norm = texto.replace(",", ".")
          try:
              valores_validos[col] = float(texto_norm)
          except ValueError:
              invalidos.append(col)

      if faltantes or invalidos:
          mensajes = []
          if faltantes:
              mensajes.append(f"Faltan valores en: {', '.join(faltantes)}")
          if invalidos:
              mensajes.append(f"Valores no numéricos en: {', '.join(invalidos)}")
          mensajes.append("Corríjalos e inténtelo de nuevo.")
          self._aviso("Error de validación", "\n".join(mensajes))
          return

      try:
          resultado = calcular_prediccion(self.modelo_info, valores_validos)
          col_salida = getattr(self.modelo_info, "target", None) or self.target_seleccionado or "Salida"
          decimales = getattr(self.modelo_info, "decimales", 4)
          if not isinstance(decimales, int):
              decimales = 4

          self._animar_numero(
              self.lbl_resultado_prediccion, resultado, decimales,
              prefijo=f"{col_salida} = ",
          )
          self.lbl_resultado_prediccion.setVisible(True)
          self.lbl_resultado_prediccion.show()
          self._anadir_historial(valores_validos, resultado, decimales)

      except Exception:
          logger.exception("Error al calcular la predicción")
          self._error(
              "No se pudo calcular la predicción",
              "Ocurrió un error al calcular la predicción. Compruebe los valores "
              "introducidos e inténtelo de nuevo."
          )


def main():
  logging.basicConfig(level=logging.INFO)
  app = QApplication(sys.argv)
  ventana = VentanaPrincipal()

  if QSettings("WINAMAX", "WINAMAX").value("intro", True, type=bool):
    from winamax.intro import PantallaIntro

    intro = PantallaIntro()
    intro.terminada.connect(ventana.show)
    intro.iniciar()
  else:
    ventana.show()

  sys.exit(app.exec())


if __name__ == "__main__":
  main()