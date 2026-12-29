# SPDX-License-Identifier: GPL-3.0-or-later
"""Pieces that several pages use."""
from gi.repository import Adw, GLib, Gtk, Pango

from . import layout

HOLD_MS = 120           # shorter touches may be the start of scrolling


class Key(Gtk.Button):
    """A button of the remote. A short touch sends once, holding it goes on sending."""

    def __init__(self, signal, sender, content='', css=(), touched=lambda: None):
        super().__init__(hexpand=False, css_classes=list(css))
        self.touched = touched
        name = layout.nice(signal.name)
        if content.endswith('-symbolic'):
            self.set_child(Gtk.Image(icon_name=content))
        else:
            self.set_child(Gtk.Label(label=content or name, ellipsize=Pango.EllipsizeMode.END, wrap=True, lines=3, max_width_chars=9,
                                     wrap_mode=Pango.WrapMode.WORD_CHAR, justify=Gtk.Justification.CENTER))
        self.set_tooltip_text(name)
        self.update_property([Gtk.AccessibleProperty.LABEL], [name])
        self.signal, self.sender, self.timer, self.sent = signal, sender, 0, False
        self.connect('state-flags-changed', self._state)
        self.connect('clicked', self._clicked)
        self.connect('unmap', lambda *_: self._let_go())

    def _state(self, _w, before):
        now = bool(self.get_state_flags() & Gtk.StateFlags.ACTIVE)
        if now == bool(before & Gtk.StateFlags.ACTIVE):
            return
        if now:
            self.sent = False
            self.timer = GLib.timeout_add(HOLD_MS, self._hold)
        else:
            self._let_go()

    def _hold(self):
        self.timer, self.sent = 0, True
        self.sender.press(self.signal)
        self.touched()
        return False

    def _let_go(self):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        self.sender.release(self.signal)

    def _clicked(self, _w):
        if not self.sent:
            self.sender.tap(self.signal)
            self.touched()
        self.sent = False


def page(title, body, *buttons, tag=None):
    view = Adw.ToolbarView(content=body)
    bar = Adw.HeaderBar()
    for b in buttons:
        bar.pack_end(b)
    view.add_top_bar(bar)
    p = Adw.NavigationPage(title=title, child=view)
    if tag:
        p.set_tag(tag)
    return p


def status(title, text, icon, *buttons):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, halign=Gtk.Align.CENTER)
    for b in buttons:
        box.append(b)
    return Adw.StatusPage(title=title, description=GLib.markup_escape_text(text), icon_name=icon, child=box)


def pill(text, action, *css):
    b = Gtk.Button(label=text, css_classes=['pill', *css])
    b.connect('clicked', lambda *_: action())
    return b


def row_for(title, subtitle, icon, action):
    r = Adw.ActionRow(title=GLib.markup_escape_text(title), subtitle=GLib.markup_escape_text(subtitle), activatable=True)
    r.add_prefix(Gtk.Image(icon_name=icon))
    r.add_suffix(Gtk.Image(icon_name='go-next-symbolic'))
    r.connect('activated', lambda *_: action())
    return r
