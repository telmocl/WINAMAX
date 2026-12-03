"""Pantalla de entrada que se muestra al arrancar WINAMAX.

Diseño sobrio en negro y rojo: el nombre aparece con un fundido suave, una
línea roja se dibuja debajo y una barra fina indica la carga. Se puede saltar
con un clic o con cualquier tecla.
"""

from PySide6.QtCore import QElapsedTimer, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QGuiApplication,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QRadialGradient,
)
from PySide6.QtWidgets import QWidget

PASOS_CARGA = [
    "Iniciando la interfaz",
    "Preparando el entorno de datos",
    "Cargando el motor de regresión",
    "Listo",
]

DURACION_CARGA_MS = 2200
DURACION_SALIDA_MS = 300

ROJO = QColor("#e10600")


def _suave(t: float) -> float:
    """Curva de aceleración suave (easeOutCubic) acotada a [0, 1]."""
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


class PantallaIntro(QWidget):
    """Ventana sin bordes con la animación de entrada. Emite `terminada` al acabar."""

    terminada = Signal()

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.SplashScreen)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(640, 360)
        self.setFocusPolicy(Qt.StrongFocus)

        pantalla = QGuiApplication.primaryScreen().availableGeometry()
        self.move(pantalla.center().x() - self.width() // 2,
                  pantalla.center().y() - self.height() // 2)

        self._reloj = QElapsedTimer()
        self._saliendo_desde = None

        self._fotogramas = QTimer(self)
        self._fotogramas.setInterval(16)
        self._fotogramas.timeout.connect(self._actualizar)

    # ------------------------------------------------------------------
    def iniciar(self):
        self.show()
        self.activateWindow()
        self.setFocus()
        self._reloj.start()
        self._fotogramas.start()

    def saltar(self):
        if self._saliendo_desde is None:
            self._saliendo_desde = self._reloj.elapsed()

    def mousePressEvent(self, event):
        self.saltar()

    def keyPressEvent(self, event):
        self.saltar()

    # ------------------------------------------------------------------
    def _actualizar(self):
        ms = self._reloj.elapsed()
        if self._saliendo_desde is None and ms >= DURACION_CARGA_MS + 200:
            self._saliendo_desde = ms
        if self._saliendo_desde is not None:
            progreso_salida = (ms - self._saliendo_desde) / DURACION_SALIDA_MS
            self.setWindowOpacity(max(0.0, 1.0 - progreso_salida))
            if progreso_salida >= 1.0:
                self._fotogramas.stop()
                self.terminada.emit()
                self.close()
                return
        self.update()

    def paintEvent(self, event):
        ms = self._reloj.elapsed() if self._reloj.isValid() else 0
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        ancho, alto = self.width(), self.height()

        # Fondo negro con un brillo rojo muy tenue abajo
        marco = QPainterPath()
        marco.addRoundedRect(QRectF(0, 0, ancho, alto), 10, 10)
        p.setClipPath(marco)
        p.fillRect(self.rect(), QColor("#0b0b0c"))
        brillo = QRadialGradient(ancho / 2, alto * 1.1, ancho * 0.75)
        brillo.setColorAt(0.0, QColor(225, 6, 0, 70))
        brillo.setColorAt(1.0, QColor(225, 6, 0, 0))
        p.fillRect(self.rect(), brillo)

        # Franja roja fina en el borde superior
        p.fillRect(QRectF(0, 0, ancho, 3), ROJO)

        # Nombre: fundido y ligero desplazamiento hacia arriba
        aparicion = _suave(ms / 700)
        desplazamiento = (1 - aparicion) * 14
        fuente = QFont("Segoe UI", 44)
        fuente.setWeight(QFont.Light)
        fuente.setLetterSpacing(QFont.AbsoluteSpacing, 14)
        p.setFont(fuente)
        p.setPen(QColor(255, 255, 255, int(255 * aparicion)))
        zona_nombre = QRectF(0, alto * 0.30 + desplazamiento, ancho, 70)
        p.drawText(zona_nombre, Qt.AlignCenter, "WINAMAX")

        # Línea roja que se dibuja desde el centro bajo el nombre
        crecimiento = _suave((ms - 350) / 650)
        largo = 180 * crecimiento
        y_linea = zona_nombre.bottom() + 4
        p.fillRect(QRectF(ancho / 2 - largo / 2, y_linea, largo, 2), ROJO)

        # Subtítulo
        aparicion_sub = _suave((ms - 600) / 500)
        fuente_sub = QFont("Segoe UI", 10)
        fuente_sub.setLetterSpacing(QFont.AbsoluteSpacing, 4)
        p.setFont(fuente_sub)
        p.setPen(QColor(170, 170, 175, int(255 * aparicion_sub)))
        p.drawText(QRectF(0, y_linea + 14, ancho, 24), Qt.AlignCenter,
                   "MACHINE LEARNING · REGRESIÓN LINEAL")

        # Barra de carga fina
        progreso = _suave((ms - 200) / (DURACION_CARGA_MS - 200))
        barra = QRectF(ancho * 0.25, alto * 0.80, ancho * 0.5, 2)
        p.fillRect(barra, QColor(255, 255, 255, 28))
        relleno = QRectF(barra.left(), barra.top(), barra.width() * progreso, barra.height())
        degradado = QLinearGradient(relleno.left(), 0, relleno.right(), 0)
        degradado.setColorAt(0.0, QColor("#8b0000"))
        degradado.setColorAt(1.0, ROJO)
        p.fillRect(relleno, degradado)

        # Paso de carga actual
        indice = min(len(PASOS_CARGA) - 1, int(progreso * len(PASOS_CARGA)))
        p.setFont(QFont("Segoe UI", 9))
        p.setPen(QColor(140, 140, 145))
        p.drawText(QRectF(0, barra.bottom() + 10, ancho, 18), Qt.AlignCenter,
                   PASOS_CARGA[indice])

        # Aviso discreto para saltar
        p.setPen(QColor(90, 90, 95))
        p.setFont(QFont("Segoe UI", 8))
        p.drawText(QRectF(0, alto - 22, ancho - 16, 16), Qt.AlignRight | Qt.AlignVCenter,
                   "Clic o tecla para saltar")
        p.end()
