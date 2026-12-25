# SPDX-License-Identifier: GPL-3.0-or-later
"""Qt Widgets front end; the engine is shared by the GUI and CLI."""
from pathlib import Path
import sys
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QPixmap, QIcon
from PySide6.QtWidgets import (QApplication,QWidget,QLabel,QPushButton,QCheckBox,
    QComboBox,QVBoxLayout,QHBoxLayout,QGroupBox,QMessageBox,QFrame,QSizePolicy)
from .core import Branding, BrandingError, Conflict, ASSETS, COLLECTION

class Job(QThread):
    succeeded=Signal(str)
    failed=Signal(str,bool)
    def __init__(self, func, parent=None):
        super().__init__(parent)
        self.func=func
    def run(self):
        try: self.succeeded.emit(self.func())
        except Exception as e: self.failed.emit(str(e),isinstance(e,Conflict))

class Window(QWidget):
    def __init__(self, engine=None, verify=True):
        super().__init__()
        self.engine=engine or Branding()
        self.verify=verify
        self.job=None
        self.is_compatible=True
        self.setWindowTitle("AyusOS Branding")
        self.setWindowIcon(QIcon(str(ASSETS/"ayusos-inicio.png")))
        self.resize(980,660); self.setMinimumSize(720,550)
        root=QVBoxLayout(self);root.setContentsMargins(26,22,26,22);root.setSpacing(16)
        title=QLabel("AyusOS Branding"); title.setObjectName("title")
        subtitle=QLabel("Tu distribución, con la identidad visual de AyusOS.");subtitle.setObjectName("subtitle")
        root.addWidget(title);root.addWidget(subtitle)
        columns=QHBoxLayout();root.addLayout(columns,1)
        preview_box=QGroupBox("Vista previa del fondo")
        pv=QVBoxLayout(preview_box)
        self.preview=QLabel();self.preview.setObjectName("preview")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Expanding)
        self.preview.setMinimumSize(360,220)
        pv.addWidget(self.preview,1)
        self.preview_name=QLabel();self.preview_name.setAlignment(Qt.AlignCenter);pv.addWidget(self.preview_name)
        columns.addWidget(preview_box,3)
        controls=QGroupBox("Personaliza tu escritorio")
        cv=QVBoxLayout(controls); cv.setSpacing(12)
        self.theme=QCheckBox("Tema, colores, iconos y ventanas");self.theme.setChecked(True);cv.addWidget(self.theme)
        self.wallpaper=QCheckBox("Fondo de escritorio");self.wallpaper.setChecked(True);cv.addWidget(self.wallpaper)
        self.gallery=QComboBox()
        for slug,label in COLLECTION.items():self.gallery.addItem(label,slug)
        cv.addWidget(self.gallery)
        self.variant=QComboBox();self.variant.addItem("Oscuro","oscuro");self.variant.addItem("Claro","claro");cv.addWidget(self.variant)
        self.panel=QCheckBox("Panel estilo AyusOS (conservar widgets)");cv.addWidget(self.panel)
        self.ghostty=QCheckBox("Aplicar la paleta AyusOS en Ghostty");cv.addWidget(self.ghostty)
        note=QLabel("El panel mantiene tus widgets y aplicaciones fijadas. Los recursos se guardan en tu cuenta; no se modifican el sistema ni sus repositorios.")
        note.setWordWrap(True);note.setObjectName("note");cv.addWidget(note);cv.addStretch(1)
        columns.addWidget(controls,2)
        self.status=QLabel();self.status.setObjectName("status");self.status.setWordWrap(True);root.addWidget(self.status)
        buttons=QHBoxLayout();root.addLayout(buttons)
        self.restore=QPushButton("Restaurar aspecto anterior");self.restore.setObjectName("restore")
        self.apply=QPushButton("Aplicar aspecto AyusOS");self.apply.setObjectName("apply")
        self.icons=QPushButton("Actualizar iconos");self.icons.setObjectName("icons")
        self.ghostty_apply=QPushButton("Aplicar Ghostty")
        self.ghostty_apply.setObjectName("ghostty-apply")
        buttons.addWidget(self.restore);buttons.addWidget(self.icons);buttons.addWidget(self.ghostty_apply);buttons.addStretch(1);buttons.addWidget(self.apply)
        self.gallery.currentIndexChanged.connect(self.update_preview)
        self.variant.currentIndexChanged.connect(self.update_preview)
        self.wallpaper.toggled.connect(self.gallery.setEnabled)
        self.wallpaper.toggled.connect(self.variant.setEnabled)
        self.apply.clicked.connect(self.on_apply);self.restore.clicked.connect(self.on_restore)
        self.icons.clicked.connect(self.on_icons)
        self.ghostty_apply.clicked.connect(self.on_ghostty)
        self.setStyleSheet("""
            QWidget { color:#e4ede8; background:#182320; font-size:14px; }
            QLabel#title { font-size:30px; font-weight:700; color:#70e1b4; }
            QLabel#subtitle { color:#b1c8bd; font-size:15px; }
            QLabel#note { color:#b1c8bd; }
            QLabel#status { background:#20342e; border-radius:8px; padding:12px; }
            QGroupBox { background:#20302b; border:1px solid #355046; border-radius:10px;
                margin-top:12px; padding:10px; font-weight:600; }
            QGroupBox::title { subcontrol-origin:margin; left:12px; padding:0 6px; color:#8ee4bf; }
            QLabel#preview { background:#111b18; border-radius:8px; }
            QCheckBox,QComboBox { padding:5px; background:transparent; }
            QCheckBox::indicator { width:17px; height:17px; border:1px solid #799e90; border-radius:4px; background:#172a23; }
            QCheckBox::indicator:checked { background:#20b887; border:2px solid #b1f4d7; }
            QComboBox { background:#142620; border:1px solid #4b6a5e; border-radius:5px; }
            QPushButton { min-height:38px; padding:4px 16px; border-radius:8px; background:#344a41;
                color:#e4ede8; font-weight:600; }
            QPushButton#apply { background:#18a879; color:#10291e; }
            QPushButton:disabled { background:#31423b; color:#82978c; }
            QPushButton:hover:!disabled { border:1px solid #87d9b8; }
        """)
        if verify:
            try: self.engine.session.compatible()
            except Exception as err:
                self.is_compatible=False;self.status.setText(str(err))
        self.update_preview();self.refresh_status()

    def update_preview(self):
        slug=self.gallery.currentData(); variant=self.variant.currentData()
        self.pixmap=QPixmap(str(ASSETS/"wallpapers"/(slug+"-"+variant+".jpg")))
        self.preview_name.setText(COLLECTION[slug]+" · "+variant.capitalize())
        self.rescale()

    def rescale(self):
        if not self.pixmap.isNull():
            self.preview.setPixmap(self.pixmap.scaled(self.preview.size(),Qt.KeepAspectRatio,Qt.SmoothTransformation))

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,"pixmap"): self.rescale()

    def refresh_status(self, message=None):
        try:
            record=self.engine.journal()
            self.restore.setEnabled(record is not None)
            self.apply.setEnabled(self.is_compatible and record is None)
            self.icons.setEnabled(self.is_compatible and self.engine.can_update_icons())
            self.ghostty_apply.setEnabled(self.is_compatible and (record is None or record[2]=="applied"))
            if message:
                self.status.setText(message)
            elif record is not None:
                self.status.setText("Hay una copia anterior disponible. Puedes restaurarla antes de aplicar otra apariencia.")
            elif self.is_compatible:
                self.status.setText("Listo. Se hará una copia de los ajustes antes de aplicarlos.")
        except Exception as exc:
            self.apply.setEnabled(False);self.restore.setEnabled(False);self.icons.setEnabled(False);self.ghostty_apply.setEnabled(False);self.status.setText(str(exc))

    def on_apply(self):
        choice=dict(theme=self.theme.isChecked(),wallpaper=self.wallpaper.isChecked(),panel=self.panel.isChecked(),
                    ghostty=self.ghostty.isChecked(),slug=self.gallery.currentData(),variant=self.variant.currentData())
        if not any(choice[key] for key in ("theme","wallpaper","panel","ghostty")):
            QMessageBox.information(self,"Selección","Elige al menos una opción.");return
        if QMessageBox.question(self,"Aplicar aspecto AyusOS",
            "Se guardará una copia de tus preferencias y el panel de Plasma se reiniciará durante unos segundos. No se cambiarán paquetes ni otros datos. ¿Continuar?",
            QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        self.start_job(lambda:self.engine.apply(**choice))

    def on_ghostty(self):
        if QMessageBox.question(self,"Aplicar paleta Ghostty",
            "Se guardará tu configuración original y se aplicará la paleta AyusOS sin cerrar terminales. ¿Continuar?",
            QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        self.start_job(self.engine.apply_ghostty)

    def on_icons(self):
        self.start_job(self.engine.update_icons)

    def on_restore(self):
        if QMessageBox.question(self,"Restaurar apariencia",
            "Se devolverán los valores modificados por AyusOS Branding. Si hay cambios posteriores en esos mismos valores se pedirá tu decisión. ¿Continuar?",
            QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        self.start_job(lambda:self.engine.restore())

    def start_job(self,func):
        if self.job is not None:return
        self.apply.setEnabled(False);self.restore.setEnabled(False);self.icons.setEnabled(False);self.ghostty_apply.setEnabled(False)
        self.status.setText("Trabajando… No cierres la aplicación.")
        job=Job(func,self);self.job=job
        job.succeeded.connect(self.success);job.failed.connect(self.failure)
        job.finished.connect(self.finished)
        self.pending_message=None;self.pending_conflict=False
        job.start()

    def success(self,message):
        self.pending_message=message

    def failure(self,message,conflict):
        self.pending_message=message
        self.pending_conflict=conflict

    def finished(self):
        job=self.job;self.job=None
        if job:job.deleteLater()
        self.refresh_status(self.pending_message)
        if self.pending_conflict:
            self.pending_conflict=False
            if QMessageBox.question(self,"Cambios posteriores detectados",
                "Algunos ajustes cambiaron después de aplicar AyusOS. Puedes conservarlos (Cancelar) o restaurar la copia exacta de los archivos afectados. Esto sustituirá los cambios posteriores en esos archivos; guardaremos otra copia antes.",
                QMessageBox.Yes|QMessageBox.Cancel,QMessageBox.Cancel)==QMessageBox.Yes:
                self.start_job(lambda:self.engine.restore(exact=True))

    def closeEvent(self,event):
        if self.job is not None:
            event.ignore();self.status.setText("Espera a que termine la operación en curso.")
        else:super().closeEvent(event)

def main():
    app=QApplication(sys.argv)
    w=Window();w.show()
    return app.exec()
