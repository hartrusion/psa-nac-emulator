# SPDX-License-Identifier: GPL-3.0-or-later
"""The controls of the Opel / Vauxhall Corsa F: a strip of buttons under the screen and, below it, the climate unit.

Laid out after photos of a real car and drawn here (no Opel picture). Between the combustion car and the electric one
only the first button after the volume knob differs. Hazard lights and door locking, at the ends of the real strip, are
left out.
"""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

import signals
from front_panel import FrontPanel, Key, Knob, icon

# (key, label, text on it or None for an icon), left and right of the volume knob
LEFT = (("media", "Audio", "AUDIO"), ("nav", "Navigation", "NAV"), ("phone", "Phone", None))
RIGHT = (("apps", "Applications", None), ("vehicle", "Vehicle", None))
WIDTH = 900                     # the real proportions: wider, the strips would only get longer
WHITE, DIMMED, OFF = QColor("#e8ebf0"), QColor("#565c66"), QColor("#30343b")
AMBER = QColor("#ffae42")
COLD, HOT = QColor("#2f7df0"), QColor("#f04a30")

CLIMATE_FRAME = 0x350
TEMPERATURE, BLOWER = 645, 650                  # its signals
SEATS = {"seat_left": 655, "seat_right": 654}
BLOWER_LEVEL_0 = 1                              # value of BLOWER for "off"; 0 is the automatic mode, which has no level
BLOWER_LEVELS = 8
SEAT_LEVELS = 3


def ink(control):
    """The colour of what is printed on a control."""
    if control.isEnabled():
        return WHITE
    return DIMMED


def light(p, centre, on):
    """The small lamp of a key."""
    p.setPen(Qt.NoPen)
    if on:
        p.setBrush(AMBER)
    else:
        p.setBrush(OFF)
    p.drawEllipse(centre, 2.5, 2.5)


def write(p, rect, text, size, weight=QFont.DemiBold):
    p.setFont(QFont("Sans", size, weight))
    p.drawText(rect, Qt.AlignCenter, text)


def corsa_icon(p, name, c, r):
    """Draws the icon `name` centred on c, of half-size r, with the current pen: those the 508 draws otherwise."""
    def pt(a, b):
        return QPointF(c.x() + a * r, c.y() + b * r)

    def box(a, b, d, e):
        return QRectF(pt(a, b), pt(d, e))

    def lines(*xy):
        p.drawPolyline(QPolygonF([pt(a, b) for a, b in xy]))

    if name == "energy":                        # an "e" that ends in the arrow of a circuit
        p.drawArc(box(-.6, -.6, .6, .6), 0, 300 * 16)
        lines((-.3, 0), (.6, 0))
        lines((.02, .62), (.34, .5), (.42, .82))
    elif name == "vehicle":                     # seen from the front
        lines((-.62, -.1), (-.42, -.6), (.42, -.6), (.62, -.1))
        p.drawRoundedRect(box(-.85, -.1, .85, .5), r * .18, r * .18)
        lines((-.7, .5), (-.7, .75), (-.45, .75), (-.45, .5))
        lines((.7, .5), (.7, .75), (.45, .75), (.45, .5))
        lines((-.3, .2), (.3, .2))
        for side in (-.58, .58):
            p.drawEllipse(pt(side, .18), r * .1, r * .1)
    elif name == "recirc":                      # the car from the side, the air turning inside
        body = QPainterPath(pt(-1, .4))
        body.lineTo(pt(-1, .05))
        body.quadTo(pt(-.95, -.1), pt(-.6, -.15))
        body.quadTo(pt(-.3, -.6), pt(.05, -.6))
        body.quadTo(pt(.5, -.6), pt(.75, -.12))
        body.quadTo(pt(1, -.05), pt(1, .4))
        body.closeSubpath()
        p.drawPath(body)
        for side in (-.55, .55):
            p.drawEllipse(pt(side, .42), r * .17, r * .17)
        p.drawArc(box(-.25, -.35, .25, .1), -90 * 16, 250 * 16)
        lines((.1, -.02), (-.05, .1), (.1, .22))
    elif name in ("seat_left", "seat_right"):   # each faces the middle of the car
        side = 1
        if name == "seat_right":
            side = -1
        lines(*[(side * a, b) for a, b in ((-.75, -.8), (-.5, .35), (.55, .35), (.6, .65), (-.6, .65), (-.95, -.75),
                                           (-.75, -.8))])
        for a in (-.2, .1, .4):
            wave = QPainterPath(pt(side * a, .15))
            wave.cubicTo(pt(side * (a - .2), -.1), pt(side * (a + .2), -.3), pt(side * a, -.55))
            p.drawPath(wave)
    elif name == "fan":
        for k in range(4):
            angle = math.radians(k * 90 + 20)
            p.drawEllipse(pt(.45 * math.cos(angle), .45 * math.sin(angle)), r * .34, r * .34)
    else:
        icon(p, name, c, r)


class StripKey(Key):
    """A button of the strip under the screen, with a text or an icon."""

    def __init__(self, bus, key_id, label, text):
        super().__init__(bus, key_id, label)
        self.text_shown = text
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(40)
        self.setMinimumWidth(60)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        face = QLinearGradient(0, 0, 0, h)
        top, bottom = "#43474e", "#24272c"
        if self.isDown():
            top, bottom = "#24272c", "#3a3e45"
        face.setColorAt(0, QColor(top))
        face.setColorAt(1, QColor(bottom))
        p.setPen(Qt.NoPen)
        p.setBrush(face)
        p.drawRoundedRect(QRectF(.5, 0, w - 1, h), 3, 3)
        p.setBrush(QColor("#9aa0a9"))           # the chrome line along the strip
        p.drawRect(QRectF(0, 0, w, 1.5))
        p.setPen(QPen(ink(self), 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        if self.text_shown:
            write(p, self.rect(), self.text_shown, 10)
        else:
            corsa_icon(p, self.key_id, QPointF(w / 2, h / 2 + 1), 11)


class UnitKey(Key):
    """A key of the climate unit: its lamp, its icon, and a word below it or none."""

    def __init__(self, bus, key_id, label, drawing, word=""):
        super().__init__(bus, key_id, label)
        self.drawing, self.word = drawing, word
        self.setFixedSize(66, 48)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        if self.isDown():
            p.fillRect(self.rect(), QColor(255, 255, 255, 25))
        light(p, QPointF(w / 2, 5), self.led)
        p.setPen(QPen(ink(self), 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        if self.word:
            corsa_icon(p, self.drawing, QPointF(w / 2, 21), 11)
            write(p, QRectF(0, h - 16, w, 14), self.word, 7)
        else:
            corsa_icon(p, self.drawing, QPointF(w / 2, 27), 15)


class SeatKey(Key):
    """The heating of a seat, with its level."""

    def __init__(self, bus, key_id, label):
        super().__init__(bus, key_id, label)
        self.level = 0
        self.setFixedSize(46, 42)

    def set_level(self, level):
        if level != self.level:
            self.level = level
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        if self.isDown():
            p.fillRect(self.rect(), QColor(255, 255, 255, 25))
        p.setPen(QPen(ink(self), 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        corsa_icon(p, self.key_id, QPointF(w / 2, 16), 12)
        p.setPen(Qt.NoPen)
        for k in range(SEAT_LEVELS):
            if k < self.level:
                p.setBrush(AMBER)
            else:
                p.setBrush(OFF)
            p.drawRect(QRectF(w / 2 - 14 + k * 10, 34, 8, 3))


class CorsaKnob(Knob):
    """A knob of the strip or of the climate unit: what it says does not turn, only the ring around it does."""

    def __init__(self, bus, press_id, turn_id, label, size, face, lamp=False, scale=False):
        super().__init__(bus, press_id, turn_id, label, size)
        self.face, self.lamp, self.scale = face, lamp, scale        # scale: the blue and the red arc

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c, r = QPointF(self.width() / 2, self.height() / 2), self.width() / 2 - 1
        chrome = QLinearGradient(0, 0, self.width(), self.height())
        for stop, colour in ((0, "#f2f4f7"), (.45, "#7b8089"), (.6, "#c9cdd3"), (1, "#4a4e56")):
            chrome.setColorAt(stop, QColor(colour))
        p.setPen(Qt.NoPen)
        p.setBrush(chrome)
        p.drawEllipse(c, r, r)
        p.setPen(QPen(QColor(20, 22, 26, 170), 1))
        for k in range(36):                     # the grip, so that turning shows
            a = math.radians(self.angle + k * 10)
            along = QPointF(math.cos(a), math.sin(a))
            p.drawLine(c + along * (r - 3), c + along * r)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#1b1d21"))
        p.drawEllipse(c, r - 5, r - 5)
        if self.scale:
            arc = QRectF(c.x() - r + 11, c.y() - r + 11, 2 * r - 22, 2 * r - 22)
            for start, colour in ((125, COLD), (5, HOT)):
                p.setPen(QPen(colour, 3, Qt.SolidLine, Qt.FlatCap))
                p.drawArc(arc, start * 16, 50 * 16)
        if self.lamp:
            light(p, QPointF(c.x(), c.y() - r * .45), self.led)
        p.setPen(QPen(ink(self), 2, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        if self.face:
            write(p, self.rect(), self.face, 8)
        else:                                   # the volume knob: on / off
            p.drawArc(QRectF(c.x() - 8, c.y() - 8, 16, 16), 120 * 16, 300 * 16)
            p.drawLine(c + QPointF(0, -10), c + QPointF(0, -2))


class ClimateUnit(QWidget):
    """The climate unit: its keys and knobs, the level of the blower around the middle knob, the temperature."""
    HEIGHT = 92
    SPLIT = 42                  # glossy and black above, the keys below
    # middle of each control: share of the width, height
    PLACES = {"seat_left": (.05, 22), "climate": (.165, 45), "clim_max": (.315, 67), "defrost_rear": (.41, 67),
              "clim_auto": (.51, 59), "recirc": (.70, 67), "clim_ac": (.835, 45), "seat_right": (.95, 22)}
    EDGES = (.20, .363, .51, .637, .80)         # between the keys; two of them are blank in the car too
    BLOWER_RADIUS, BLOWER_FROM, BLOWER_TO = 41, 142, 38         # of the bars, in pixels and degrees

    def __init__(self, panel, bus):
        super().__init__()
        self.temperature, self.blower = None, None                  # None until the car says it
        self.seats = {key_id: SeatKey(bus, key_id, label) for key_id, label in
                      (("seat_left", "Seat heating, left"), ("seat_right", "Seat heating, right"))}
        controls = {
            **self.seats,
            "climate": CorsaKnob(bus, "climate", "clim_temp", "Temperature / climate page", 74, "MENU", scale=True),
            "clim_ac": CorsaKnob(bus, "clim_ac", "clim_temp", "Temperature / A/C", 74, "A/C", lamp=True, scale=True),
            "clim_auto": CorsaKnob(bus, "clim_auto", "clim_fan", "Blower / automatic climate", 58, "AUTO", lamp=True),
            "clim_max": UnitKey(bus, "clim_max", "Windscreen demist", "defrost_front", "MAX"),
            "defrost_rear": UnitKey(bus, "defrost_rear", "Rear window heating", "defrost_rear", "REAR"),
            "recirc": UnitKey(bus, "recirc", "Recirculation", "recirc"),
        }
        self.placed = {key_id: panel.add(key_id, control) for key_id, control in controls.items()}
        for control in self.placed.values():
            control.setParent(self)
            control.setAttribute(Qt.WA_NoSystemBackground)          # the unit shows around the round ones
            control.setStyleSheet("background: transparent")
        self.setFixedHeight(self.HEIGHT)
        self.setMinimumWidth(600)
        self.setMaximumWidth(WIDTH)

    def resizeEvent(self, _):
        for key_id, (share, y) in self.PLACES.items():
            control = self.placed[key_id]
            control.move(round(self.width() * share - control.width() / 2), round(y - control.height() / 2))

    def show_state(self, values):
        """`values`: {signal number: value} of CLIMATE_FRAME."""
        self.temperature, self.blower = values.get(TEMPERATURE), values.get(BLOWER)
        for key_id, sid in SEATS.items():
            self.seats[key_id].set_level(values.get(sid, 0))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.HEIGHT
        outline = QPainterPath(QPointF(2, 6))
        outline.quadTo(w / 2, -4, w - 2, 6)
        outline.lineTo(w - 6, h * .6)
        outline.quadTo(w - 14, h - 6, w * .9, h - 4)
        outline.quadTo(w / 2, h + 1, w * .1, h - 4)
        outline.quadTo(14, h - 6, 6, h * .6)
        outline.closeSubpath()
        gloss = QLinearGradient(0, 0, 0, h)
        for stop, colour in ((0, "#23262b"), (self.SPLIT / h, "#08090b"), (self.SPLIT / h + .01, "#34373d"),
                             (1, "#202328")):
            gloss.setColorAt(stop, QColor(colour))
        p.setPen(QPen(QColor("#6d727b"), 1))
        p.setBrush(gloss)
        p.drawPath(outline)
        p.setPen(QPen(QColor("#0c0d10"), 1.5))
        for share in self.EDGES:
            p.drawLine(QPointF(w * share, self.SPLIT), QPointF(w * share, h - 4))

        share, y = self.PLACES["clim_auto"]
        knob = QPointF(w * share, y)
        pen = QPen(WHITE, 4, Qt.SolidLine, Qt.FlatCap)
        step = (self.BLOWER_FROM - self.BLOWER_TO) / BLOWER_LEVELS
        ring = QRectF(knob.x() - self.BLOWER_RADIUS, knob.y() - self.BLOWER_RADIUS,
                      2 * self.BLOWER_RADIUS, 2 * self.BLOWER_RADIUS)
        for k in range(BLOWER_LEVELS):
            if self.blower is not None and k < self.blower - BLOWER_LEVEL_0:
                pen.setColor(WHITE)
            else:
                pen.setColor(OFF)
            p.setPen(pen)
            p.drawArc(ring, round((self.BLOWER_FROM - k * step - 1.5) * 16), round(-(step - 3) * 16))
        if self.blower == BLOWER_LEVEL_0:
            p.setPen(AMBER)
        else:
            p.setPen(WHITE)
        write(p, QRectF(knob.x() - 76, 23, 34, 14), "OFF", 8)
        p.setPen(Qt.NoPen)
        p.setBrush(WHITE)
        corsa_icon(p, "fan", QPointF(knob.x() + 52, 30), 7)

        if self.temperature is not None and self.temperature < len(signals.OFFSETS):
            p.setPen(WHITE)
            # whole degrees as in the car; the NAC's own keys also stop at halves
            shown = signals.degrees(self.temperature).removesuffix(" °C").removesuffix(".0")
            write(p, QRectF(w * .66 - 30, 9, 60, 26), shown, 17, QFont.Bold)


class CorsaPanel(FrontPanel):
    """The combustion car. What the SET button opens is read in the NAC (page of the settings)."""
    FIRST_RIGHT = ("settings", "Settings", "SET")

    def __init__(self, bus):
        super().__init__(bus)
        column = QVBoxLayout(self.bottom)
        column.setContentsMargins(0, 0, 0, 0)
        strip = QWidget()
        strip.setMaximumWidth(WIDTH)
        row = QHBoxLayout(strip)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        for entry in LEFT:
            row.addWidget(self.add(entry[0], StripKey(bus, *entry)), 1)
        row.addWidget(self.add("volume", CorsaKnob(bus, "volume", "volume", "Volume", 60, "")))
        for entry in (self.FIRST_RIGHT, *RIGHT):
            row.addWidget(self.add(entry[0], StripKey(bus, *entry)), 1)
        self.climate = ClimateUnit(self, bus)
        for widget in (strip, self.climate):
            centred = QHBoxLayout()             # takes the width it can have, then stays in the middle
            centred.addStretch(1)
            centred.addWidget(widget, 1000)
            centred.addStretch(1)
            column.addLayout(centred)
        column.addLayout(self.wheel_strip())

    def on_frame(self, way, can_id, data):
        super().on_frame(way, can_id, data)
        if way == "rx" and can_id == CLIMATE_FRAME:
            self.climate.show_state({sid: value for sid, _, value, _ in self.table.decode(way, can_id, data)})


class ElectricCorsaPanel(CorsaPanel):
    """The Corsa-e: a button for the energy page in the place of SET."""
    FIRST_RIGHT = ("energy", "Energy", None)
