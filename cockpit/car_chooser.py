# SPDX-License-Identifier: GPL-3.0-or-later
"""Which car the NAC is in: brand, model and powertrain lists, on top of the Coding page (../car/models.py)."""
import os
import re
import subprocess
import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QComboBox, QGridLayout, QLabel, QPushButton, QWidget

import screens

sys.path.insert(0, str(screens.EMU / "car"))
import models  # noqa: E402

REGISTRY = "usr/share/ovip/Si/OIP_PSA_NAC_WAVE2_ERG_EmbRegistryIDs.csv"
AS_DUMP = "As in the dump"
TIP = ("The car the NAC believes it is in, told by its coding.\n"
       "Brand: colours, typeface and pictures of the screens. Model: the drawings of the car.\n"
       "Powertrain: the energy pages of a hybrid or electric car, and what the simulated car says of its battery.\n"
       "\"As in the dump\" changes nothing. A value in the \"Override\" column below still wins.\n"
       "The factory screens restart; the whole system and the Android Auto bench take it at their next start.")


def choose(factory, spec):
    """Keeps the choice in the run directory of the factory screens and gives it to everything the cockpit starts
    from now on; None: the one kept."""
    choice = models.kept(factory.run, spec)
    os.environ["NAC_CAR"] = choice or models.DUMP       # factory.py, the whole system and the bench read it
    factory.bus.choose_car(choice)
    return choice


def dump_coding(*wanted):
    """{key of the NAC's registry: (bytes, hexadecimal value)} read in the dump: the keys `wanted`, or every one.
    OSError or subprocess.SubprocessError when it cannot be read."""
    erg = screens.EMU / "cluster-media/erg"
    keys = {}
    for line in (screens.EMU / "data/rootfs" / REGISTRY).read_text(errors="replace").splitlines():
        parts = line.split(";")
        if len(parts) > 2 and parts[2].startswith("0x") and (not wanted or parts[1] in wanted):
            keys.setdefault(parts[2][-4:].lower(), parts[1])
    out = subprocess.run([str(erg / "run.sh"), str(erg / "ergread"), *keys], capture_output=True, text=True,
                         timeout=60).stdout
    values = {}
    for m in re.finditer(r"key ([0-9a-f]+) container \d: (\d+) bytes:((?: [0-9a-f]{2})*)", out):
        values.setdefault(keys[m[1].zfill(4)], (int(m[2]), m[3].replace(" ", "")))
    return values


def overrides_path(factory):
    return factory.run / "coding.txt"


def overrides(factory):
    """{key: hexadecimal value} that the user put in place of the car's on the Coding page."""
    try:
        return dict(line.strip().split("=", 1) for line in overrides_path(factory).read_text().splitlines()
                    if "=" in line)
    except OSError:
        return {}


def coded_car(factory):
    """(model of models.MODELS or None, whether it is electric) of the car that the NAC's coding describes: the
    dump's, under the choice, under the user's own values."""
    brand, carline, energy = names = ("ERG_OVIP_DME_BTEL_DAT_DG_BRAND_CFG_000", "ERG_OVIP_E3W_BTEL_DAT_DG_CARLINE_002",
                                      "ERG_OVIP_D32_BTEL_TYPE_ENERGIE_000")
    try:
        coding = {name: value for name, (_, value) in dump_coding(*names).items()}
    except (OSError, subprocess.SubprocessError):       # no dump set up: the choice still tells the car
        coding = {}
    coding |= models.coding(models.kept(factory.run)) | overrides(factory)
    number = {name: int(coding[name], 16) for name in names if coding.get(name)}
    return models.coded(number.get(brand), number.get(carline)), \
        number.get(energy) == models.POWERTRAINS["electric"].energy


class CarChooser(QWidget):
    def __init__(self, factory):
        super().__init__()
        self.factory, self.filled = factory, False
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        self.brand, self.model, self.powertrain = QComboBox(), QComboBox(), QComboBox()
        for column, (text, combo) in enumerate((("Brand", self.brand), ("Model", self.model),
                                                ("Powertrain", self.powertrain))):
            label = QLabel(text, objectName="note")
            label.setToolTip(TIP)
            combo.setToolTip(TIP)
            combo.setMinimumContentsLength(10)
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            grid.addWidget(label, 0, column)
            grid.addWidget(combo, 1, column)
            grid.setColumnStretch(column, 1)
        self.button = QPushButton("Apply car and restart")
        self.button.setToolTip(TIP)
        self.button.clicked.connect(self.apply)
        grid.addWidget(self.button, 1, 3)
        self.note = QLabel(objectName="note", wordWrap=True)
        grid.addWidget(self.note, 2, 0, 1, 4)
        self.brand.addItem(AS_DUMP, "")
        for key, brand in models.BRANDS.items():
            self.brand.addItem(brand.name, key)
        self.powertrain.addItem(AS_DUMP, "")
        for key, powertrain in models.POWERTRAINS.items():
            self.powertrain.addItem(powertrain.name.capitalize(), key)
        self.brand.currentIndexChanged.connect(self.fill_models)
        self.fill_models()
        for combo in (self.model, self.powertrain):
            combo.currentIndexChanged.connect(self.tell)

    def fill_models(self):
        brand = self.brand.currentData()
        self.model.blockSignals(True)
        self.model.clear()
        self.model.addItem(AS_DUMP, "")
        if brand:
            firmware = models.firmware_carlines(brand)
            named = {m.carline: key for key, m in models.MODELS.items() if m.brand == models.family(brand)}
            for key in named.values():
                self.model.addItem(models.MODELS[key].name, key)
            for number, names in firmware.items():          # the rest of the firmware, by its own codenames
                if number not in named and any(names):
                    self.model.addItem(f"{' / '.join(filter(None, names))} (carline {number})", f"carline-{number}")
        self.model.blockSignals(False)
        self.model.setEnabled(bool(brand))
        self.tell()

    def spec(self):
        return "/".join(filter(None, (c.currentData() for c in (self.brand, self.model, self.powertrain)))) or models.DUMP

    def tell(self):
        self.note.setText(models.describe(self.spec()))

    def showEvent(self, event):
        super().showEvent(event)
        if not self.filled:
            self.filled = True
            self.show_choice(models.kept(self.factory.run))

    def show_choice(self, spec):
        try:
            choice = models.parse(spec)
        except ValueError:                  # a file written by hand, or for another dump
            return
        model = choice.model or ("" if choice.carline is None else f"carline-{choice.carline}")
        for combo, value in ((self.brand, choice.brand), (self.model, model), (self.powertrain, choice.powertrain)):
            combo.setCurrentIndex(max(0, combo.findData(value or "")))

    def apply(self):
        choose(self.factory, self.spec())
        self.factory.stop()
        QTimer.singleShot(1500, self.factory.start)
