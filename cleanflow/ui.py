"""PyQt6 desktop interface. All filesystem operations run off the GUI thread."""
from __future__ import annotations
import os
import shutil
from pathlib import Path
from threading import Event
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QRectF
from PyQt6.QtGui import QColor, QPainter, QFont
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QStackedWidget, QFrame, QFileDialog, QProgressBar, QTableWidget,
    QTableWidgetItem, QHeaderView, QMessageBox, QAbstractItemView, QComboBox, QCheckBox,
    QToolTip, QSplitter, QPlainTextEdit
)
from .core import scan_disk, scan_temp, user_temp_root, windows_recycle, human_size
from .treemap import layout

COLORS = ['#254a78', '#6d58a8', '#2b7673', '#9a6734', '#446f8a', '#7c5060', '#2a7a4a', '#546890']
STYLE = '''
QWidget {
    background:#000000;
    color:#f3f5f7;
    font-family:"Segoe UI",sans-serif;
    font-size:13px;
}
QMainWindow { background:#000000; }
QFrame#sidebar {
    background:#050505;
    border-right:1px solid #111111;
}
QFrame#panel {
    background:#080808;
    border:1px solid #171717;
    border-radius:14px;
}
QFrame#tablePanel {
    background:#070707;
    border:1px solid #171717;
    border-radius:16px;
}
QLabel { background:transparent; }
QLabel#heading {
    font-size:29px;
    font-weight:700;
}
QLabel#muted { color:#9fa4ab; }
QLabel#metric {
    font-size:25px;
    font-weight:700;
    color:#ffffff;
}
QLabel#brand {
    font-size:22px;
    font-weight:700;
    color:#ffffff;
}
QPushButton {
    background:#0d0d0d;
    border:1px solid #1d1d1d;
    border-radius:10px;
    padding:10px 14px;
    font-weight:600;
}
QPushButton:hover { background:#151515; }
QPushButton:focus { border:1px solid #2f2f2f; }
QPushButton:disabled {
    color:#6f7379;
    background:#080808;
    border-color:#121212;
}
QPushButton#primary {
    background:#111111;
    border:1px solid #262626;
    color:#ffffff;
}
QPushButton#primary:hover { background:#1a1a1a; }
QPushButton#nav {
    text-align:left;
    background:transparent;
    border:none;
    border-radius:10px;
    padding:12px 13px;
}
QPushButton#nav:hover { background:#101010; }
QPushButton#nav:checked {
    background:#121212;
    color:#ffffff;
}
QProgressBar {
    background:#151515;
    border:0;
    border-radius:6px;
    text-align:center;
    min-height:12px;
    max-height:12px;
}
QProgressBar::chunk {
    background:#33a9ff;
    border-radius:6px;
}
QTableWidget {
    background:#070707;
    alternate-background-color:#0c0c0c;
    border:none;
    border-radius:16px;
    gridline-color:#141414;
    selection-background-color:#1a1a1a;
    padding:8px;
}
QTableCornerButton::section {
    background:#111111;
    border:none;
}
QHeaderView {
    background:transparent;
}
QHeaderView::section {
    background:#111111;
    color:#d5d7da;
    padding:12px 10px;
    border:0;
    border-bottom:1px solid #1b1b1b;
}
QComboBox {
    background:#0d0d0d;
    border:1px solid #1f1f1f;
    border-radius:10px;
    padding:10px 40px 10px 12px;
    min-width:150px;
    min-height:22px;
}
QComboBox:hover { background:#141414; }
QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width:28px;
    border:none;
    background:transparent;
    margin-right:6px;
}
QComboBox::down-arrow {
    width:12px;
    height:12px;
}
QPlainTextEdit {
    background:#080808;
    border:1px solid #171717;
    border-radius:12px;
}
QSplitter::handle {
    background:transparent;
    margin:0;
}
QCheckBox { spacing:8px; }
QToolTip {
    background:#111111;
    color:white;
    border:1px solid #2c2c2c;
}
'''


def label(text, name=''):
    w = QLabel(text)
    if name:
        w.setObjectName(name)
    w.setTextFormat(Qt.TextFormat.PlainText)
    return w


def button(text, fn, primary=False):
    b = QPushButton(text)
    if primary:
        b.setObjectName('primary')
    b.clicked.connect(fn)
    return b


class Worker(QThread):
    progress = pyqtSignal(int)
    result = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, task, parent=None):
        super().__init__(parent)
        self.task = task
        self.cancel = Event()

    def run(self):
        try:
            self.result.emit(self.task(self.cancel, self.progress.emit))
        except Exception as e:
            self.failed.emit(str(e))


class Treemap(QWidget):
    opened = pyqtSignal(object)

    def __init__(self):
        super().__init__()
        self.items = []
        self.rects = []
        self.setMinimumHeight(260)
        self.setMouseTracking(True)
        self.setAccessibleName('Disk space map. Use the folder table for keyboard navigation.')

    def set_items(self, items):
        self.items = list(items)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.rects = []
        if not self.items or not any(i.size for i in self.items):
            p.setPen(QColor('#8f9399'))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, 'Scan a drive or folder to see its space map.')
            return
        for index, x, y, w, h in layout([i.size for i in self.items], self.width(), self.height()):
            r = QRectF(x + 4, y + 4, max(0, w - 8), max(0, h - 8))
            item = self.items[index]
            self.rects.append((r, item))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(COLORS[index % len(COLORS)]))
            p.drawRoundedRect(r, 10, 10)
            if r.width() > 70 and r.height() > 42:
                p.save()
                p.setClipRect(r)
                p.setPen(QColor('#ffffff'))
                p.setFont(QFont('Segoe UI', 13, QFont.Weight.DemiBold))
                fm = p.fontMetrics()
                title = fm.elidedText(item.name, Qt.TextElideMode.ElideRight, int(r.width() - 18))
                p.drawText(r.adjusted(10, 8, -8, -8), Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft, title)
                if r.height() > 56:
                    p.setFont(QFont('Segoe UI', 11))
                    p.setPen(QColor('#edf4fc'))
                    p.drawText(r.adjusted(10, 31, -8, -8), Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft, human_size(item.size))
                p.restore()

    def mouseMoveEvent(self, e):
        for r, i in self.rects:
            if r.contains(e.position()):
                QToolTip.showText(e.globalPosition().toPoint(), f'{i.name}\n{human_size(i.size)}\n{i.path}', self)
                return
        QToolTip.hideText()

    def mouseDoubleClickEvent(self, e):
        for r, i in self.rects:
            if r.contains(e.position()) and i.is_dir:
                self.opened.emit(i.path)
                return


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('Teftendo CleanFlow')
        self.resize(1160, 790)
        self.setMinimumSize(880, 650)
        self.worker = None
        self.disk_result = None
        self.clean_result = None
        self.current_path = None
        self.nav = []

        root = QWidget()
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        side = QFrame()
        side.setObjectName('sidebar')
        side.setFixedWidth(195)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(16, 25, 16, 18)
        sl.setSpacing(12)
        sl.addWidget(label('CleanFlow', 'brand'))
        sl.addSpacing(20)

        self.pages = QStackedWidget()
        for idx, title in enumerate(('Disk Analyzer', 'Smart Clean', 'Activity log')):
            b = button(title, lambda _, i=idx: self.switch(i))
            b.setObjectName('nav')
            b.setCheckable(True)
            self.nav.append(b)
            sl.addWidget(b)
        sl.addStretch()
        outer.addWidget(side)

        main = QWidget()
        ml = QVBoxLayout(main)
        ml.setContentsMargins(23, 20, 23, 14)
        ml.setSpacing(12)
        ml.addWidget(self.pages, 1)

        bar = QHBoxLayout()
        self.status = label('Ready', 'muted')
        self.status.setWordWrap(True)
        bar.addWidget(self.status, 1)
        self.cancel_btn = button('Cancel task', self.cancel_task)
        self.cancel_btn.setEnabled(False)
        bar.addWidget(self.cancel_btn)
        ml.addLayout(bar)

        outer.addWidget(main, 1)
        self.make_disk()
        self.make_clean()
        self.make_log()
        self.switch(0)
        self.setStyleSheet(STYLE)

    def switch(self, i):
        self.pages.setCurrentIndex(i)
        for j, b in enumerate(self.nav):
            b.setChecked(j == i)

    def page(self, title, subtitle):
        w = QWidget()
        l = QVBoxLayout(w)
        l.setContentsMargins(0, 0, 0, 0)
        l.setSpacing(12)
        l.addWidget(label(title, 'heading'))
        sub = label(subtitle, 'muted')
        sub.setWordWrap(True)
        l.addWidget(sub)
        self.pages.addWidget(w)
        return l

    def table(self, headers):
        t = QTableWidget(0, len(headers))
        t.setHorizontalHeaderLabels(headers)
        t.setAlternatingRowColors(True)
        t.verticalHeader().setVisible(False)
        t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        t.setShowGrid(False)
        t.setFrameShape(QFrame.Shape.NoFrame)
        t.setContentsMargins(0, 0, 0, 0)
        t.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for i in range(1, len(headers)):
            t.horizontalHeader().setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        return t

    def make_disk(self):
        l = self.page('Disk Analyzer', 'Explore real folder sizes. Double-click a tile or a folder row to drill down.')
        row = QHBoxLayout()
        self.drives = QComboBox()
        self.drives.setAccessibleName('Drive to scan')
        if os.name == 'nt':
            import string
            for ch in string.ascii_uppercase:
                p = f'{ch}:\\'
                if os.path.isdir(p):
                    self.drives.addItem(p)
        else:
            self.drives.addItem(str(Path.home()))
        row.addWidget(self.drives)
        self.scan_btn = button('Scan drive', lambda: self.start_disk(Path(self.drives.currentText())), True)
        row.addWidget(self.scan_btn)
        self.folder_btn = button('Choose folder', self.choose_folder)
        row.addWidget(self.folder_btn)
        self.up_btn = button('Parent folder', self.go_up)
        self.up_btn.setEnabled(False)
        row.addWidget(self.up_btn)
        row.addStretch()
        l.addLayout(row)

        self.path_label = label('No scan yet', 'muted')
        self.path_label.setWordWrap(True)
        l.addWidget(self.path_label)

        summary = QFrame()
        summary.setObjectName('panel')
        s = QVBoxLayout(summary)
        a = QHBoxLayout()
        self.disk_title = label('Drive usage', 'muted')
        self.usage = label('—', 'metric')
        a.addWidget(self.disk_title, 1)
        a.addWidget(self.usage)
        s.addLayout(a)
        self.usagebar = QProgressBar()
        self.usagebar.setRange(0, 1000)
        self.usagebar.setTextVisible(False)
        s.addWidget(self.usagebar)
        self.usage_detail = label('Select a drive or folder.', 'muted')
        s.addWidget(self.usage_detail)
        l.addWidget(summary)

        split = QSplitter(Qt.Orientation.Vertical)
        split.setHandleWidth(1)
        self.map = Treemap()
        self.map.opened.connect(self.start_disk)
        split.addWidget(self.map)

        table_panel = QFrame()
        table_panel.setObjectName('tablePanel')
        table_layout = QVBoxLayout(table_panel)
        table_layout.setContentsMargins(0, 0, 0, 0)
        table_layout.setSpacing(0)
        self.disk_table = self.table(['Folder / file', 'Logical size', 'Type'])
        self.disk_table.cellDoubleClicked.connect(self.open_row)
        table_layout.addWidget(self.disk_table)
        split.addWidget(table_panel)
        split.setSizes([400, 180])
        l.addWidget(split, 1)

    def choose_folder(self):
        p = QFileDialog.getExistingDirectory(self, 'Choose a folder', str(self.current_path or Path.home()))
        if p:
            self.start_disk(Path(p))

    def go_up(self):
        if self.current_path and self.current_path.parent != self.current_path:
            self.start_disk(self.current_path.parent)

    def open_row(self, r, c):
        if self.disk_result and r < len(self.disk_result.items):
            item = self.disk_result.items[r]
            if item.is_dir:
                self.start_disk(item.path)

    def start_disk(self, p):
        if self.worker:
            return
        self.status.setText(f'Scanning {p}…')
        self.launch(lambda c, progress: scan_disk(p, c, progress), self.show_disk, 'Files scanned')

    def show_disk(self, res):
        self.disk_result = res
        self.current_path = res.root
        self.path_label.setText(str(res.root))
        self.up_btn.setEnabled(res.root.parent != res.root)
        try:
            usage = shutil.disk_usage(res.root)
            pct = usage.used / usage.total if usage.total else 0
            self.usage.setText(f'{pct:.1%}')
            self.usagebar.setValue(round(pct * 1000))
            self.usage_detail.setText(f'{human_size(usage.used)} used / {human_size(usage.total)} · {human_size(usage.free)} free')
        except OSError:
            self.usage.setText('—')
            self.usagebar.setValue(0)
            self.usage_detail.setText('Drive usage unavailable')
        self.disk_title.setText(f'Drive usage · {res.root.anchor}')
        self.map.set_items([i for i in res.items if i.size > 0][:80])
        self.disk_table.setRowCount(min(len(res.items), 10000))
        for r, i in enumerate(res.items[:10000]):
            for col, value in enumerate((i.name, human_size(i.size), 'Folder' if i.is_dir else 'File')):
                self.disk_table.setItem(r, col, QTableWidgetItem(value))
        self.status.setText('Scan cancelled (partial results)' if res.cancelled else 'Disk scan complete')
        self.log(f'Disk scan: {res.root} | {res.files} files | {res.skipped} skipped | cancelled={res.cancelled}')

    def make_clean(self):
        l = self.page('Smart Clean', 'Review old user temporary files, then move only approved items to the Recycle Bin.')
        notice = label('Windows only · Standard user Temp folder · Files not accessed or modified for at least 48 hours. Close applications before cleanup. No registry or personal-folder cleanup.', 'muted')
        notice.setWordWrap(True)
        l.addWidget(notice)
        row = QHBoxLayout()
        self.temp_scan = button('Scan temporary files', self.start_temp, True)
        row.addWidget(self.temp_scan)
        self.check_all = QCheckBox('Select visible files')
        self.check_all.toggled.connect(self.toggle_all)
        self.check_all.setEnabled(False)
        row.addWidget(self.check_all)
        row.addStretch()
        l.addLayout(row)
        self.clean_summary = label('No scan yet', 'metric')
        l.addWidget(self.clean_summary)
        self.clean_info = label('Files are not selected automatically.', 'muted')
        self.clean_info.setWordWrap(True)
        l.addWidget(self.clean_info)
        self.clean_table = self.table(['File (relative to Temp)', 'Size'])
        self.clean_table.itemChanged.connect(self.selection_changed)
        l.addWidget(self.clean_table, 1)
        self.clean_btn = button('Move selected to Recycle Bin', self.confirm_cleanup, True)
        self.clean_btn.setEnabled(False)
        l.addWidget(self.clean_btn)

    def start_temp(self):
        if self.worker:
            return
        self.clean_result = None
        self.clean_table.setRowCount(0)
        self.clean_btn.setEnabled(False)
        self.launch(lambda c, p: scan_temp(user_temp_root(), c, p), self.show_temp, 'Entries inspected')

    def show_temp(self, res):
        self.clean_result = res
        visible = res.candidates[:5000]
        self.clean_table.blockSignals(True)
        self.check_all.blockSignals(True)
        self.check_all.setChecked(False)
        self.check_all.blockSignals(False)
        self.clean_table.setRowCount(len(visible))
        for r, c in enumerate(visible):
            item = QTableWidgetItem(str(c.path.relative_to(res.root)))
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Unchecked)
            self.clean_table.setItem(r, 0, item)
            self.clean_table.setItem(r, 1, QTableWidgetItem(human_size(c.size)))
        self.clean_table.blockSignals(False)
        self.clean_summary.setText(f'{human_size(res.size)} eligible · {len(res.candidates):,} files')
        self.clean_info.setText(f'{res.skipped:,} skipped · {len(visible):,} shown · ' + ('Cancelled: rescan before cleanup.' if res.cancelled else 'Select files after reviewing them.'))
        self.status.setText('Temp scan cancelled' if res.cancelled else 'Temp scan complete')
        self.log(f'Temp scan: {len(res.candidates)} candidates, {res.skipped} skipped')
        self.selection_changed()

    def toggle_all(self, state):
        self.clean_table.blockSignals(True)
        for r in range(self.clean_table.rowCount()):
            self.clean_table.item(r, 0).setCheckState(Qt.CheckState.Checked if state else Qt.CheckState.Unchecked)
        self.clean_table.blockSignals(False)
        self.selection_changed()

    def selected(self):
        if not self.clean_result or self.clean_result.cancelled:
            return []
        return [
            self.clean_result.candidates[r]
            for r in range(self.clean_table.rowCount())
            if self.clean_table.item(r, 0).checkState() == Qt.CheckState.Checked
        ]

    def selection_changed(self, *_):
        if not hasattr(self, 'clean_btn'):
            return
        selected = self.selected()
        self.clean_btn.setText(f'Move {len(selected):,} files to Recycle Bin · {human_size(sum(c.size for c in selected))}')
        self.clean_btn.setEnabled(bool(selected) and self.worker is None)
        self.check_all.setEnabled(bool(self.clean_result and not self.clean_result.cancelled and self.clean_table.rowCount()) and self.worker is None)

    def confirm_cleanup(self):
        if self.worker:
            return
        chosen = self.selected()
        result = self.clean_result
        if not chosen:
            return
        reply = QMessageBox.question(
            self,
            'Confirm cleanup',
            f'Move {len(chosen):,} selected old temporary files ({human_size(sum(c.size for c in chosen))}) to the Recycle Bin?\n\nClose other applications first. Changed, inaccessible or unsafe files will be skipped. Windows Recycle Bin settings affect recoverability. Do not proceed without a backup. Disk space may not be freed until the bin is emptied.',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.launch(lambda c, p: windows_recycle(result, chosen, c, p), self.show_cleanup, 'Files processed')

    def show_cleanup(self, res):
        self.clean_result = None
        self.clean_table.setRowCount(0)
        self.clean_summary.setText(f'{res.moved:,} files moved · {human_size(res.moved_bytes)}')
        self.clean_info.setText(f'{len(res.errors)} failed or skipped. Rescan before another cleanup. ' + ('Cancelled.' if res.cancelled else ''))
        self.status.setText('Cleanup finished; review the Recycle Bin.')
        self.log(f'Cleanup: {res.moved} moved, {len(res.errors)} failed; logical bytes moved={res.moved_bytes}')
        for p, error in res.errors[:100]:
            self.log(f'Skipped {p}: {error}')
        if len(res.errors) > 100:
            self.log(f'{len(res.errors) - 100} additional errors not displayed')

    def make_log(self):
        l = self.page('Activity log', 'Session-only details. Nothing is uploaded or saved to disk by CleanFlow.')
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(2000)
        l.addWidget(self.log_view, 1)
        l.addWidget(button('Clear log', self.log_view.clear))

    def log(self, text):
        from datetime import datetime
        self.log_view.appendPlainText(f'[{datetime.now():%H:%M:%S}] {text}')

    def launch(self, task, done, progress_label):
        if self.worker:
            return
        worker = Worker(task, self)
        self.worker = worker
        self.set_busy(True)
        self.status.setText('Starting task…')
        worker.progress.connect(lambda n: self.status.setText(f'{progress_label}: {n:,}'))
        worker.result.connect(done)
        worker.failed.connect(self.failed)
        worker.finished.connect(self.finished)
        worker.start()

    def set_busy(self, busy):
        for b in (self.scan_btn, self.folder_btn, self.temp_scan):
            b.setEnabled(not busy)
        self.drives.setEnabled(not busy)
        self.up_btn.setEnabled(not busy and bool(self.current_path and self.current_path.parent != self.current_path))
        self.cancel_btn.setEnabled(busy)
        self.clean_table.setEnabled(not busy)
        self.selection_changed()

    def failed(self, error):
        self.status.setText('Task failed: ' + error)
        self.log('Error: ' + error)
        QMessageBox.warning(self, 'Task failed', error)

    def finished(self):
        worker = self.worker
        self.worker = None
        worker.deleteLater()
        self.set_busy(False)

    def cancel_task(self):
        if self.worker:
            self.worker.cancel.set()
            self.status.setText('Cancellation requested…')
            self.cancel_btn.setEnabled(False)

    def closeEvent(self, event):
        if self.worker:
            self.cancel_task()
            self.status.setText('Stopping task. Close again once it finishes.')
            event.ignore()
        else:
            event.accept()


def main():
    import sys
    app = QApplication(sys.argv)
    app.setApplicationName('Teftendo CleanFlow')
    app.setStyle('Fusion')
    w = MainWindow()
    w.show()
    return app.exec()
