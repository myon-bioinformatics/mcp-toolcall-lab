# Reusable wave-control tool

`src/makimono/wave_lab.py` is an assembled tool that previously lived only
in the Portfolio's `scripts/wave_lab.py`. It accepts a wave definition, lets a
caller change three controls, and returns the existing PySaiyanWeBoo `pylab`
response. Its input schema and behavior are unchanged by the move.

## Responsibility placement

| Capability | Provider |
| --- | --- |
| Wave samples | SciSeqInfSuites `ssislib.wave.sample_wave` |
| Figure construction | DRAgoWing `series_figure` |
| Controls, accepted state, reset, response assembly | This `wave_lab` module |
| Browser Python execution | MAKIMONO `pyodide.python_room_source()` |
| Controls and display | PySaiyanWeBoo `pylab` |
| Site placement and presets | The consuming application |

The module adds no waveform algorithm, plotting engine, runtime, tool registry,
or MCP endpoint. It does not download or install dependencies. The caller supplies
the canonical SSIS and DRAgoWing modules, as the Portfolio's source bundle already
does. SSIS uses its current `ssislib` package name.

## Calling and delivery

Use `makimono.wave_lab` when those provider modules are importable. A
browser source bundle can carry the exact file as `wave_lab.py`, together with
`ssislib/__init__.py`, `ssislib/wave.py`, `ssislib/result_summary.py`, and
`dragowing.py`. Preserve the source bytes and record each provider revision in
the consuming application's existing dependency manifest. The tool does not
introduce a second dependency manifest or fetch mechanism.

```python
from makimono import wave_lab

wave_lab.load('{"schema":"wave-lab/1","frequency_hz":2,"amplitude":0.9,"phase_deg":0}')
wave_lab.retune(2, 90)
wave_lab.view()
wave_lab.reset()
```

Each call returns a JSON string with `figures`, `status`, `details`, `items`,
`focus`, `knobs`, and `text`. `text` contains the current `wave-lab/1` definition.
The three control indices are frequency (0–10 Hz in steps of 0.1), amplitude
(0–2 in steps of 0.1), and phase (0–360 degrees in steps of 1). Those are the
tool's presentation choices, not SSIS's scientific limits. Sampling remains
201 points at 200 Hz; degrees are converted to radians before calling SSIS.

This retains the original single module session: load establishes the initial
and current state, retune changes the current state, and reset restores the
last accepted load. Calls before load fail. Invalid input or a failed provider
call does not replace the accepted state. Callers that need separate sessions
must use separate module/runtime contexts; this move adds no session manager.

## Validation and handoff

Run the stdlib application-contract checks without installing MCP or providers:

```sh
python -S -m unittest discover -s tests -p test_wave_lab.py -v
```

These checks use recording providers to verify handoff, accepted state, reset,
and rejection behavior. They make no waveform-accuracy claim. The consumer's
existing source-bundle test must exercise the exact delivered source with its
real, pinned SSIS and DRAgoWing providers; its browser test covers Pyodide and
the controls. Portfolio should remove its former implementation when switching
to this source, retaining only composition and integration checks.

The source was extracted from Portfolio
[`4c28922f3a54a379fcd840a7b9498ce8842a17bc`](https://github.com/myon-bioinformatics/myon-bioinformatics.github.io/blob/4c28922f3a54a379fcd840a7b9498ce8842a17bc/scripts/wave_lab.py).
The only implementation change at extraction is the provider import from
`seqlib.wave` to `ssislib.wave`, following SciSeqInfSuites's canonical package
rename. Consumer pins, removal, and actual provider/browser results belong in
the migration's RFP handoff.
