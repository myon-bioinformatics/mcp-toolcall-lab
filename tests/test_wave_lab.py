"""Wave tool application contract; recording providers do not test waveform math.

The Portfolio consumer exercises this same source with the real, pinned SSIS and
DRAgoWing modules. These stdlib tests need neither provider installation nor MCP.
"""
from __future__ import annotations

import importlib.util, json, math, sys, types, unittest
from pathlib import Path
from unittest.mock import patch


SOURCE = Path(__file__).resolve().parents[1] / "src/mcp_toolcall_lab/wave_lab.py"
PRESET = {"schema": "wave-lab/1", "frequency_hz": 2, "amplitude": .9, "phase_deg": 0}


class WaveToolTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.sample_record = {"times_s": [0, 1], "values": [4, 8]}

        def sample_wave(components, **options):
            self.calls.append(("sample", components, options))
            return self.sample_record

        def series_figure(x, y, **options):
            self.calls.append(("figure", x, y, options))
            return {"data": [{"x": x, "y": y}], "layout": {"xaxis": {}, "yaxis": {}}}

        ssis = types.ModuleType("ssislib")
        ssis.__path__ = []
        wave = types.ModuleType("ssislib.wave")
        wave.sample_wave = sample_wave
        drawing = types.ModuleType("dragowing")
        drawing.series_figure = series_figure
        modules = patch.dict(sys.modules, {"ssislib": ssis, "ssislib.wave": wave, "dragowing": drawing})
        modules.start()
        self.addCleanup(modules.stop)
        spec = importlib.util.spec_from_file_location("_wave_tool_under_test", SOURCE)
        self.tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.tool)

    def load(self, **changes):
        return json.loads(self.tool.load(json.dumps({**PRESET, **changes})))

    def test_controls_delegate_to_the_existing_providers(self):
        result = self.load(phase_deg=90)
        self.assertEqual(self.calls[0], (
            "sample", [{"frequency_hz": 2., "amplitude": .9, "phase_rad": math.pi / 2}],
            {"sample_rate_hz": 200, "samples": 201},
        ))
        self.assertIs(self.calls[1][1], self.sample_record["times_s"])
        self.assertIs(self.calls[1][2], self.sample_record["values"])
        self.assertEqual(result["figures"][0]["data"][0], {
            "x": self.sample_record["times_s"], "y": self.sample_record["values"],
        })
        self.assertEqual(result["figures"][0]["layout"], {
            "xaxis": {"range": [0, 1]}, "yaxis": {"range": [-2, 2]},
        })
        self.assertEqual([k["control"] for k in result["knobs"]], ["range"] * 3)
        self.assertEqual(json.loads(result["text"]), {**PRESET, "phase_deg": 90})

    def test_load_retune_view_and_reset_preserve_the_original_session_contract(self):
        for call in (self.tool.view, self.tool.reset, lambda: self.tool.retune(0, 1)):
            with self.assertRaisesRegex(ValueError, "load a wave definition first"):
                call()
        initial = self.load()
        changed = json.loads(self.tool.retune(2, 90))
        self.assertEqual(json.loads(changed["text"]), {**PRESET, "phase_deg": 90})
        self.assertEqual(json.loads(self.tool.view(2, "")), changed)
        self.assertEqual(json.loads(self.tool.reset()), initial)

    def test_rejected_input_leaves_the_accepted_state_unchanged(self):
        accepted = self.load()
        bad_loads = (
            None, " " * 4097, "{}",
            json.dumps({**PRESET, "schema": "other/1"}),
            json.dumps({**PRESET, "extra": 1}),
            '{"schema":"wave-lab/1","frequency_hz":2,"frequency_hz":3,"amplitude":1,"phase_deg":0}',
        )
        for text in bad_loads:
            with self.subTest(text=str(text)[:90]):
                with self.assertRaises(ValueError):
                    self.tool.load(text)
                self.assertEqual(json.loads(self.tool.view()), accepted)
        for index, value in ((0, 11), (1, float("nan")), (1, .93), (2, True), (3, 0), (True, 1)):
            with self.subTest(index=index, value=value):
                with self.assertRaises(ValueError):
                    self.tool.retune(index, value)
                self.assertEqual(json.loads(self.tool.view()), accepted)
        for dims, focus in ((3, None), (None, "item")):
            with self.assertRaises(ValueError):
                self.tool.view(dims, focus)

    def test_failed_provider_does_not_commit_a_new_state(self):
        accepted = self.load()
        with patch.object(self.tool, "series_figure", side_effect=RuntimeError("provider failed")):
            for call in (lambda: self.tool.retune(2, 90), lambda: self.load(frequency_hz=3)):
                with self.assertRaisesRegex(RuntimeError, "provider failed"):
                    call()
        self.assertEqual(json.loads(self.tool.view()), accepted)
        self.assertEqual(json.loads(self.tool.reset()), accepted)


if __name__ == "__main__":
    unittest.main()
