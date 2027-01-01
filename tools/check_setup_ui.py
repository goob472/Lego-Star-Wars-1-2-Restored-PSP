"""Checks of the Setup's disc recognition and window (#185), without game data or a visible window.

    python tools/check_setup_ui.py [--shots DIR]      (needs PySide6-Essentials; the same on Windows and macOS)

Small made-up discs (a PARAM.SFO or SYSTEM.CNF, nothing else) stand for every release in discid.KNOWN. --shots also
saves a picture of the window in each state, to compare Windows with macOS. Prints PASS / WRONG per check and RESULT.
"""
import argparse
import contextlib
import io
import os
import shutil
import struct
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE]
import discid                                        # noqa: E402
import mkiso                                         # noqa: E402
import setup_ui as U                                 # noqa: E402
from PySide6.QtCore import QEvent, QMimeData, QPoint, QPointF, Qt, QUrl      # noqa: E402
from PySide6.QtGui import QDragEnterEvent, QDragLeaveEvent, QDropEvent                 # noqa: E402

bad = []


def check(name, ok, got=''):
    print('%s  %s%s' % ('PASS ' if ok else 'WRONG', name, '' if ok else '  (got %r)' % (got,)))
    if not ok: bad.append(name)


def sfo(**kv):
    keys = b''; data = b''; idx = b''
    for k in sorted(kv):
        v = kv[k].encode() + b'\0'; idx += struct.pack('<HHIII', len(keys), 0x204, len(v), len(v), len(data)); keys += k.encode() + b'\0'; data += v
    ks = 20 + len(idx); keys += bytes(-len(keys) % 4)
    return struct.pack('<4sIIII', b'\0PSF', 0x101, ks, ks + len(keys), len(kv)) + idx + keys + data


def disc(top, name, serial, ver, title='LEGO Star Wars II'):
    """An extracted folder and an .iso of a made-up disc; returns both paths."""
    d = os.path.join(top, name)
    if serial[0] == 'U':
        os.makedirs(os.path.join(d, 'PSP_GAME'))
        with open(os.path.join(d, 'PSP_GAME', 'PARAM.SFO'), 'wb') as f: f.write(sfo(DISC_ID=serial.replace('-', ''), DISC_VERSION=ver, TITLE=title))
    else:
        os.makedirs(d)
        with open(os.path.join(d, 'SYSTEM.CNF'), 'w', newline='') as f:
            f.write('BOOT2 = cdrom0:\\%s_%s.%s;1\r\nVER = %s\r\nVMODE = NTSC\r\n' % (serial[:4], serial[5:8], serial[8:], ver))
    mkiso.make(d, d + '.iso'); return d, d + '.iso'


def contrast(a, b):
    def lum(c):
        v = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]; v = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in v]
        return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]
    x, y = sorted((lum(a), lum(b)), reverse=True); return (x + .05) / (y + .05)


def check_discs(top):
    good = {}
    for serial, (slot, region) in discid.KNOWN.items():
        need = discid.NEED[slot]; first = serial == need[3]; ours = first or (serial, '1.00') in discid.ALSO.get(slot, {})
        for kind, p in zip(('folder', 'image'), disc(top, 'k_' + serial, serial, '1.01' if first else '1.00')):
            d = discid.identify(p)
            check('%s %s: %s' % (serial, kind, 'supported' if ours else 'refused, names the needed release'),
                  (d.slot, d.serial, d.region) == (slot, serial, region) and (d.error is None if ours else need[3] in d.error), d)
            if first and kind == 'image': good[slot] = p
    p = disc(top, 'v2', 'SLUS-21083', '2.00')[1]; d = discid.identify(p)
    check('LSW1 v2.00 (Greatest Hits) is supported', d.error is None and d.slot == 'lsw1_ps2' and d.version == '2.00', d)
    p = disc(top, 'v3', 'SLUS-21083', '3.00')[1]; d = discid.identify(p)
    check('another version is refused, names what is taken', bool(d.error) and all(x in d.error for x in ('3.00', '1.01', '2.00', 'SLES-53194')), d)
    d = discid.identify(good['lsw1_ps2'], 'lsw2_ps2'); check('a supported disc in the wrong row is refused', bool(d.error) and 'SLUS-21409' in d.error, d)
    other = disc(top, 'other', 'SLUS-20001', '1.00')[1]; d = discid.identify(other); check('another game is refused', d.slot is None and 'SLUS-20001' in d.error, d)
    own = disc(top, 'own', 'ULUS-10155', '1.01', 'LEGO Star Wars I+II: The Video Game')[1]; d = discid.identify(own)
    check('the finished game is not taken for the original disc', bool(d.error) and 'finished game' in d.error, d)
    part = os.path.join(top, 'part'); os.makedirs(part); open(os.path.join(part, 'slus_210.83'), 'wb').close(); d = discid.identify(part)
    check('a folder with only the files the build reads is accepted', d.slot == 'lsw1_ps2' and d.error is None, d)
    junk = os.path.join(top, 'notes.iso')
    with open(junk, 'wb') as f: f.write(b'x' * 100000)
    for what, p in (('junk file', junk), ('empty folder', tempfile.mkdtemp(dir=top)), ('missing path', os.path.join(top, 'nope'))):
        d = discid.identify(p); check('%s: a reason, no crash' % what, d.slot is None and bool(d.error), d)
    return good, other


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0]); ap.add_argument('--shots'); a = ap.parse_args()
    top = os.path.realpath(tempfile.mkdtemp(prefix='setup_ui_')); app = U.make_app()
    good, other = check_discs(top)

    def wait(cond, sec=10):
        t = time.time()
        while time.time() - t < sec and not cond(): app.processEvents(); time.sleep(.005)
        app.processEvents(); return cond()

    def shot(w, name):
        if not a.shots: return
        os.makedirs(a.shots, exist_ok=True)
        for _ in range(5): app.processEvents()
        w.grab().save(os.path.join(a.shots, name + '.png'))

    def window():
        w = U.Window(); w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen); w.show(); return w

    def drop(w, paths, at=None):
        m = QMimeData(); m.setUrls([QUrl.fromLocalFile(p) for p in paths]); n = w.jobs
        e = QDropEvent(QPointF(at or QPoint(20, 20)), Qt.DropAction.CopyAction, m, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QEvent.Type.Drop)
        w.dropEvent(e); return w.jobs - n

    for fg, bg, least in [(f, b, 7) for f in ('text', 'muted') for b in ('bg', 'card', 'raised')] + [('error', 'card', 7), ('error', 'bg', 7), ('on_accent', 'accent', 7),
                          ('on_accent', 'accent_hi', 7), ('on_accent', 'accent_lo', 7), ('on_ok', 'ok', 7), ('ok', 'bg', 7), ('on_error', 'error', 7), ('error', 'raised', 3), ('outline', 'card', 3), ('outline', 'bg', 3), ('outline', 'raised', 3), ('accent', 'raised', 3)]:
        r = contrast(U.C[fg], U.C[bg]); check('contrast %s on %s at least %d:1' % (fg, bg, least), r >= least, round(r, 2))

    iso = U.ISO; save = os.path.join(top, 'save'); os.makedirs(save); open(os.path.join(save, 'holiday.jpg'), 'wb').close()
    w = window(); d = w.show_legal(); app.processEvents(); got = {n: t for n, _, t in d.items}
    check('Legal and licenses: a modal window with a real text for every part', d.isModal() and d.text.toPlainText().startswith('AN UNOFFICIAL FAN PROJECT')
          and all(len(t) > 1000 for t in got.values()), {n: len(t) for n, t in got.items()})
    for n, must in (('About this project', ('not affiliated', "Traveller's Tales", 'Lucasfilm Ltd.', 'The LEGO Group', 'Sony Interactive', 'LucasArts and TT Games Publishing', 'for your own use', 'Wheels56', 'MIT License', 'WITHOUT WARRANTY')), ('Qt and PySide6', ('LESSER GENERAL PUBLIC LICENSE', 'Source code:', 'TERMS AND CONDITIONS', 'PCRE2', 'HarfBuzz', 'FreeType', 'md4c', 'libpng', 'WebP', 'UNICODE LICENSE V3', 'LCS/Telegraphics')),
                    ('FFmpeg', ('Source: https://', 'GENERAL PUBLIC LICENSE')), ('atracdenc', ('changes made by this project', 'LESSER GENERAL PUBLIC', 'Mark Borgerding', 'Daniil Cherednik', 'Todd C. Miller', 'NetBSD')), ('Python', ('PYTHON SOFTWARE FOUNDATION LICENSE VERSION 2', 'OpenSSL', 'libmpdec')),
                    ('NumPy', ('NumPy Developers',)), ('Pillow', ('Secret Labs', 'LIBPNG')), ('Zstandard', ('Meta Platforms',)), ('PPSSPP table', ('version 2 or later', 'allegrex_check.py', 'TERMS AND CONDITIONS')), ('PyInstaller', ('Bootloader Exception',))):
        check('licence text: %s' % n, not [m for m in must if m.lower() not in got.get(n, '').lower()], [m for m in must if m.lower() not in got.get(n, '').lower()])
    shot(d, '11_legal'); d.list.setCurrentRow(1); check('choosing a part shows its text', 'PySide6' in d.text.toPlainText()[:200]); d.close()
    shot(w, '1_start'); b = w.legal.mapTo(w, w.legal.rect().center()); check('the link is in a thin footer at the bottom left', b.x() < 120 and b.y() > w.height() - 36 and w.footer.height() <= 36, (b, w.footer.height())); check('Install is off without discs', not w.go.isEnabled())
    check('the file name has the version', iso == 'LSW1-2 Restored PSP v%s.iso' % U.VERSION, iso)
    check('the window names every disc image format it reads', all(x in U.FORMATS for x in U.discimg.EXTS), U.FORMATS)
    check('no folder is chosen at the start', w.out == '' and 'Choose a folder' in w.outline.text(), w.outline.text())
    drop(w, list(good.values()) + [other]); ok = wait(lambda: all(r.ok for r in w.rows.values()) and w.notice.isVisible())
    check('three discs and a stray dropped together: each disc in its row, the stray reported', ok and all(w.rows[s].path == p for s, p in good.items())
          and 'SLUS-20001' in w.note.text(), w.note.text())
    check('three discs but no folder: Install stays off and says why', not w.go.isEnabled() and 'where to save' in w.log.text(), w.log.text())
    drop(w, [os.path.join(top, 'k_SLES-54221.iso')]); wait(lambda: 'SLES-54221' in w.note.text())
    check('an unsupported release does not replace a good disc', w.rows['lsw2_ps2'].ok and 'SLES-54221' in w.note.text(), w.note.text())
    full = os.path.join(top, 'full'); os.makedirs(full); open(os.path.join(full, iso), 'wb').close()
    w.set_out(full); check('a folder that already has the .iso is refused', not w.go.isEnabled() and 'already has' in w.outwhy.text(), w.outwhy.text()); shot(w, '2_name_taken')
    w.set_out(os.path.join(top, 'gone')); check('a missing folder is refused', not w.go.isEnabled() and 'does not exist' in w.outwhy.text(), w.outwhy.text())
    w.set_out(save); check('a folder with other files in it is fine, the file name is given', w.go.isEnabled() and w.out == save and w.outline.text() == os.path.join(save, iso)
                                  and not w.outwhy.text(), w.outline.text()); shot(w, '2_ready')
    open(os.path.join(save, iso), 'wb').close(); w.start(); check('a file that appeared since is noticed when Install is pressed', not w.busy and 'already has' in w.outwhy.text())
    os.remove(os.path.join(save, iso)); w.set_out(save); drop(w, [full], w.outcard.geometry().center()); wait(lambda: 'extracted PS2' in w.note.text())
    check('a folder dropped on the save row is read as a disc, never as the save folder', w.out == save and 'extracted PS2' in w.note.text(), (w.out, w.note.text()))
    n = drop(w, [os.path.join(top, x) for x in ('x.cue', 'x.bin', 'x (Track 2).bin', 'x II.bin')]); check('a .cue dropped with its .bin files counts once, another .bin still counts', n == 2, n)
    b = w.minimumSizeHint(); check('everything fits the smallest window', b.width() <= 680, b.width())
    check('buttons are at least 38 and the checkbox rows at least 44 pixels high', w.outbtn.height() >= 38 and w.go.height() >= 46 and (not U.SHOW_HD or w.hd.height() >= 44),
          (w.outbtn.height(), w.go.height(), w.hd.height()))
    check('the HD textures checkbox shows only with SHOW_HD, and is off', w.hd.isVisible() == U.SHOW_HD and not w.hd.isChecked())

    def drag(w, paths, at):
        m = QMimeData(); m.setUrls([QUrl.fromLocalFile(p) for p in paths]); w.mime = m
        e = QDragEnterEvent(at, Qt.DropAction.CopyAction | Qt.DropAction.MoveAction, m, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        w.dragEnterEvent(e); return e.isAccepted() and e.dropAction() == Qt.DropAction.CopyAction

    w = window(); ok = drag(w, list(good.values()), QPoint(20, 20)); wait(lambda: w.hint.level == 1, 3); one = w.hint.grab().toImage(); shot(w, '7_drag')
    wait(lambda: False, .2); check('files held over the window: accepted as a copy, the moving hint shows over the disc rows',
                                   ok and w.hint.isVisible() and w.hint.text == 'Drop to add your 3 discs' and w.hint.grab().toImage() != one, w.hint.text)
    junk = os.path.join(top, 'notes.iso'); empty = os.path.join(top, 'New folder'); os.makedirs(empty); open(os.path.join(empty, '.DS_Store'), 'wb').close(); bads = {}
    for n, d in (('notes.txt', b'x'), ('discs.zip', b'PK'), ('blank.iso', b''), ('fake.iso', b'x' * 70000)):
        bads[n] = os.path.join(top, n); open(bads[n], 'wb').write(d)
    for held, want, red in (([empty], 'This folder is empty.', True), ([bads['notes.txt']], 'This file type is not supported.', True), ([bads['discs.zip']], 'Unpack it first', True),
                            ([empty, bads['notes.txt']], 'None of these', True), ([good['lsw1_ps2'], empty], 'add your disc  (1 other cannot', False)):
        drag(w, held, QPoint(20, 20)); wait(lambda: False, .05); check('held: %s' % want, want in w.hint.text and w.hint.bad == red, (w.hint.text, w.hint.bad))
        if held == [empty]: shot(w, '8_drag_empty')
    x = window(); all_bad = [empty] + list(bads.values()); drop(x, all_bad); wait(lambda: len(x.alerts) == 5); t = x.note.text(); at = x.notice.pos()
    check('five unusable things dropped together: one red panel with the reasons, and how many more', x.notice.property('alert') is True and t.count('\n') == 4 and 'and 1 more' in t
          and not any(r.ok for r in x.rows.values()), t)
    check('every reason is the right one', all(any(os.path.basename(p) + ': ' + why in a for a in x.alerts) for p, why in ((empty, 'This folder is empty'), (bads['notes.txt'], 'This file type'),
          (bads['discs.zip'], 'This is a compressed'), (bads['blank.iso'], 'This file is empty'), (bads['fake.iso'], 'This is not a disc image, or it is damaged'))), x.alerts)
    seen = set(); wait(lambda: seen.add(x.notice.row.contentsMargins().left()), .6); check('the red panel shakes and comes to rest', len(seen) > 4 and x.notice.row.contentsMargins().left() == 16 and x.notice.pos() == at, seen); shot(x, '9_alert')
    x.alerts.insert(0, 'long.iso: ' + 'A long reason. ' * 18); x.alert(junk, 'This folder is empty.'); app.processEvents()   # a panel taller than the room left
    seen_all = lambda *c: all(k.isVisible() and k.visibleRegion().boundingRect().height() == k.height() for k in c)
    if x.need() <= x.room():
        check('the window grew to fit the message', x.grown > 0 and not x.scroll.verticalScrollBar().isVisible(), (x.height(), x.grown))
    else:                                            # a low screen (1080p at 200%): as tall as it may be, the message and Install in full view
        check('on a low screen the window is as tall as the screen allows, the message and Install in view', x.height() == max(x.minimumHeight(), x.room()) and seen_all(x.notice, x.go)
              and x.note.height() >= x.note.heightForWidth(x.note.width()), (x.height(), x.room(), x.note.height(), x.note.heightForWidth(x.note.width())))
    tall = x.height() - x.grown
    x.note_btn.click(); check('OK closes the red panel and the window goes back to its size', not x.notice.isVisible() and x.height() == tall and x.grown == 0, x.height())
    y = window(); y.area = lambda: U.QRect(0, 0, 1280, 840); y.move(100, 140); [y.alert(p, 'This folder is empty.') for p in all_bad]; app.processEvents()
    y.rows['lsw1_ps2'].show_state('error', junk, 'x', 'x ' * 150); y.rows['lsw2_ps2'].show_state('error', junk, 'x', 'x ' * 150); y.fit(); app.processEvents()
    check('a window that grows near the bottom of the screen moves up', y.grown > 0 and y.frameGeometry().bottom() <= 840 and y.y() >= 0, y.frameGeometry())
    y.resize(740, 480); app.processEvents(); y.note_btn.click(); app.processEvents(); check("the player's own size stays when a panel closes", y.height() == 480, y.height())
    y.outbtn.setFocus(); y.show_focus(y.go, y.outbtn); app.processEvents(); r = y.outbtn.visibleRegion().boundingRect(); check('a control that gets the focus is scrolled into view', r.height() == y.outbtn.height(), r)
    z = window(); z.room = lambda: 476; z.on_screen(); z.resize(740, 476); app.processEvents()      # 1080p at 200%: 476 points for the window
    check('on a low screen (1080p at 200%) the discs, the folder and Install fit without scrolling', z.compact and not z.scroll.verticalScrollBar().isVisible()
          and seen_all(z.outbtn, z.go, *[r.btn for r in z.rows.values()]), (z.need(), z.scroll.verticalScrollBar().isVisible())); shot(z, '1_low_screen_start'); z.close()
    y = window(); y.room = lambda: 560; y.resize(740, 560)                                  # a low screen, with every message at once
    for i, (s, e) in enumerate((('lsw1_ps2', 'SLES-53194'), ('lsw2_ps2', 'SLES-54221'), ('lsw2_psp', 'ULES-00479'))):
        q = os.path.join(top, 'k_%s.iso' % e); y.on_identified(q, None, i + 1, discid.identify(q)); wait(lambda: False, .05)
    y.set_out(full); [y.alert(p, 'This folder is empty.') for p in all_bad + [junk] * 2]; wait(lambda: False, .6); shot(y, '10_low_screen')
    g = [r.geometry() for r in list(y.rows.values()) + [y.outcard]]
    check('a low screen: the window stays on it, no rows overlap, Install and OK are in view', y.height() == 560 and all(a.bottom() < b.top() for a, b in zip(g, g[1:]))
          and all(y.rect().contains(b.mapTo(y, b.rect().bottomRight())) for b in (y.go, y.note_btn)), (y.height(), g))
    x.check(empty, 'lsw1_ps2'); wait(lambda: x.rows['lsw1_ps2'].why.text()); check('an empty folder chosen with Browse is explained in its row', 'empty' in x.rows['lsw1_ps2'].why.text())
    x.check(good['lsw1_ps2'], 'lsw1_ps2'); wait(lambda: x.rows['lsw1_ps2'].ok); check('a good disc then clears the row', x.rows['lsw1_ps2'].ok and not x.rows['lsw1_ps2'].why.text())
    w.dragLeaveEvent(QDragLeaveEvent()); check('dragged away: the hint fades out and its timer stops', wait(lambda: w.hint.isHidden(), 3) and not w.hint.timer.isActive())

    w = window(); drop(w, [os.path.join(top, 'k_SLES-54221.iso')]); wait(lambda: w.rows['lsw2_ps2'].why.text())
    check('an unsupported release explains itself in its row', 'SLES-54221' in w.rows['lsw2_ps2'].why.text() and not w.go.isEnabled()); shot(w, '3_unsupported')

    import full_build as FB
    real = FB.Build
    for name, order in (('good first', (0, 1)), ('bad first', (1, 0))):    # two releases of one game in one drop
        w = window(); two = [(good['lsw2_ps2'], 1), (os.path.join(top, 'k_SLES-54221.iso'), 2)]
        for i in order: w.on_identified(two[i][0], None, two[i][1], discid.identify(two[i][0]))
        check('a supported and an unsupported release dropped together, %s: the good one stays' % name, w.rows['lsw2_ps2'].ok)
    w = window(); w.rows['lsw2_ps2'].job = 5; w.rows['lsw2_ps2'].show_state('busy', 'x', 'x'); w.on_identified('e.iso', None, 6, discid.identify(os.path.join(top, 'k_SLES-54221.iso')))
    check('a bad drop does not cancel a disc that is being read', w.rows['lsw2_ps2'].icon.state == 'busy' and len(w.alerts) == 1)
    psp = os.path.join(top, 'k_ULUS-10155'); sub = os.path.join(psp, 'PSP_GAME'); w = window(); w.set_out(sub); w.check(psp, 'lsw2_psp'); wait(lambda: w.rows['lsw2_psp'].ok)
    check('a save folder inside a disc folder is refused, also when the disc comes later', w.out == '' and 'part of one of your discs' in w.outwhy.text(), w.outwhy.text())

    seen = threading.Event()                         # the window was looked at while it builds: on a busy PC that can take a while

    class Fake:                                      # the worker, the log line and the result, without a build
        fail = None; clash = False

        def __init__(self, a, log, progress): self.a, self.log, self.progress = a, log, progress

        def go(self):
            self.progress(.7, 'Step 8 of 10: lsw1'); self.log('>> python -I /x/build_levels.py all'); self.log('first\nlast line\n'); seen.wait(30)
            if self.fail: raise FB.BuildError(self.fail)
            os.makedirs(self.a.out); open(self.a.out + '.iso', 'wb').write(b'new game')
            if self.clash: open(os.path.join(save, iso), 'wb').write(b'mine')
    FB.Build = Fake; need = U.NEED_GB; U.NEED_GB = 0; w = window(); w.set_out(save); work = os.path.join(save, U.GAME + ' (building)')
    drop(w, list(good.values())); wait(w.go.isEnabled); w.start(); wait(lambda: w.log.text() == 'last line')
    check('the log is one running line, with the step', w.log.text() == 'last line' and 'Step 8 of 10' in w.steplab.text() and not w.outbtn.isEnabled(), w.log.text()); shot(w, '4_installing'); seen.set()
    check('no drop is taken during the build, and no hint shown', drop(w, [other]) == 0 and not drag(w, [other], QPoint(20, 20)) and w.hint.isHidden()); wait(lambda: not w.busy)
    check('done: says so and offers the game', 'ready' in w.note.text() and w.note_btn.text() == 'Show game', w.note.text()); shot(w, '5_done')
    check('done: the progress bar is gone, the message is the green panel', not w.bar.isVisible() and w.notice.isVisible() and w.notice.property('done') is True)
    check('done: only the .iso is added to the folder', sorted(os.listdir(save)) == sorted([iso, 'holiday.jpg']), os.listdir(save)); os.remove(os.path.join(save, iso))
    w.set_out(save); check('done, then something is changed: Install is back', w.go.isVisible() and w.bar.isVisible() and not w.notice.isVisible() and w.bar.value() == 0)
    Fake.fail = 'not enough space\nsecond line'; w.start(); wait(lambda: not w.busy); shot(w, '6_failed')
    with open(w.logfile, encoding='utf-8') as f: t = f.read()
    check('failed: gives the reason and the whole log', not os.path.exists(os.path.join(save, iso)) and 'not enough space' in w.note.text() and w.note_btn.text() == 'Open log' and 'first\nlast line' in t and 'FAILED' in t, t)

    stage = os.path.join(work, 'stage_old.done'); open(stage, 'w').close(); w.start(); wait(lambda: not w.busy); check('a retry keeps the finished stages', os.path.exists(stage))
    open(os.path.join(work, 'setup_version.txt'), 'w').close(); w.start(); wait(lambda: not w.busy); check('stages of another Setup version are not used', not os.path.exists(stage))
    class Full:                                      # a log on a full disk
        name = 'x'

        def write(self, m=None): raise OSError(28, 'No space left on device')
        flush = close = write
    U.open = lambda p, *a, **k: Full() if p.endswith('setup_log.txt') else open(p, *a, **k)
    w.start(); check('a full disk: the window says so and does not hang', wait(lambda: not w.busy) and 'not enough space' in w.note.text(), w.note.text()); del U.open
    open(stage, 'w').close(); os.utime(good['lsw2_psp'], (1, 1)); w.start(); wait(lambda: not w.busy); check('another disc image: the stages of the old one are not used', not os.path.exists(stage))
    mine = os.path.join(work, 'my disc.iso'); shutil.copy(good['lsw2_psp'], mine); w.check(mine, 'lsw2_psp'); wait(lambda: w.rows['lsw2_psp'].ok and w.rows['lsw2_psp'].path == mine)
    w.start(); wait(lambda: not w.busy); check('a disc kept in the work folder is never deleted', os.path.exists(mine) and 'Move it somewhere else' in w.note.text(), w.note.text())
    w.check(good['lsw2_psp'], 'lsw2_psp'); wait(lambda: w.rows['lsw2_psp'].path == good['lsw2_psp'] and w.rows['lsw2_psp'].ok); os.remove(mine); w.start(); wait(lambda: not w.busy)
    stuck = os.path.join(work, 'stuck'); os.makedirs(stuck); open(stage, 'w').close(); rm = U.shutil.rmtree
    def locked(p, *a, **k):
        if p == stuck: raise PermissionError(13, 'in use')
        return rm(p, *a, **k)
    U.shutil.rmtree = locked; U.remove_work(work); U.shutil.rmtree = rm; open(stage, 'w').close(); w.start(); wait(lambda: not w.busy)
    check('a work folder that could not be deleted completely is never resumed', not os.path.exists(stage) and not os.path.exists(stuck) and 'not enough space' in w.note.text(), w.note.text())
    ro = os.path.join(work, 'ro'); os.makedirs(ro); open(os.path.join(ro, 'f'), 'w').close(); os.chmod(os.path.join(ro, 'f'), 0o444)
    Fake.fail = None; Fake.clash = True; w.start(); wait(lambda: not w.busy)
    with open(os.path.join(save, iso), 'rb') as f: check('a file that appears during the build is not replaced', f.read() == b'mine' and 'appeared' in w.note.text(), w.note.text())
    os.remove(os.path.join(save, iso)); shutil.rmtree(work, onerror=FB.rm_readonly); os.makedirs(work); open(os.path.join(work, 'thesis.txt'), 'w').close(); Fake.clash = False; w.start(); wait(lambda: not w.busy)
    check("a folder of the player's with the work folder's name is left alone", os.listdir(work) == ['thesis.txt'] and 'in the way' in w.note.text(), w.note.text())
    shutil.rmtree(work); U.NEED_GB = 1 << 20; w.start(); wait(lambda: not w.busy); U.NEED_GB = need
    check('too little space is said at once and leaves nothing behind', 'GB free' in w.note.text() and os.listdir(save) == ['holiday.jpg'], (w.note.text(), os.listdir(save)))

    class Lost:                                      # Setup --cli: no exception comes out, PyInstaller's box would wait for a click
        def __init__(self, a): pass

        def go(self): raise self.what
    FB.Build = Lost; out, err = io.StringIO(), io.StringIO(); cli = ['--lsw2-psp', 'a', '--lsw2-ps2', 'b', '--lsw1-ps2', 'c', '--out', 'd']
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err): Lost.what = RuntimeError('a process of the build stopped unexpectedly'); rc = FB.main(cli); Lost.what = MemoryError(); rc += FB.main(cli)
    check('command line: a lost worker ends with a message and exit code 1', rc == 2 and 'BUILD FAILED: a process of the build' in out.getvalue() and 'BUILD FAILED: MemoryError' in out.getvalue() and 'RuntimeError' in err.getvalue(), (rc, out.getvalue()))

    FB.Build = real; args = U.SimpleNamespace(lsw2_psp=os.path.join(top, 'k_ULES-00479.iso'), lsw2_ps2=good['lsw2_ps2'], lsw1_ps2=good['lsw1_ps2'],
                                              out=os.path.join(top, 'o'), work=os.path.join(top, 'w'), stage=None, until='discs')
    for kind in ('image', 'folder'):
        if kind == 'folder': args.lsw2_psp = args.lsw2_psp[:-4]; args.lsw2_ps2 = args.lsw2_ps2[:-4]; args.lsw1_ps2 = args.lsw1_ps2[:-4]
        try: FB.Build(args, log=lambda m: None).go(); why = ''
        except FB.BuildError as e: why = str(e)
        check('the build itself refuses an unsupported %s with the same message' % kind, 'ULES-00479' in why and 'not supported' in why, why)

    kid = U.subprocess.Popen([sys.executable, '-c', 'import subprocess,sys,time; subprocess.Popen([sys.executable,"-c","import time; time.sleep(60)"]); time.sleep(60)'])
    time.sleep(1); U.stop_children()
    try: rc = kid.wait(5)
    except U.subprocess.TimeoutExpired: rc = None; kid.kill()
    check('closing during a build ends its scripts', rc not in (None, 0), rc)

    class A: lsw2_psp = psp; lsw2_ps2 = lsw1_ps2 = save; work = os.path.join(psp, 'w'); out = os.path.join(psp, 'w', 'game')
    try: real(A).go(); why = ''
    except FB.BuildError as e: why = str(e)
    check('the build itself refuses to work inside a disc folder', 'inside the disc folder' in why and not os.path.exists(A.work), why)
    b = real.__new__(real); b.a = U.SimpleNamespace(out=os.path.join(top, 'half')); b.discs = dict(lsw2_psp=psp); b.final_eboot = lambda: 1 / 0
    for _ in range(2):                               # cut short twice: the second try must get past the marker check again
        try: b.st_assemble(); why = ''
        except Exception as e: why = type(e).__name__
    check('an assemble stage that was cut short can be run again', why == 'ZeroDivisionError', why)
    shutil.rmtree(top, ignore_errors=True)
    print('RESULT: %s' % ('ALL PASS' if not bad else '%d WRONG: %s' % (len(bad), '; '.join(bad)))); return bool(bad)


if __name__ == '__main__':
    sys.exit(main())
