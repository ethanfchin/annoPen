import sys
from PyQt6.QtWidgets import QApplication, QLabel, QWidget, QPushButton, QVBoxLayout, QFrame
from PyQt6.QtGui import QPainter, QColor, QPen, QTabletEvent, QPointingDevice, QPixmap, QIcon
from PyQt6.QtCore import Qt, QPointF, QSize

class TransparentWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.pen_active = True
        self.over_active = True
        self.strokes = []
        self.active_stroke = []
        self.mouse_down_count = 0
        self.mouse_move_count = 0
        self.mouse_up_count = 0
        self.is_erasing = False

        self.colors = [
            QColor(255, 60, 60),      # Red
            QColor(60, 150, 255),     # Blue
            QColor(60, 255, 60),      # Green
            QColor(255, 200, 60),     # Orange
            QColor(200, 60, 255),     # Purple
            QColor(255, 255, 60),     # Yellow
            QColor(0, 0, 0),
            QColor(255, 255, 255)
        ]
        self.current_color_idx = 0  # Start with red

        self.setMouseTracking(True)
        
        self.actions = []

        self.palette = QFrame(self)
        self.palette.setStyleSheet("""
            QFrame {
                background-color: rgba(30, 30, 30, 180);
                border-radius: 8px;
                padding: 4px;
            }
        """)

        palette_layout = QVBoxLayout(self.palette)
        palette_layout.setContentsMargins(6, 6, 6, 6)
        palette_layout.setSpacing(6)

        for i, color in enumerate(self.colors):
            button = QPushButton(self.palette)
            button.setFixedSize(28, 28)
            button.setStyleSheet(f"""
                QPushButton {{
                    background-color: {color.name()};
                    border: 2px solid white;
                    border-radius: 4px;
                }}
                QPushButton:checked {{
                    border: 3px solid black;
                }}
            """)
            button.setCheckable(True)
            button.setChecked(i == 0)
            button.clicked.connect(lambda checked=False, idx=i: self.update_selection(idx))
            palette_layout.addWidget(button)
            self.actions.append(button)

        self.palette.adjustSize()
        self.palette.move(12, 100)

        # Transparent overlay window.
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )

        # Small debug/status HUD.
        self.status_label = QLabel(self)
        self.status_label.setStyleSheet(
            """
            QLabel {
                background-color: rgba(20, 20, 20, 180);
                color: white;
                font-family: Consolas;
                font-size: 10pt;
                font-weight: bold;
                padding: 8px;
                border-radius: 6px;
            }
            """
        )
        self.status_label.move(12, 12)
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.update_status()

        screen_geo = QApplication.primaryScreen().geometry()
        self.setGeometry(screen_geo)

    def update_selection(self, selected_idx):
        self.current_color_idx = selected_idx

        for i, action in enumerate(self.actions):
            action.setChecked(i == selected_idx)

        self.setStyleSheet(f"color: {self.colors[self.current_color_idx]}")

    def update_status(self):
        mode = "DRAW" if (self.pen_active & self.over_active) else "PASS"
        self.status_label.setText(
            f"Mode: {mode}\n"
            )
        self.status_label.adjustSize()


    def _get_current_color(self) -> QColor:
        return self.colors[self.current_color_idx]

    def tabletEvent(self, event: QTabletEvent):
        if event.pointerType() == QPointingDevice.PointerType.Eraser:
            self._handle_eraser(event)
            return
        elif event.pointerType() != QPointingDevice.PointerType.Pen:
            event.ignore()
            return
        
        # Dispatch to handler by event type
        handlers = {
            QTabletEvent.Type.TabletPress: self._handle_pen_press,
            QTabletEvent.Type.TabletMove: self._handle_pen_move,
            QTabletEvent.Type.TabletRelease: self._handle_pen_release,
        }
        
        handler = handlers.get(event.type())
        if handler:
            handler(event)

    def _handle_eraser(self, event: QTabletEvent):
        self.is_erasing = True
        self.erase_at(event.position())
        self.update()
        event.accept()

    def _handle_pen_press(self, event: QTabletEvent):
        self.is_erasing = event.buttons() & Qt.MouseButton.RightButton
        if self.is_erasing:
            self.erase_at(event.position())
        else:
            self.active_stroke = [QPointF(event.position())]
        self.update()
        event.accept()

    def _handle_pen_move(self, event: QTabletEvent):
        self.is_erasing = event.buttons() & Qt.MouseButton.RightButton
        if self.is_erasing:
            self.erase_at(event.position())
        elif event.pressure() > 0 and self.active_stroke:
            self.pen_active = True
            self.active_stroke.append(QPointF(event.position()))  
        else:
            self.pen_active = False
        self.update()
        event.accept()

    def _handle_pen_release(self, event: QTabletEvent):
        if self.active_stroke:
            self.strokes.append((self.active_stroke, self._get_current_color()))
            self.active_stroke = []
        self.update()
        event.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close()
            QApplication.instance().quit()

        if event.key() == Qt.Key.Key_F1:
            self.over_active = not self.over_active
            # Pass mode should click through to apps below.
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, not self.over_active)
            print(f"Drawing mode is: {self.over_active}")
            self.update_status()
            self.update()

        if event.key() == Qt.Key.Key_F2:
            if event.isAutoRepeat():
                event.ignore()
                return
            if self.strokes:
                self.strokes.pop()
                self.update()

        else:
            super().keyPressEvent(event)

    def erase_at(self, pos):
        if self.is_erasing:
            eraser_radius = 5
            self.strokes = [
                (stroke, color)
                for (stroke, color) in self.strokes
                if not any(self._distance(p, pos) <= eraser_radius for p in stroke)
            ]
            self.update()

    def _distance(self, p1: QPointF, p2: QPointF) -> float:
        dx = p1.x() - p2.x()
        dy = p1.y() - p2.y()
        return (dx*dx + dy*dy) ** 0.5

    # def mousePressEvent(self, event):
    #     self.mouse_down_count += 1
    #     self.update_status()
    #     if not (self.pen_active & self.over_active):
    #         return
    #     if event.button() == Qt.MouseButton.LeftButton:
    #         self.active_path = QPainterPath()
    #         self.active_path.moveTo(event.position()) # Start new path segment
    #         self.update()

    # def mouseMoveEvent(self, event):
    #     if event.buttons() & Qt.MouseButton.LeftButton:
    #         self.mouse_move_count += 1
    #         self.update_status()
    #     if not (self.pen_active & self.over_active):
    #         return
        
    #     if event.buttons() & Qt.MouseButton.LeftButton:
    #         if self.active_path is not None:
    #             self.active_path.lineTo(event.position()) # Extend path
    #             self.update()

    # def mouseReleaseEvent(self, event):
    #     if event.button() == Qt.MouseButton.LeftButton:
    #         if self.active_path is not None:
    #             self.mouse_up_count += 1
    #             self.strokes.append(self.active_path)
    #             self.active_path = None
    #             self.update_status()

    def paintEvent(self, event):
        painter = QPainter(self)

        if (self.over_active):
            painter.fillRect(self.rect(), QColor(0, 0, 0, 1))

        if not self.over_active:
            return

        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Draw finished strokes
        for stroke, color in self.strokes:
            self._draw_stroke(painter, stroke, color)
        
        # Draw active stroke
        if self.active_stroke:
            self._draw_stroke(painter, self.active_stroke, self._get_current_color())

    def _draw_stroke(self, painter: QPainter, stroke, color: QColor):
        pen = QPen(color, 3, Qt.PenStyle.SolidLine,
               Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        if len(stroke) < 2:
            if len(stroke) == 1:
                painter.drawPoint(int(stroke[0].x()), int(stroke[0].y()))
            return

        for i in range(1, len(stroke)):
            p0 = stroke[i - 1]
            p1 = stroke[i]
            painter.drawLine(int(p0.x()), int(p0.y()), int(p1.x()), int(p1.y()))

def main():
    # 1. Initialize the application
    app = QApplication(sys.argv)
    
    app.setQuitOnLastWindowClosed(True)

    # 2. Create the main window
    window = TransparentWindow()
    
    # 4. Show window and start the event loop
    window.showFullScreen()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
