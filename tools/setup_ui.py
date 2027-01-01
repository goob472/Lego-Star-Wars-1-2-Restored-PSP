"""The Setup window (Qt Widgets, PySide6): the same code and the same look on Windows and macOS.

Everything visible is drawn by this file (Qt's Fusion style, the style sheet below, two painted controls), not by the
system, so both Setups look alike; only the window frame, the file dialogs and the system font differ. Keep it that way:
no per-system widgets or colours. Started by setup_app.py; the build itself is full_build.Build in a worker thread.

Discs: drop images or folders anywhere in the window, several at once. Each one is identified by its serial
(discid.py) and goes to its own row; a release the build does not support is refused with the reason.
Output: one file, ISO (its name has this Setup's version), in a folder the player picks (none is preset; it may hold other files). An existing file
of that name is never replaced. The build works in GAME + ' (building)' next to it, which is removed when the game is done.
"""
import hashlib
import math
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import traceback
import uuid
from types import SimpleNamespace

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, QUrl, QVariantAnimation, Signal
from PySide6.QtGui import QAction, QColor, QDesktopServices, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QApplication, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QMenu,
                               QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSizePolicy, QSpacerItem, QVBoxLayout,
                               QWidget)

import discid
import discimg
import setup_legal

TITLE = 'LEGO Star Wars I+II Restored PSP'
VERSION = '0.7.4'                    # this Setup's release: set it to the release tag (without the v) before building one
GAME = 'LSW1-2 Restored PSP'
ISO = '%s v%s.iso' % (GAME, VERSION)    # the file name of the finished game
NEED_GB = 12                         # free space a build needs: the discs' files, the work files, the game and its .iso
# Text colours keep a contrast of at least 7:1 on the surfaces they are used on, control outlines 3:1 (WCAG; tools/check_setup_ui.py)
C = dict(bg='#14161B', card='#1E2128', line='#343A46', raised='#2C313C', hover='#383E4B', text='#F3F5F8', muted='#BCC3CF',
         outline='#808999', accent='#FFD43B', accent_hi='#FFE071', accent_lo='#E6B800', on_accent='#1A1600', ok='#5FD98B', on_ok='#06210F', on_error='#2E0500',
         error='#FFA198', off_bg='#262A33', off_text='#8E97A6')
QSS = """
* { font-size: 14px; color: %(text)s; }
#window { background: %(bg)s; }
#title { font-size: 22px; font-weight: 700; }
#section { font-weight: 600; color: %(muted)s; }
#muted, #log, #step { color: %(muted)s; }
#log, #step { font-size: 13px; }
#name { font-size: 15px; font-weight: 600; }
#badge { font-size: 11px; font-weight: 700; background: %(raised)s; border-radius: 4px; padding: 2px 6px; }
#card { background: %(card)s; border: 1px solid %(line)s; border-radius: 10px; }
#card[bad="true"] { border: 1px solid %(error)s; }
#card[done="true"] { background: %(ok)s; border: 1px solid %(ok)s; }
#card[done="true"] QLabel { color: %(on_ok)s; font-size: 15px; font-weight: 600; }
#card[alert="true"] { background: %(error)s; border: 1px solid %(error)s; }
#card[alert="true"] QLabel { color: %(on_error)s; font-size: 15px; font-weight: 600; }
#card[alert="true"] QPushButton { background: %(bg)s; border: 1px solid %(bg)s; }
#card[alert="true"] QPushButton:hover { background: %(raised)s; }
#card[alert="true"] QPushButton:focus { border: 2px solid %(text)s; }
#card[done="true"] QPushButton { background: %(bg)s; border: 1px solid %(bg)s; }
#card[done="true"] QPushButton:hover { background: %(raised)s; }
#card[done="true"] QPushButton:focus { border: 2px solid %(text)s; }
QPushButton { background: %(raised)s; border: 1px solid %(outline)s; border-radius: 8px; padding: 0 18px; min-height: 38px; font-weight: 600; }
QPushButton:hover { background: %(hover)s; }
QPushButton:focus { border: 2px solid %(accent)s; padding: 0 17px; min-height: 36px; }
QPushButton:disabled { background: %(off_bg)s; border-color: %(line)s; color: %(off_text)s; }
QPushButton::menu-indicator { image: none; width: 0; }
#install { background: %(accent)s; border: 1px solid %(accent)s; color: %(on_accent)s; font-size: 16px; font-weight: 700; min-height: 46px; padding: 0 40px; }
#install:hover { background: %(accent_hi)s; }
#install:pressed { background: %(accent_lo)s; }
#install:focus { border: 2px solid %(text)s; padding: 0 39px; min-height: 44px; }
#install:disabled { background: %(off_bg)s; border-color: %(line)s; color: %(off_text)s; }
QProgressBar { background: %(raised)s; border: none; border-radius: 5px; min-height: 10px; max-height: 10px; }
QProgressBar::chunk { background: %(accent)s; border-radius: 5px; }
QScrollArea { background: transparent; }
QScrollBar:vertical { background: transparent; width: 12px; margin: 2px; }
QScrollBar::handle:vertical { background: %(outline)s; border-radius: 4px; min-height: 40px; }
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page { background: none; height: 0; }
QMenu { background: %(raised)s; border: 1px solid %(outline)s; border-radius: 8px; padding: 6px; }
QMenu::item { padding: 9px 22px; border-radius: 5px; }
QMenu::item:selected { background: %(accent)s; color: %(on_accent)s; }
QToolTip { background: %(raised)s; color: %(text)s; border: 1px solid %(outline)s; padding: 4px; }
QMessageBox { background: %(card)s; }
#footer { border: none; border-top: 1px solid %(line)s; }
#link { background: transparent; border: 1px solid transparent; border-radius: 4px; padding: 0 4px; min-height: 22px; font-size: 12px; font-weight: 400; color: %(muted)s; text-decoration: underline; }
#link:hover { color: %(accent)s; }
#link:focus { border: 1px solid %(accent)s; padding: 0 4px; min-height: 22px; }
QDialog { background: %(bg)s; }
QListWidget, QPlainTextEdit { background: %(card)s; border: 1px solid %(line)s; border-radius: 8px; selection-background-color: %(accent)s; selection-color: %(on_accent)s; }
QListWidget:focus, QPlainTextEdit:focus { border: 1px solid %(accent)s; }
QListWidget { padding: 6px; outline: 0; }
QListWidget::item { padding: 9px 10px; border-radius: 6px; }
QListWidget::item:hover { background: %(raised)s; }
QListWidget::item:selected { background: %(accent)s; color: %(on_accent)s; }
QPlainTextEdit { font-size: 13px; padding: 10px; }
""" % C
SHOW_HD = False    # the PS2 HD textures stay out of the window until they are tested: full_build.py --hd (SETUP.md), Setup --cli ... --hd
FORMATS = 'Supported disc images: .iso, .img, .cso, .chd, or .cue with .bin'      # discimg.EXTS in words
ORDER = ('lsw2_psp', 'lsw2_ps2', 'lsw1_ps2')
SHORT = {discid.LSW1: 'LEGO Star Wars', discid.LSW2: 'LEGO Star Wars II'}


def label(text='', name='', wrap=False):
    w = QLabel(text); w.setObjectName(name); w.setWordWrap(wrap); w.setTextFormat(Qt.TextFormat.PlainText); return w


def restyle(w, **props):
    """Set properties the style sheet looks at."""
    for k, v in props.items(): w.setProperty(k, v)
    w.style().unpolish(w); w.style().polish(w); w.update()


class Elided(QLabel):
    """One line of text, shortened with ... to fit; the whole text is the tooltip."""
    def __init__(self, name, mode=Qt.TextElideMode.ElideRight):
        super().__init__(); self.setObjectName(name); self.full = ''; self.mode = mode; self.colour = None
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    def set(self, text, colour=None):
        self.full = text; self.colour = colour; self.setToolTip(text); self.setAccessibleName(text); self.update()

    def text(self): return self.full

    def sizeHint(self): return QSize(100, self.fontMetrics().height() + 4)
    minimumSizeHint = sizeHint

    def paintEvent(self, e):
        p = QPainter(self); p.setPen(QColor(self.colour) if self.colour else self.palette().windowText().color())
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                   self.fontMetrics().elidedText(self.full, self.mode, self.width()))


class StatusIcon(QWidget):
    """A disc row's state: empty ring, turning arc (reading), tick, or exclamation mark; done / alert: a large bare tick / cross, for the
    green and the red panel."""
    def __init__(self):
        super().__init__(); self.setFixedSize(28, 28); self.state = 'empty'; self.angle = 0
        self.timer = QTimer(self); self.timer.timeout.connect(self.turn)

    def set(self, state):
        self.state = state; self.setFixedSize(*((40, 40) if state in ('done', 'alert') else (28, 28))); self.timer.start(40) if state == 'busy' else self.timer.stop(); self.update()

    def turn(self): self.angle = (self.angle - 18) % 360; self.update()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); r = QRectF(3, 3, 22, 22)
        pen = lambda c, w=2.4: QPen(QColor(c), w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        if self.state in ('empty', 'busy'):
            p.setPen(pen(C['outline'] if self.state == 'empty' else C['line'], 2)); p.drawEllipse(r)
            if self.state == 'busy': p.setPen(pen(C['accent'], 2.6)); p.drawArc(r, self.angle * 16, 100 * 16)
            return
        if self.state == 'done': p.setPen(pen(C['on_ok'], 5)); p.drawPolyline([QPointF(6, 21), QPointF(15.5, 30.5), QPointF(34, 10)]); return
        if self.state == 'alert': p.setPen(pen(C['on_error'], 5)); p.drawLine(QPointF(9, 9), QPointF(31, 31)); p.drawLine(QPointF(31, 9), QPointF(9, 31)); return
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(C['ok' if self.state == 'ok' else 'error'])); p.drawEllipse(r)
        p.setPen(pen(C['bg'], 2.6)); p.setBrush(Qt.BrushStyle.NoBrush)
        if self.state == 'ok': p.drawPolyline([QPointF(9, 14.5), QPointF(12.6, 18), QPointF(19.2, 10.6)])
        else: p.drawLine(QPointF(14, 9), QPointF(14, 14.8)); p.drawPoint(QPointF(14, 18.8))


class Check(QAbstractButton):
    """A checkbox with a 24-pixel box, a title and a line of explanation; the whole row is the target."""
    def __init__(self, title, note, checked=False):
        super().__init__(); self.setText(title); self.note = note; self.setCheckable(True); self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor); self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleDescription(note); self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self):
        return QSize(40 + max(self.fontMetrics().horizontalAdvance(t) for t in (self.text(), self.note)) + 8, 50)
    minimumSizeHint = sizeHint

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); on = self.isEnabled(); box = QRectF(2, 6, 24, 24)
        edge = C['accent'] if self.isChecked() or self.hasFocus() or self.underMouse() else C['outline']
        p.setPen(QPen(QColor(edge if on else C['line']), 2)); p.setBrush(QColor((C['accent'] if on else C['off_text']) if self.isChecked() else C['card']))
        p.drawRoundedRect(box, 6, 6)
        if self.isChecked():
            p.setPen(QPen(QColor(C['on_accent']), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.drawPolyline([QPointF(8.4, 18.4), QPointF(12.4, 22.4), QPointF(20, 13.6)])
        if self.hasFocus():
            p.setPen(QPen(QColor(C['text']), 1.5)); p.setBrush(Qt.BrushStyle.NoBrush); p.drawRoundedRect(box.adjusted(-1.2, -1.2, 1.2, 1.2), 7, 7)
        h = self.fontMetrics().height(); f = self.font(); f.setWeight(f.Weight.DemiBold); p.setFont(f)
        p.setPen(QColor(C['text'] if on else C['off_text'])); p.drawText(QRectF(40, 4, self.width() - 40, h + 4), Qt.AlignmentFlag.AlignVCenter, self.text())
        p.setFont(self.font()); p.setPen(QColor(C['muted'] if on else C['off_text']))
        p.drawText(QRectF(40, 6 + h, self.width() - 40, h + 4), Qt.AlignmentFlag.AlignVCenter, self.note)


class DropHint(QWidget):
    """Over the whole window while files are dragged over it: everything dims except the disc rows' place, which
    has a moving dashed border, a bouncing arrow and a line saying what a drop does; red with a cross and the reason if
    nothing held can be a disc. Fades in and out."""
    def __init__(self, parent):
        super().__init__(parent); self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents); self.hide()
        self.zone = QRectF(); self.text = ''; self.bad = False; self.level = 0.0; self.on = False; self.t0 = self.last = 0.0
        self.timer = QTimer(self); self.timer.setInterval(16); self.timer.timeout.connect(self.frame)

    def point_at(self, zone, text, bad=False):
        self.zone = QRectF(zone); self.text = text; self.bad = bad; self.setAccessibleName(text); self.setGeometry(self.parentWidget().rect())
        if not self.on:
            self.on = True; self.last = time.monotonic()
            if self.isHidden(): self.t0 = self.last
            self.show(); self.raise_(); self.timer.start()
        self.update()

    def leave(self): self.on = False; self.last = time.monotonic()

    def frame(self):
        now = time.monotonic(); step = (now - self.last) / 0.15; self.last = now                 # 0.15 s to fade
        self.level = min(1.0, self.level + step) if self.on else max(0.0, self.level - step)
        if not self.on and self.level == 0: self.timer.stop(); self.hide(); return
        self.update()

    def paintEvent(self, e):
        t = time.monotonic() - self.t0; p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setOpacity(self.level)
        dim = QColor(C['bg']); dim.setAlphaF(0.72); p.fillRect(self.rect(), dim); r = self.zone.adjusted(1.5, 1.5, -1.5, -1.5)
        c = QColor(C['error' if self.bad else 'accent']); edge = QPen(c, 3); edge.setDashPattern([4, 3]); edge.setDashOffset(-t * 9); edge.setCapStyle(Qt.PenCapStyle.FlatCap)
        p.setPen(edge); p.setBrush(QColor(C['raised'])); p.drawRoundedRect(r, 12, 12)
        f = self.font(); f.setPixelSize(18); f.setWeight(f.Weight.Bold); p.setFont(f)
        size = 30.0; at = QPointF(r.center().x(), r.center().y() - 22 - abs(math.sin(t * math.pi * 1.4)) * 9)
        p.setPen(QPen(c, size / 5.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)); p.setBrush(Qt.BrushStyle.NoBrush)
        if self.bad:                                      # a cross that shakes instead of an arrow that bounces
            at = QPointF(r.center().x() + math.sin(t * 26) * 5 * max(0.0, 1 - t % 1.6 / 0.5), r.center().y() - 26); d = size * 0.6
            p.drawLine(at + QPointF(-d, -d), at + QPointF(d, d)); p.drawLine(at + QPointF(d, -d), at + QPointF(-d, d))
        else:
            p.drawLine(at - QPointF(0, size), at + QPointF(0, size * 0.6))
            p.drawPolyline([at + QPointF(-size * 0.55, size * 0.08), at + QPointF(0, size * 0.63), at + QPointF(size * 0.55, size * 0.08)])
        p.setPen(QColor(C['text'])); p.drawText(QRectF(r.left(), r.center().y() + 26, r.width(), 30), Qt.AlignmentFlag.AlignCenter, self.text)


class Card(QFrame):
    def __init__(self):
        super().__init__(); self.setObjectName('card')
        self.row = QHBoxLayout(self); self.row.setSpacing(14); self.vm = 12; self.place(0)
        self.move_ = QVariantAnimation(self); self.move_.setDuration(420)
        for i, dx in enumerate((0, -9, 9, -7, 7, -4, 4, 0)): self.move_.setKeyValueAt(i / 7, dx)
        self.move_.valueChanged.connect(self.place)

    def place(self, dx=0): self.row.setContentsMargins(16 + dx, self.vm, 14 - dx, self.vm)

    def set_compact(self, on): self.vm = 6 if on else 12; self.place(0)

    def shake(self):
        """A short side-to-side shake of what the card holds: something was refused here. (The card itself stays: the
        layout may move it at the same time.)"""
        self.move_.stop(); self.move_.start()


class DiscRow(Card):
    def __init__(self, slot, choose):
        super().__init__(); self.slot = slot; self.path = ''; self.ok = False; self.job = 0
        game, plat, region, serial, ver, _ = discid.NEED[slot]
        more = sorted({r for r, _f in discid.ALSO.get(slot, {}).values()} - {region})
        self.hint = '%s version, %s  ·  drop it here or browse' % (' or '.join([region] + more), ' or '.join([serial] + sorted({s for s, _v in discid.ALSO.get(slot, {})} - {serial})))
        self.icon = StatusIcon(); self.row.addWidget(self.icon)
        box = QVBoxLayout(); box.setSpacing(3); self.row.addLayout(box, 1)
        top = QHBoxLayout(); top.setSpacing(8); top.addWidget(label(SHORT[game], 'name')); top.addWidget(label(plat, 'badge')); top.addStretch(1)
        self.line = Elided('muted', Qt.TextElideMode.ElideMiddle); self.why = label('', 'muted', wrap=True); self.why.hide()
        self.why.setStyleSheet('color: %s' % C['error']); box.addLayout(top); box.addWidget(self.line); box.addWidget(self.why)
        self.btn = QPushButton('Browse…'); self.btn.setAccessibleName('Browse for %s (%s)' % (SHORT[game], plat))
        m = QMenu(self.btn)
        for text, image in (('Disc image…', True), ('Extracted folder…', False)):
            a = QAction(text, m); a.triggered.connect(lambda _=False, i=image: choose(self, i)); m.addAction(a)
        self.btn.setMenu(m); self.row.addWidget(self.btn); self.clear()

    def clear(self): self.show_state('empty', '', self.hint)

    def show_state(self, state, path, line, why=''):
        self.path = path; self.ok = state == 'ok'; self.icon.set(state); self.line.set(line); self.why.setText(why); self.why.setVisible(bool(why))
        self.line.setToolTip(path); self.btn.setText('Change…' if self.ok else 'Browse…'); restyle(self, bad=state == 'error')


class Legal(QDialog):
    """"Legal and licenses": the list of what the Setup is made of, and the whole text of the one selected."""
    def __init__(self, parent):
        super().__init__(parent); self.setWindowTitle('Legal and licenses'); self.setWindowModality(Qt.WindowModality.ApplicationModal)
        v = QVBoxLayout(self); v.setContentsMargins(22, 20, 22, 18); v.setSpacing(14); v.addWidget(label('Legal and licenses', 'title'))
        h = QHBoxLayout(); h.setSpacing(12); v.addLayout(h, 1); self.items = setup_legal.load()      # text only, no web links to follow: addresses can be copied
        self.list = QListWidget(); self.list.setFixedWidth(264); self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff); self.list.setAccessibleName('Parts of Setup'); self.list.addItems(['%s  ·  %s' % e[:2] for e in self.items])
        self.text = QPlainTextEdit(); self.text.setReadOnly(True); self.text.setAccessibleName('License text')
        self.text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.TextSelectableByKeyboard)
        h.addWidget(self.list); h.addWidget(self.text, 1); self.list.currentRowChanged.connect(lambda i: self.text.setPlainText(self.items[i][2])); self.list.setCurrentRow(0)
        foot = QHBoxLayout(); v.addLayout(foot); foot.addStretch(1); b = QPushButton('Close'); b.setDefault(True); b.clicked.connect(self.accept); foot.addWidget(b)
        a = parent.area(); self.resize(min(850, a.width() - 20), min(600, a.height() - 40))


class Window(QWidget):
    identified = Signal(str, object, int, object)       # path, slot or None, job, discid.Disc
    logged = Signal(str)
    progressed = Signal(float, str)
    finished = Signal(object)                           # None, or the reason it failed

    def __init__(self):
        super().__init__(); self.setObjectName('window'); self.setWindowTitle(TITLE + ' - Setup'); self.setAcceptDrops(True)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground); self.busy = False; self.started = 0.0; self.jobs = 0; self.step = ''; self.out = ''
        # the discs and options scroll if the screen is too low for them; messages, progress and Install always stay in view
        both = QVBoxLayout(self); both.setContentsMargins(0, 0, 0, 0); both.setSpacing(0); self.scroll = QScrollArea(); self.body = QWidget(); self.body.setObjectName('window')
        self.scroll.setFrameShape(QFrame.Shape.NoFrame); self.scroll.setWidgetResizable(True); self.scroll.setWidget(self.body); self.scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff); both.addWidget(self.scroll, 1)
        v = QVBoxLayout(self.body); self.lower = QVBoxLayout(); self.lower.setSpacing(10); both.addLayout(self.lower); self.gaps = []
        v.addWidget(label(TITLE, 'title'))
        sub = QVBoxLayout(); sub.setSpacing(4); v.addLayout(sub)
        sub.addWidget(label('Add your own three discs, as disc images or extracted folders. You can drop them all here at once.', 'muted', wrap=True))
        sub.addWidget(label(FORMATS, 'muted', wrap=True))
        self.gap(v, 6); self.rows = {k: DiscRow(k, self.choose) for k in ORDER}
        for r in self.rows.values(): v.addWidget(r)
        self.gap(v, 6); self.outcard = Card(); self.out_icon = StatusIcon(); self.outcard.row.addWidget(self.out_icon); box = QVBoxLayout(); box.setSpacing(3); self.outcard.row.addLayout(box, 1)
        box.addWidget(label('Save the game to', 'name')); self.outline = Elided('muted', Qt.TextElideMode.ElideMiddle); box.addWidget(self.outline)
        self.outwhy = label('', 'muted', wrap=True); self.outwhy.setStyleSheet('color: %s' % C['error']); box.addWidget(self.outwhy)
        self.outbtn = QPushButton(); self.outbtn.setAccessibleName('Choose the folder to save the game in'); self.outbtn.clicked.connect(self.choose_out)
        self.outcard.row.addWidget(self.outbtn); v.addWidget(self.outcard); self.gap(v, 4)
        self.hd = Check('PS2 HD textures', 'Sharper textures. In co-op, both players need a game made with the same setting.')
        self.hd.toggled.connect(lambda: self.refresh())
        v.addWidget(self.hd); v.addStretch(1); self.hd.setVisible(SHOW_HD)

        self.notice = Card(); self.note_icon = StatusIcon(); self.notice.row.addWidget(self.note_icon, 0, Qt.AlignmentFlag.AlignVCenter)
        self.note = label('', '', wrap=True); self.note.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.note_btn = QPushButton(); self.note_btn.clicked.connect(self.note_action); self.alerts = []
        self.notice.row.addWidget(self.note, 1); self.notice.row.addWidget(self.note_btn); self.notice.hide(); self.note_path = ''; self.lower.addWidget(self.notice)

        self.foot = QWidget(); foot = QHBoxLayout(self.foot); foot.setContentsMargins(0, 0, 0, 0); foot.setSpacing(20); prog = QVBoxLayout(); prog.setSpacing(8); prog.addStretch(1); foot.addLayout(prog, 1)
        line = QHBoxLayout(); line.setSpacing(12); self.log = Elided('log'); self.steplab = label('', 'step'); line.addWidget(self.log, 1); line.addWidget(self.steplab)
        self.bar = QProgressBar(); self.bar.setRange(0, 1000); self.bar.setTextVisible(False); self.bar.setAccessibleName('Progress')
        prog.addLayout(line); prog.addWidget(self.bar); prog.addStretch(1)
        self.go = QPushButton('Install'); self.go.setObjectName('install'); self.go.clicked.connect(self.start); foot.addWidget(self.go); self.lower.addWidget(self.foot)

        self.footer = QFrame(); self.footer.setObjectName('footer'); f = QHBoxLayout(self.footer); f.setContentsMargins(22, 4, 28, 5); self.legal = QPushButton('Legal and licenses')
        self.legal.setObjectName('link'); self.legal.setCursor(Qt.CursorShape.PointingHandCursor); self.legal.clicked.connect(self.show_legal); f.addWidget(self.legal); f.addStretch(1)
        both.addWidget(self.footer)
        self.hint = DropHint(self); self.held = (None, [])
        self.identified.connect(self.on_identified); self.logged.connect(self.on_log); self.progressed.connect(self.on_progress); self.finished.connect(self.on_finished)
        self.clock = QTimer(self); self.clock.timeout.connect(self.tick); self.logfile = None
        self.setMinimumSize(680, 440); self.grown = 0; self.fitting = False; QApplication.instance().focusChanged.connect(self.show_focus)
        self.resize(740, min(700, self.room())); self.compact = None; self.set_compact(False)
        self.full = self.need(); self.set_compact(self.full > self.room()); self.set_out('')       # full: the height it needs at the normal spacing

    def gap(self, v, h): s = QSpacerItem(0, h, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed); v.addSpacerItem(s); self.gaps.append((s, h))

    def set_compact(self, on):
        """Tighter spacing for a screen too low for the window (1080p at 200%: 476 points for it), so that the discs, the
        folder and Install all fit without scrolling. The type stays the same size."""
        if on == self.compact: return
        self.compact = on; v = self.body.layout()
        v.setContentsMargins(28, 12 if on else 24, 28, 4); v.setSpacing(6 if on else 10); self.lower.setContentsMargins(28, 4 if on else 6, 28, 10 if on else 18)
        for s, h in self.gaps: s.changeSize(0, h // 3 if on else h, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        for c in list(self.rows.values()) + [self.outcard, self.notice]: c.set_compact(on)
        v.invalidate(); self.lower.invalidate()

    def need(self):
        """The height the whole window needs at its width: the scrolling part, the part below it (messages, progress,
        Install) and the footer."""
        for l in (self.body.layout(), self.lower): l.activate()
        w = self.width(); low = self.lower.totalHeightForWidth(w)
        return self.body.layout().totalHeightForWidth(w) + (low if low > 0 else self.lower.sizeHint().height()) + self.footer.sizeHint().height()

    # ---------------------------------------------------------------- discs
    def choose(self, row, image):
        title = '%s (%s)' % (SHORT[discid.NEED[row.slot][0]], discid.NEED[row.slot][1]); at = os.path.dirname(row.path) if row.path else ''
        if image: p = QFileDialog.getOpenFileName(self, title, at, 'Disc images (%s)' % ' '.join('*' + e for e in discimg.EXTS))[0]
        else: p = QFileDialog.getExistingDirectory(self, title, at)
        if p: self.hide_notice(); self.check(p, row.slot)

    def check(self, path, slot=None):
        """Identify a disc in a thread (a big .chd takes a moment); slot: the row it was chosen for, None for a drop."""
        path = os.path.normpath(path); self.jobs += 1; job = self.jobs
        if slot: self.rows[slot].job = job; self.rows[slot].show_state('busy', path, 'Reading %s' % os.path.basename(path)); self.refresh()
        else: self.say('Reading %s' % os.path.basename(path))

        def work():
            try:
                why = discid.unusable(path); d = discid.Disc(None, '', '', '', why) if why else discid.identify(path, slot)
            except Exception as e: d = discid.Disc(None, '', '', '', 'This cannot be read: %s' % e)
            self.identified.emit(path, slot, job, d)
        threading.Thread(target=work, daemon=True).start()

    def on_identified(self, path, slot, job, d):
        if self.busy: return
        row = self.rows.get(slot or d.slot)
        if row is None:                                   # dropped, and no disc of ours: there is no row to put it in
            self.refresh(); self.alert(path, d.error); return
        if job < row.job: return                          # a newer choice for this row is on its way
        name = os.path.basename(path) or path
        if d.error:
            if not slot and (row.ok or row.icon.state == 'busy'):     # keep the good disc, or the one being read
                self.refresh(); self.alert(path, d.error); return
            if slot: row.job = job                        # (a dropped one does not outrank a good disc of the same drop)
            row.show_state('error', path, name, d.error); self.fit(); self.scroll.ensureWidgetVisible(row); row.shake()
        else:
            row.job = job; row.show_state('ok', path, '%s  ·  %s%s' % (name, d.serial, ' version ' + d.version if d.version else ''))
            if self.out: self.set_out(self.out)           # the save folder may be part of this disc
        self.refresh()

    def refresh(self):
        left = [r for r in self.rows.values() if not r.ok]; self.go.setEnabled(not left and bool(self.out) and not self.busy)
        for w in [r.btn for r in self.rows.values()] + [self.outbtn, self.hd]: w.setEnabled(not self.busy)
        if self.foot.isHidden():                          # after a finished game: something was changed, so offer Install again
            self.foot.show(); self.hide_notice(); self.bar.setValue(0); self.steplab.setText('')
        if not self.busy:
            self.say(('Ready to install.' if self.out else 'Choose where to save the game to start.') if not left else 'Add %s to start.' % ('your three discs' if len(left) == 3 else
                     'the other two discs' if len(left) == 2 else 'the last disc'))

    def say(self, text, colour=None): self.log.set(text, colour)

    def choose_out(self):
        p = QFileDialog.getExistingDirectory(self, 'Save the game to', self.out)
        if p: self.set_out(p)

    def set_out(self, p):
        """The folder the game's .iso goes to ('' = none yet). self.out stays '' while the folder cannot be used."""
        p = os.path.normpath(p) if p else ''; why = self.out_problem(p) if p else ''; self.out = '' if why else p
        self.out_icon.set('error' if why else 'ok' if p else 'empty')
        self.outline.set(os.path.join(p, ISO) if p else 'Choose a folder  ·  the game is one file, %s' % ISO)
        self.outwhy.setText(why); self.outwhy.setVisible(bool(why)); self.outbtn.setText('Change…' if self.out else 'Browse…')
        restyle(self.outcard, bad=bool(why)); self.refresh()

    def out_problem(self, p):
        import full_build as FB
        if not os.path.isdir(p): return 'This folder does not exist.'
        if any(r.ok and os.path.isdir(r.path) and FB.inside(p, r.path) for r in self.rows.values()):
            return 'This folder is part of one of your discs. Choose another one.'
        if os.path.lexists(os.path.join(p, ISO)):
            return 'This folder already has a file named %s. Choose another folder, or move or rename that file.' % ISO
        t = os.path.join(p, 'setup-%s.tmp' % uuid.uuid4().hex)           # try it: Windows does not tell beforehand (the top of drive C, for one)
        try: os.close(os.open(t, os.O_CREAT | os.O_EXCL | os.O_WRONLY)); os.remove(t)
        except OSError: return 'This folder cannot be written to. Choose another one.'
        return ''

    # ---------------------------------------------------------------- drag and drop
    @staticmethod
    def dropped(e):
        p = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        cues = tuple(os.path.splitext(x)[0].lower() for x in p if x.lower().endswith('.cue'))             # a .cue brings its .bin files
        mine = lambda x: x.lower().endswith('.bin') and any(os.path.splitext(x)[0].lower() == c or x.lower().startswith(c + ' (track') for c in cues)
        return [x for x in p if not mine(x)]

    def dragEnterEvent(self, e):
        paths = self.dropped(e)
        if self.busy or not paths: e.ignore(); return
        e.setDropAction(Qt.DropAction.CopyAction); e.accept()                              # never a move: the discs stay where they are
        self.scroll.verticalScrollBar().setValue(0); at = self.body.mapTo(self, QPoint(0, 0)); g = [r.geometry().translated(at) for r in self.rows.values()]
        if paths != self.held[0]: self.held = (paths, [w for w in map(discid.unusable, paths) if w])       # once per drag, not per move
        why = self.held[1]; n = len(paths) - len(why); text = 'Drop to add your disc' if n == 1 else 'Drop to add your %d discs' % n
        if not n: text = why[0] if len(set(why)) == 1 and len(why) == 1 else 'None of these can be used as a disc.'
        elif why: text += '  (%d other%s cannot be used)' % (len(why), '' if len(why) == 1 else 's')
        self.hint.point_at(g[0].united(g[-1]) & QRect(0, 0, self.width(), self.height()), text, not n)                                # still taken: the drop then shows the reasons
    dragMoveEvent = dragEnterEvent

    def dragLeaveEvent(self, e): self.hint.leave(); self.held = (None, [])

    def dropEvent(self, e):
        self.hint.leave(); self.held = (None, []); paths = self.dropped(e)
        if self.busy or not paths: return
        e.setDropAction(Qt.DropAction.CopyAction); e.accept()
        self.hide_notice()
        for p in paths: self.check(p)

    # ---------------------------------------------------------------- build
    def start(self):
        if self.out: self.set_out(self.out)               # the folder may have changed since it was chosen
        if self.busy or not self.out or not all(r.ok for r in self.rows.values()): return
        self.busy = True; self.started = time.time(); self.step = ''; self.bar.setValue(0); self.notice.hide(); self.go.setText('Installing…')
        work = os.path.join(self.out, GAME + ' (building)'); self.refresh(); self.say('Starting'); self.clock.start(1000); self.tick()
        a = SimpleNamespace(**{k: r.path for k, r in self.rows.items()}, out=os.path.join(work, 'game'), work=work, stage=None,
                            until=None, reference=None, dev=False, hd=self.hd.isChecked(), iso=True)
        threading.Thread(target=self.build, args=(a, os.path.join(self.out, ISO)), daemon=True).start()

    def build(self, a, iso):
        """Worker thread. The .iso is made in the work folder and moved to its place when it is complete and checked, so
        a failed build leaves no broken game there. The whole log goes to <work>/setup_log.txt (kept after a failure).
        Always ends with finished, whatever happens: a full disk can make the log itself fail."""
        log = None; self.logfile = None; why = 'Setup stopped for an unknown reason.'

        def note(m):
            try: log.write(m + '\n'); log.flush()
            except Exception: pass                                  # no log (yet), or no space for it

        def write(m): note(m); self.logged.emit(m)
        try:
            import full_build as FB
            prepare_work(a, FB); log = open(os.path.join(a.work, 'setup_log.txt'), 'w', encoding='utf-8'); self.logfile = log.name
            FB.Build(a, log=write, progress=self.progressed.emit).go()
            if os.path.lexists(iso): raise FB.BuildError('%s appeared while the game was being made. Move or rename it, then press Install again.' % iso)
            os.rename(a.out + '.iso', iso); why = None
        except Exception as e:
            why = str(e) if type(e).__name__ == 'BuildError' else '%s: %s' % (type(e).__name__, e); note(traceback.format_exc()); note('FAILED: ' + why)
        finally:
            try: log.close()
            except Exception: pass
            try:
                if why is None: remove_work(a.work)
            finally: self.finished.emit(why)

    def on_log(self, m):
        lines = [x.strip() for x in m.splitlines() if x.strip()]
        if not lines or not self.busy: return
        s = lines[-1]
        if s.startswith('>> '):                           # a command: the script's name says enough here
            s = 'Running ' + next((os.path.basename(x) for x in s.replace('\\', '/').split(' ') if x.endswith('.py')), 'a build tool')
        self.say(s.strip('= '))

    def on_progress(self, frac, text):
        self.bar.setValue(int(frac * 1000)); self.step = text.split(':')[0] if text.startswith('Step ') else ''; self.tick()
        if not self.step: self.say(text)

    def tick(self):
        s = int(time.time() - self.started); self.steplab.setText(('%s  ·  ' % self.step if self.step else '') + '%d:%02d' % divmod(s, 60))

    def on_finished(self, why):
        self.busy = False; self.clock.stop(); self.go.setText('Install'); self.refresh()
        if why is None:
            self.foot.hide()                              # progress and Install give way to the green panel
            self.show_note('done', 'Your game is ready: <u>%s</u>. Open it in PPSSPP, or copy it to the ISO folder on the memory stick of a PSP with '
                           'custom firmware.' % ISO, 'Show game', self.out)
        else:
            self.say('Stopped.', C['error']); short = why.strip().splitlines()
            self.show_note('alert', '\n'.join(short[:3])[:400], 'Open log' if self.logfile else 'OK', self.logfile or '')
        QApplication.alert(self)

    def show_note(self, state, text, button='', path=''):
        self.note_icon.set(state); self.note.setText(text)
        self.note.setTextFormat(Qt.TextFormat.RichText if state == 'done' else Qt.TextFormat.PlainText)    # errors hold paths: never as markup
        self.note_btn.setText(button); self.note_btn.setVisible(bool(button)); self.note_path = path
        restyle(self.notice, alert=state == 'alert', done=state == 'done')
        for w in (self.note, self.note_btn): restyle(w)
        self.notice.show(); self.fit()
        if state == 'alert': self.notice.shake()

    def alert(self, path, why):
        """A dropped file or folder that cannot be used: added to the red panel, which names every one of this drop."""
        self.alerts.append('%s: %s' % (os.path.basename(path) or path, why)); more = len(self.alerts) - 4
        self.show_note('alert', '\n'.join(self.alerts[:4] + (['and %d more' % more] if more > 0 else [])), 'OK')

    def note_action(self):
        if self.note_path: QDesktopServices.openUrl(QUrl.fromLocalFile(self.note_path))
        else: self.hide_notice()

    def fit(self, gone=False):
        """Grow the window if a longer message no longer fits, as far as the screen allows, and back when it is gone. A
        size the player gave it stays."""
        if self.isMaximized() or self.isFullScreen() or (gone and not self.grown): return
        self.set_compact(self.full > self.room())
        need = self.need(); was = self.height() - self.grown
        h = max(was, min(need, self.room()))
        if h == self.height(): return
        self.fitting = True; self.resize(self.width(), h); self.fitting = False; self.grown = h - was
        low = self.frameGeometry().bottom() - self.area().bottom()                # it grows downwards: keep Install on the screen
        if low > 0: self.move(self.x(), max(self.area().top(), self.y() - low))

    def resizeEvent(self, e):
        if not self.fitting: self.grown = 0
        super().resizeEvent(e)

    def showEvent(self, e):
        super().showEvent(e)
        h = self.windowHandle()
        if h and not getattr(self, 'watching', False):
            self.watching = True; h.screenChanged.connect(self.watch_screen); self.watch_screen(h.screen())

    def watch_screen(self, screen):
        """Follow the screen the window is on: moved to another one, or this one's usable area changed (its scaling, the
        taskbar)."""
        old = getattr(self, 'watched', None)
        if old is not None:
            try: old.availableGeometryChanged.disconnect(self.on_area)
            except (RuntimeError, TypeError): pass
        self.watched = screen
        if screen is not None: screen.availableGeometryChanged.connect(self.on_area)
        if old is not None: self.on_screen()

    def on_area(self, _=None): self.on_screen()

    def on_screen(self):
        """The screen changed: the spacing for it, and no taller than it (a maximized or full-screen window is left as it is)."""
        self.set_compact(self.full > self.room())
        if self.height() > self.room() and not (self.isMaximized() or self.isFullScreen()): self.resize(self.width(), max(self.minimumHeight(), self.room()))

    def area(self): return (self.screen() or QApplication.primaryScreen()).availableGeometry()

    def room(self):
        """The height this screen has for the window, without its title bar."""
        return self.area().height() - 40

    def show_legal(self):
        d = Legal(self); d.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose); d.show(); return d

    def show_focus(self, old, new):
        if new is not None and self.body.isAncestorOf(new): self.scroll.ensureWidgetVisible(new)    # Qt does not when it comes from outside

    def hide_notice(self): self.alerts = []; self.notice.hide(); self.fit(gone=True)

    def closeEvent(self, e):
        if self.busy:
            b = QMessageBox(self); b.setWindowTitle('Setup'); b.setText('The game is still being made. Stop and close Setup?')
            stop = b.addButton('Stop and close', QMessageBox.ButtonRole.DestructiveRole); keep = b.addButton('Keep going', QMessageBox.ButtonRole.RejectRole)
            b.setDefaultButton(keep); b.setEscapeButton(keep); b.exec()
            if b.clickedButton() is not stop: e.ignore(); return
            try:
                if self.busy: stop_children()
            except Exception: traceback.print_exc()       # close in any case
        e.accept()


MARK = 'setup_version.txt'


def remove_work(work):
    """Delete a work folder of ours. Its marker is emptied first (what is left over must never be resumed) and deleted
    last (it must still be known as ours)."""
    import full_build as FB                              # read-only files (copied from a disc on Windows) are deleted too
    try:
        with open(os.path.join(work, MARK), 'w'): pass
        for n in os.listdir(work):
            p = os.path.join(work, n)
            if n == MARK: continue
            if os.path.isdir(p) and not os.path.islink(p): shutil.rmtree(p, onerror=FB.rm_readonly)
            else: os.remove(p)
        os.remove(os.path.join(work, MARK)); os.rmdir(work)
    except OSError: pass


def prepare_work(a, FB):
    """The work folder: new, or left by a failed build of this very Setup from the same discs (then the finished stages
    are kept). Any other one of ours is started afresh: its finished stages hold another version or another disc."""
    h = hashlib.sha256(); work = a.work
    for rel in FB.CODE + FB.CODE_FILES + ['tools/full_build.py', 'tools/release_data']:
        top = os.path.join(FB.PROJ, *rel.split('/'))
        for p in [top] if os.path.isfile(top) else sorted(os.path.join(d, n) for d, _, fn in os.walk(top) for n in fn if '__pycache__' not in d):
            with open(p, 'rb') as f: h.update(f.read())
    for slot in ORDER:                                   # each disc: its image, or the files of its folder the build checks
        d = getattr(a, slot); fs = [FB.find(d, r) for r in FB.DISCS[slot]['files']] if os.path.isdir(d) else [d]
        h.update(repr([d] + [(os.path.getsize(p), os.stat(p).st_mtime_ns) for p in fs if p]).encode())
        if FB.inside(d, work): raise FB.BuildError('%s is in the folder Setup uses for its work files. Move it somewhere else, then choose it again.' % d)
    mark = os.path.join(work, MARK); me = h.hexdigest(); old = None
    if os.path.isfile(mark):
        with open(mark, encoding='utf-8') as f: old = f.read()
    elif os.path.isdir(work) and os.listdir(work): raise FB.BuildError('%s is in the way: Setup needs this folder for its work files. Move or rename it.' % work)
    if old is not None and old != me:
        remove_work(work)
        if os.path.isdir(work): raise FB.BuildError('%s is left from an earlier try and cannot be deleted. Delete it, then press Install again.' % work)
    os.makedirs(work, exist_ok=True); free = shutil.disk_usage(work).free
    if old != me and free < NEED_GB << 30:
        os.rmdir(work); raise FB.BuildError('The build needs about %d GB free on this drive (%.1f GB are free). Free some space or choose another drive.' % (NEED_GB, free / 2 ** 30))
    with open(mark, 'w', encoding='utf-8') as f: f.write(me)


def stop_children():
    """End the build scripts this Setup started, with their own workers (they would go on writing after it closed)."""
    import full_build, workers                            # full_build: where workers.py is found
    workers.stop()                                        # the build thread must not start them again
    if os.name == 'nt':                                   # Windows reuses process ids: a child must be younger than its parent
        cmd = ['powershell', '-NoProfile', '-Command', 'Get-CimInstance Win32_Process | ForEach-Object { if ($_.CreationDate) '
               '{ "$($_.ProcessId) $($_.ParentProcessId) $($_.CreationDate.Ticks)" } }']
        try: out = subprocess.run(cmd, capture_output=True, text=True, creationflags=0x08000000, timeout=20).stdout
        except (OSError, subprocess.SubprocessError): out = ''
        if not out.strip():                               # no PowerShell: the whole tree, this closing window included
            subprocess.run(['taskkill', '/F', '/T', '/PID', str(os.getpid())], creationflags=0x08000000); return
    else: out = subprocess.run(['ps', '-axo', 'pid=,ppid='], capture_output=True, text=True).stdout
    kids = {}; born = {}
    for ln in out.splitlines():
        v = [int(x) for x in ln.split()]
        if len(v) >= 2: kids.setdefault(v[1], []).append(v[0]); born[v[0]] = v[2] if len(v) > 2 else 0
    todo = [os.getpid()]
    for pid in todo:                                      # grows: every process brings its own children
        todo += [k for k in kids.get(pid, []) if born[k] >= born.get(pid, 0) and k not in todo]
    for pid in todo[1:]:
        try: os.kill(pid, signal.SIGTERM)                 # on Windows this ends the process at once
        except OSError: pass


def make_app():
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName(TITLE); app.setStyle('Fusion'); app.styleHints().setColorScheme(Qt.ColorScheme.Dark)   # the window frame too
    app.setStyleSheet(QSS); return app


def run():
    app = make_app(); w = Window(); w.show(); return app.exec()
