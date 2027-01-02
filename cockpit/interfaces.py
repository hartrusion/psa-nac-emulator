# SPDX-License-Identifier: GPL-3.0-or-later
"""Which controls the cockpit has around the screen: those of the car, and how to change them while it runs.

To add a car: write its FrontPanel (front_panel.py says what it must have, corsa_panel.py is an example), its keys in
keys.py if it has others, and its line in INTERFACES. The list of the window and the automatic choice follow.
"""
from typing import NamedTuple

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QVBoxLayout, QWidget

import corsa_panel
import front_panel


class Interface(NamedTuple):
    name: str                   # in the list of the window
    panel: type                 # its front_panel.FrontPanel
    models: tuple = ()          # the cars that have it, names of ../car/models.py
    electric: bool = False      # the one for an electric car


DEFAULT = "508"                 # also for a car whose controls nobody has drawn yet
INTERFACES = {
    DEFAULT: Interface("508", front_panel.Panel508),
    "corsa-f": Interface("Corsa F", corsa_panel.CorsaPanel, ("corsa-f", "corsa-e")),
    "corsa-f-electric": Interface("Corsa F (electric)", corsa_panel.ElectricCorsaPanel, ("corsa-f", "corsa-e"), True),
}


def of_car(model, electric):
    """The key in INTERFACES for a car as car_chooser.coded_car() describes it."""
    return next((key for key, i in INTERFACES.items() if model in i.models and i.electric == electric), DEFAULT)


class Controls(QWidget):
    """The places around the screen, `top` and `bottom`, with the controls of one car in them at a time."""
    page = Signal()             # a key that opens a page of the NAC was pressed

    def __init__(self, bus):
        super().__init__()
        self.bus, self.panel, self.shown = bus, None, None
        self.top, self.bottom = QWidget(), QWidget()
        for place in (self.top, self.bottom):
            QVBoxLayout(place).setContentsMargins(0, 0, 0, 0)
        self.choose(DEFAULT)

    def choose(self, key):
        """The controls of INTERFACES[key] take the place of the present ones."""
        if key == self.shown:
            return
        first = self.panel is None
        if not first:
            self.panel.close_panel()
        self.panel, self.shown = INTERFACES[key].panel(self.bus), key
        self.panel.page.connect(self.page)
        for place, strip in ((self.top, self.panel.top), (self.bottom, self.panel.bottom)):
            if strip is None:
                place.hide()
                continue
            place.layout().addWidget(strip)
            if not first:               # at first it is not in the window yet and would open as one of its own
                place.show()

    def refresh(self):
        """To call again when the key channel appears or disappears."""
        self.panel.refresh()
