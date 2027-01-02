# SPDX-License-Identifier: GPL-3.0-or-later
"""The physical controls of the dashboard and of the steering wheel, as the NAC receives them.

The VuC passes each key to the NAC as a 4-byte message, one per read():

    05  type  number  value
        type 1 = key    : number = MyEnum::EHnetFlux, value = MyEnum::EPressType
        type 2 = rotary : number = EHnetFlux - 0x30, value = signed notches (int8)

on /dev/vuc_key (HMI, libHMIMasterLib) and /dev/vuc_key2 (AudioSystemAdapter: volume, mute, standby).
Format and codes: PROVEN (binaries of the dump). Which press codes the VuC sends, and at which thresholds:
ASSUMED from those the applications subscribe to. Detail and evidence: KEYS.md.

The climate, Stop&Start and hazard keys do not go through the NAC: they act on the simulated car
(bus.car_command / bus.set_vehicle).

Which of them a car has, and where, is in interfaces.py.

API: press(bus, id), release(bus, id), turn(bus, id, steps). `bus` provides send_key_raw(data, device),
car_command(line), set_vehicle(**kw) and vehicle (dict).
"""
from PySide6.QtCore import Qt, QTimer

import signals

# MyEnum::EPressType (libHmiCommon): PROVEN values
P, MP, SP, LP, VLP, VVLP, RELEASE = 0x00, 0x02, 0x05, 0x06, 0x07, 0x08, 0x09
MPR, LPW, VVLPW, VSP = 0x0B, 0x0D, 0x0F, 0x10

# Press thresholds, in seconds: ASSUMED (the real ones are in the VuC's firmware)
LONG_S, VERY_LONG_S, VERY_VERY_LONG_S = 0.8, 5, 10

_ROTARY_OFFSET = 0x30       # HMIFWK_ROTARY_OFFSET


def _nac(label, group, icon, code, short, long, proof, how, *, short_codes=(SP,), long_codes=(LPW,),
         long_release=(LP,), audio=False, rotary=None):
    return {"label": label, "group": group, "icon": icon, "enabled": True, "reason": "", "needs_nac": True,
            "proof": proof, "how": how, "short": short, "long": long, "code": code, "short_codes": short_codes,
            "long_codes": long_codes, "long_release": long_release, "audio": audio, "rotary": rotary}


def _car(label, group, icon, short, proof, how, car):
    return {"label": label, "group": group, "icon": icon, "enabled": True, "reason": "", "needs_nac": False,
            "proof": proof, "how": how, "short": short, "long": "Same as a short press.", "car": car}


def _dial(label, group, icon, short, proof, how, turn):
    """A knob that the car reads itself: only turned, its press is a key of its own."""
    return {**_car(label, group, icon, short, proof, how, lambda bus: None), "long": "", "turn": turn}


def _off(label, group, icon, reason):
    return {"label": label, "group": group, "icon": icon, "enabled": False, "reason": reason, "needs_nac": False,
            "proof": "ASSUMED: no key code of the NAC corresponds to it.", "how": "", "short": "",
            "long": ""}


def _command(line):
    return lambda bus: bus.car_command(line)


def _hazard(bus):
    on = not (bus.vehicle["turn_left"] and bus.vehicle["turn_right"])
    bus.set_vehicle(turn_left=on, turn_right=on)


# The climate controls of the Corsa F. What they change was recorded in a Corsa-e (2027-01-01) unless marked ASSUMED.
AC_ON, AC_DEFROST, AC_OFF = 0, 1, 2         # AC_MODE_REQUEST
BLOWER_AUTO, BLOWER_OFF, BLOWER_MAX = 0, 1, 9       # FRONT_BLOWER_MANUAL_SPEED_DISPLAY: 2 to 9 are the levels 1 to 8
AIR_AUTO, AIR_WINDSCREEN = 0, 1             # FRONT_LEFT_AIRFLOW_DISTRIBUTION
AUTOMATIC = {"ac": AC_ON, "fan": BLOWER_AUTO, "dir": AIR_AUTO}
MAX_DEMIST = {"ac": AC_DEFROST, "fan": 8, "dir": AIR_WINDSCREEN}
AUTOMATIC_LEVEL = 3     # the blower when it leaves the automatic mode: INVENTED, as in ../car/bsi.py
# the codes of the setpoint that the temperature knobs stop at
WHOLE_DEGREES = [code for code, tenths in enumerate(signals.OFFSETS)
                 if tenths % 10 == 0 or code in (signals.COLDEST, signals.WARMEST)]
_before_demist = {}     # id(bus) -> climate that the second press on MAX brings back


def _temperature(bus, steps):
    """One whole degree per notch, for both sides: the car has one zone. The recorded car only changes the left value,
    which a NAC coded for one zone shows on both sides; a NAC coded for two zones needs the right one too."""
    code = bus.vehicle["temp_l"]
    for _ in range(abs(steps)):
        if steps > 0:
            code = min((c for c in WHOLE_DEGREES if c > code), default=code)
        else:
            code = max((c for c in WHOLE_DEGREES if c < code), default=code)
    bus.set_vehicle(temp_l=code, temp_r=code)


def _blower(bus, steps):
    """There is no key to switch the climate off: below level 1 the blower is off."""
    level = bus.vehicle["fan"]
    if level == BLOWER_AUTO:
        level = AUTOMATIC_LEVEL
    bus.set_vehicle(fan=min(BLOWER_MAX, max(BLOWER_OFF, level + steps)))


def _compressor(bus):
    if bus.vehicle["ac"] == AC_OFF:
        bus.set_vehicle(ac=AC_ON)
    else:
        bus.set_vehicle(ac=AC_OFF)


def _max_demist(bus):
    """Unlike the 508, a second press brings back what was set before."""
    v = bus.vehicle
    if v["ac"] == AC_DEFROST:
        bus.set_vehicle(**_before_demist.pop(id(bus), AUTOMATIC))
    else:
        _before_demist[id(bus)] = {name: v[name] for name in MAX_DEMIST}
        bus.set_vehicle(**MAX_DEMIST)


_PIANO = "PROVEN: key code and page that subscribes to it. ASSUMED: sequence and long press threshold."
_WHEEL = ("PROVEN: code and subscribers. ASSUMED: that the 508's wheel sends this code (the wheel type is "
          "coded), sequence and threshold.")
_CLIMATE = "ASSUMED: the key goes to the climate computer, the NAC only sees the state "
_RECORDED = "PROVEN: effect recorded in a Corsa-e (0x350); the key itself is not seen by the NAC."
_SEAT = "Highest level first; each further press takes one level off, down to off."
_SEAT_PROOF = ("Levels and their order: seen in a Corsa-e. ASSUMED: their values in the state that the NAC sees "
               "(0x350, signal ")
_HOLD = "Nothing (no page subscribes to the long press)."

KEYS = {
    # piano keys, from left to right
    "media": _nac("Music", "piano", "note", 0x03, "Radio / Media page; the phone's media under Android Auto.",
                  _HOLD, _PIANO, "vuc_key, INFO_FMUX_MEDIA"),
    "climate": _nac("Climate", "piano", "climate", 0x00, "Climate page.", _HOLD, _PIANO,
                    "vuc_key, INFO_FMUX_CLIMATE"),
    "nav": _nac("Navigation", "piano", "nav", 0x01, "Navigation page; Android Auto's navigation if it is active.",
                _HOLD, _PIANO, "vuc_key, INFO_FMUX_NAV"),
    "vehicle": _nac("Vehicle", "piano", "car", 0x02, "Driving / vehicle settings page.", _HOLD, _PIANO,
                    "vuc_key, INFO_FMUX_DRIVE"),
    "phone": _nac("Phone", "piano", "phone", 0x06,
                  "Phone page; the Android Auto / CarPlay screen if it is active.", _HOLD, _PIANO,
                  "vuc_key, INFO_FMUX_PHONE (as soon as pressed)"),
    "apps": _nac("Applications", "piano", "apps", 0x04, "Connected applications page.", _HOLD, _PIANO,
                 "vuc_key, INFO_FMUX_WEB (as soon as pressed)"),
    "amplify": _nac("i-Cockpit Amplify", "piano", "amplify", 0x20, "i-Cockpit Amplify page (moods).", _HOLD,
                    _PIANO, "vuc_key, INFO_FMUX_MULTIDRIVE"),
    # on the strip of buttons of a Corsa F only, one or the other
    "energy": _nac("Energy", "piano", "energy", 0x21, "Energy page: flows, statistics, charging.", _HOLD, _PIANO,
                   "vuc_key, INFO_FMUX_HYBRID"),
    "settings": _nac("Settings (SET)", "piano", "settings", 0x05, "Settings page.", _HOLD, _PIANO,
                     "vuc_key, INFO_FMUX_CONFIG"),
    # volume knob: turn and press
    "volume": _nac("Volume (turn) / mute (press)", "volume", "volume", 0x1D,
                   "Mutes / unmutes (audio standby).", _HOLD,
                   "PROVEN: rotary 0 = volume, positive direction = louder. ASSUMED: pressing sends "
                   "PUSH_STANDBYMODE (and not MUTE).",
                   "vuc_key2 + vuc_key, rotary INFO_FMUX_VOLUME; press INFO_PUSH_STANDBYMODE",
                   audio=True, rotary=(0x30, 1)),
    # touch keys
    "stop_start": _car("Stop & Start off", "touch", "stop_start", "Toggles Stop & Start.",
                       _CLIMATE + "(light: 0x227, signal 627).", "simulated car: stop_start",
                       _command("stop_start")),
    "defrost_front": _car("Windscreen demist", "touch", "defrost_front",
                          "Front defrost; second press: back to auto.",
                          _CLIMATE + "(0x350: 641 = 1, effect recorded in the car).", "simulated car: defrost",
                          _command("defrost")),
    "recirc": _car("Air recirculation", "touch", "recirc", "Toggles recirculation.",
                   _CLIMATE + "(0x350, signal 649 = 3).", "simulated car: recirc", _command("recirc")),
    "defrost_rear": _car("Rear window heating", "touch", "defrost_rear",
                         "Toggles the heated rear window.", _CLIMATE + "(0x350, signal 640).",
                         "simulated car: rear_defrost", _command("rear_defrost")),
    "clim_off": _car("Climate off", "touch", "clim_off",
                     "Stops the climate; a second press, or any climate key, starts it again with the previous "
                     "settings.",
                     "PROVEN: 508 handbook (and recorded in the car). " + _CLIMATE + "(0x350: 650 = 1).",
                     "simulated car: off", _command("off")),
    # climate unit of a Corsa F
    "clim_temp": _dial("Temperature", "climate unit", "temperature", "One degree per notch; one zone: the left and the "
                       "right knob do the same.", _RECORDED, "simulated car: temp_l + temp_r", _temperature),
    "clim_fan": _dial("Blower", "climate unit", "fan", "Eight levels; below the first one, the climate is off.",
                      _RECORDED + " ASSUMED: off.", "simulated car: fan", _blower),
    "clim_auto": _car("Automatic climate", "climate unit", "auto", "Compressor on, blower and air outlets automatic.",
                      _RECORDED, "simulated car: ac, fan, dir", lambda bus: bus.set_vehicle(**AUTOMATIC)),
    "clim_ac": _car("A/C", "climate unit", "ac", "Switches the compressor on / off.", _RECORDED, "simulated car: ac",
                    _compressor),
    "clim_max": _car("Windscreen demist MAX", "climate unit", "defrost_front",
                     "Everything to the windscreen; second press: back to what was set before.", _RECORDED,
                     "simulated car: ac, fan, dir", _max_demist),
    "seat_left": _car("Seat heating, left", "climate unit", "seat", _SEAT, _SEAT_PROOF + "655).",
                      "simulated car: seat_left", _command("seat_left")),
    "seat_right": _car("Seat heating, right", "climate unit", "seat", _SEAT, _SEAT_PROOF + "654).",
                       "simulated car: seat_right", _command("seat_right")),
    # above the screen
    "hazard": _car("Hazard lights", "dashboard", "warning", "Switches both indicators on / off.",
                   "ASSUMED: wired to the BSI; the NAC has no code for this key.",
                   "simulated car: turn_left + turn_right", _hazard),
    "lock": _off("Door locking", "dashboard", "lock",
                 "Handled by the BSI: the NAC does not receive it and the simulated car has no locking."),
    # steering wheel
    "voice": _nac("Voice command", "wheel", "voice", 0x1E, "The system's voice recognition.",
                  "The phone's voice assistant (Android Auto / CarPlay).", _WHEEL, "vuc_key, INFO_HDC_RECO_VOC",
                  short_codes=(VSP,), long_codes=(VVLPW,), long_release=()),
    "wheel_vol_up": _nac("Volume +", "wheel", "vol_up", 0x0C, "Turns the volume up.", _HOLD, _WHEEL,
                         "vuc_key2 + vuc_key, INFO_HDC_VOLUME_UP", audio=True),
    "wheel_vol_down": _nac("Volume −", "wheel", "vol_down", 0x0D, "Turns the volume down.", "Mutes.", _WHEEL,
                           "vuc_key2 + vuc_key, INFO_HDC_VOLUME_DWN", audio=True),
    "wheel_mute": _nac("Mute (Volume + and − together)", "wheel", "mute", 0x1B, "Mutes / unmutes.",
                       _HOLD, _WHEEL, "vuc_key2 + vuc_key, INFO_HDC_MUTE", audio=True),
    "src": _nac("Source (SRC)", "wheel", "source", 0x11, "Changes the audio source.", "Mutes.", _WHEEL,
                "vuc_key2 + vuc_key, INFO_HDC_SOURCE", audio=True),
    "wheel_phone": _nac("Phone (wheel)", "wheel", "phone", 0x16,
                        "Answers / calls; phone menu during a call.", "Rejects or hangs up; else phone menu.",
                        _WHEEL, "vuc_key, INFO_HDC_TEL"),
    "wheel": _nac("Knob (turn / press)", "wheel", "knob", 0x10,
                  "Turn: next / previous station or track. Press: confirm.", _HOLD,
                  _WHEEL + " ASSUMED: knob upwards = negative notches (IPLUS).",
                  "vuc_key, rotary INFO_HDC_MOLETTE_RAD; press INFO_HDC_OK_AUDIO", rotary=(0x31, -1)),
    "list": _nac("List", "wheel", "list", 0x0F, "List of stations / of tracks.", _HOLD, _WHEEL,
                 "vuc_key, INFO_HDC_LISTE (as soon as pressed)"),
    "seek_prev": _nac("Seek back", "wheel", "previous", 0x0B, "Previous station or track.",
                      "Fast search backwards while the key is held.",
                      _WHEEL + " The 508 handbook shows no dedicated key (it is the knob).",
                      "vuc_key, INFO_HDC_SEEK_DWN", short_codes=(VSP, SP), long_codes=(MP,), long_release=(MPR,)),
    "seek_next": _nac("Seek forward", "wheel", "next", 0x0A, "Next station or track.",
                      "Fast search forwards while the key is held.",
                      _WHEEL + " The 508 handbook shows no dedicated key (it is the knob).",
                      "vuc_key, INFO_HDC_SEEK_UP", short_codes=(VSP, SP), long_codes=(MP,), long_release=(MPR,)),
}

# Lights of the keys: {key: (frame received by the NAC, signal, "lit" value)}
LEDS = {
    "stop_start": (0x227, 627, 1),
    "defrost_front": (0x350, 641, 1),
    "recirc": (0x350, 649, 3),
    "defrost_rear": (0x350, 640, 1),
    "clim_off": (0x350, 650, 1),
    "clim_auto": (0x350, 650, BLOWER_AUTO),
    "clim_ac": (0x350, 641, AC_ON),
    "clim_max": (0x350, 641, AC_DEFROST),
}

_held = {}      # (id(bus), key) -> timers of the long, very long and very very long press


def message(kind, number, value):
    """The 4-byte message: kind 1 = key, 2 = rotary."""
    return bytes((0x05, kind, number, value & 0xFF))


def _send(bus, key, data):
    bus.send_key_raw(data, "vuc_key")
    if key["audio"]:
        bus.send_key_raw(data, "vuc_key2")


def _send_codes(bus, key, codes):
    for code in codes:
        _send(bus, key, message(1, key["code"], code))


def _send_later(bus, key, seconds, codes):
    timer = QTimer()
    timer.setSingleShot(True)
    timer.setTimerType(Qt.PreciseTimer)
    timer.timeout.connect(lambda: _send_codes(bus, key, codes))
    timer.start(round(seconds * 1000))
    return timer


def press(bus, key_id):
    """Presses the key. Past each threshold without release, the codes of the longer press leave by themselves."""
    key = KEYS[key_id]
    if not key["enabled"] or (id(bus), key_id) in _held:
        return
    if not key["needs_nac"]:
        key["car"](bus)
        return
    _send_codes(bus, key, (P,))
    timers = [_send_later(bus, key, LONG_S, key["long_codes"])]
    if key["long_release"] == (LP,):        # the other endings have no longer variant
        timers += [_send_later(bus, key, VERY_LONG_S, (VLP,)), _send_later(bus, key, VERY_VERY_LONG_S, (VVLP,))]
    _held[id(bus), key_id] = timers


def release(bus, key_id):
    """Releases the key: short press codes, or end of a long press. No effect if it is not pressed."""
    timers = _held.pop((id(bus), key_id), None)
    if timers is None:
        return
    key = KEYS[key_id]
    passed = sum(not timer.isActive() for timer in timers)
    for timer in timers:
        timer.stop()
    if passed == 0:
        codes = key["short_codes"]
    elif passed == 1:
        codes = key["long_release"]
    else:                                   # the very long codes have left during the press
        codes = (RELEASE,)
    _send_codes(bus, key, codes)


def turn(bus, key_id, steps):
    """Turns the knob: steps > 0 = clockwise (dashboard) or upwards (steering wheel knob)."""
    key = KEYS[key_id]
    if not key["needs_nac"]:
        key["turn"](bus, steps)
        return
    number, sign = key["rotary"]
    value = max(-127, min(127, steps * sign))
    if value:
        _send(bus, key, message(2, number - _ROTARY_OFFSET, value))
