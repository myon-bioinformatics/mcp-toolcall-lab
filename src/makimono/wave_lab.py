"""Reusable wave-control tool: SSIS samples, DRAgoWing builds the figure.

The caller supplies those provider modules and a UI for the existing pylab JSON
contract. This module owns only input controls and load/view/retune/reset state;
it does not implement waveform sampling, plotting, a browser runtime, or MCP.
"""
from __future__ import annotations

import json, math

from dragowing import series_figure
from ssislib.wave import sample_wave

# Presentation policy, not general scientific limits.
KNOBS = (
    ("frequency_hz", "周波数", "Hz", 0, 10, .1),
    ("amplitude", "振幅", "", 0, 2, .1),
    ("phase_deg", "位相", "°", 0, 360, 1),
)
RATE = 200
COUNT = RATE + 1
_current = None
_initial = None


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate definition key")
        result[key] = value
    return result


def _parameters(document):
    if type(document) is not dict or set(document) != {"schema", *(k[0] for k in KNOBS)}:
        raise ValueError("expected one wave-lab/1 definition")
    if document["schema"] != "wave-lab/1":
        raise ValueError("unsupported wave definition")
    result = {}
    for name, _label, _unit, lo, hi, step in KNOBS:
        value = document[name]
        if type(value) not in (int, float) or not lo <= value <= hi:
            raise ValueError(f"{name} is outside the control range")
        position = (value - lo) / step
        if not math.isclose(position, round(position), rel_tol=0, abs_tol=1e-8):
            raise ValueError(f"{name} does not align with the control step")
        result[name] = float(value)
    return result


def _render(params):
    record = sample_wave([{"frequency_hz": params["frequency_hz"],
                           "amplitude": params["amplitude"],
                           "phase_rad": math.radians(params["phase_deg"])}],
                         sample_rate_hz=RATE, samples=COUNT)
    figure = series_figure(record["times_s"], record["values"], name="y(t)",
                           title="波形", x_title="時刻 (s)", y_title="振幅", mode="lines")
    figure["layout"]["xaxis"]["range"] = [0, 1]
    figure["layout"]["yaxis"]["range"] = [-2, 2]
    return json.dumps({
        "figures": [figure],
        "status": (f'f={params["frequency_hz"]:g} Hz · A={params["amplitude"]:g}'
                   f' · φ={params["phase_deg"]:g}° · {COUNT} samples'),
        "details": "y(t) = A sin(2πft + φ) · 位相入力は度、SSISにはラジアンで渡す。",
        "items": [], "focus": "",
        "knobs": [{"index": i, "label": label, "control": "range", "unit": unit,
                   "min": lo, "max": hi, "step": step, "value": params[name]}
                  for i, (name, label, unit, lo, hi, step) in enumerate(KNOBS)],
        "text": json.dumps({"schema": "wave-lab/1", **params}, ensure_ascii=False),
    }, ensure_ascii=False, allow_nan=False)


def load(text):
    global _current, _initial
    if not isinstance(text, str) or len(text) > 4096:
        raise ValueError("wave definition must be bounded JSON text")
    params = _parameters(json.loads(text, object_pairs_hook=_unique_pairs))
    result = _render(params)
    _current, _initial = dict(params), dict(params)
    return result


def _loaded():
    if _current is None:
        raise ValueError("load a wave definition first")
    return _current


def view(dims=None, focus=None):
    if dims not in (None, 2) or focus not in (None, ""):
        raise ValueError("this lab has one 2D figure and no selectable item")
    return _render(_loaded())


def retune(index, value):
    global _current
    if type(index) is not int or not 0 <= index < len(KNOBS):
        raise ValueError("invalid knob index")
    params = _parameters({"schema": "wave-lab/1", **_loaded(), KNOBS[index][0]: value})
    result = _render(params)
    _current = params
    return result


def reset():
    global _current
    _loaded()
    result = _render(_initial)
    _current = dict(_initial)
    return result
