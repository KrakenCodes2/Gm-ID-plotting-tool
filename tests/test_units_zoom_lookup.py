import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLCONFIGDIR", "/tmp/adt-matplotlib-tests")

import numpy as np
from matplotlib.backend_bases import MouseEvent
from PyQt5.QtWidgets import QApplication
from PyQt5.QtTest import QTest

from csv_handler import CSV_COLUMN_NAMES, parse_csv_file
from final import AnalogToolboxWindow
from plot_measurements import curve_lookup
from quantity_format import format_quantity, parse_quantity, quantity_spec


def curve(x, y, x_scale="linear", y_scale="linear"):
    return dict(x_data=np.asarray(x, dtype=float), y_data=np.asarray(y, dtype=float),
                x_scale=x_scale, y_scale=y_scale)


class QuantityTests(unittest.TestCase):
    def test_si_format_and_parse_roundtrip(self):
        for value, field, source, expected in (
            (2e-6, "W", "csv", "2 µm"), (2, "W", "mat", "2 µm"),
            (0.18, "L", "csv", "180 nm"), (40e-6, "id", "csv", "40 µA"),
            (10e-15, "cgg", "csv", "10 fF"), (2e9, "ft", "mat", "2 GHz"),
            (-0.5, "vgs", "csv", "-500 mV"), (15, "gmid", "mat", "15 1/V"),
            (20, "jd", "csv", "20 A/m"), (0, "id", "csv", "0 A"),
        ):
            with self.subTest(expected=expected):
                spec = quantity_spec(field, source)
                self.assertEqual(format_quantity(value, spec), expected)
                self.assertAlmostEqual(parse_quantity(expected, spec), value)
        self.assertEqual(format_quantity(1e-12), "0.000000000001")
        self.assertAlmostEqual(parse_quantity("200 nm", quantity_spec("L")), 0.2)
        self.assertAlmostEqual(parse_quantity("40 uA", ("A", 1)), 40e-6)
        for text in ("nan", "inf", "1e999", "40 mV", "40 qqA"):
            with self.assertRaises(ValueError):
                parse_quantity(text, ("A", 1))

    def test_geometry_conventions_and_current_density(self):
        for length, width in ((0.2e-6, 2e-6), (0.2, 2)):
            table = np.ones((2, 20))
            for name, value in (("L", length), ("W", width), ("id", 40e-6)):
                table[:, CSV_COLUMN_NAMES.index(name)] = value
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "test.csv"
                np.savetxt(path, table, delimiter=",")
                result = parse_csv_file(path)
            np.testing.assert_allclose(result["L"], 0.2)
            np.testing.assert_allclose(result["W"], 2e-6)
            np.testing.assert_allclose(result["jd"], 20)


class LookupTests(unittest.TestCase):
    def test_samples_interpolation_and_both_extrapolation_directions(self):
        data = curve([0, 1, 2], [0, 10, 20])
        self.assertEqual(curve_lookup(data, 1), [(10, "sample")])
        self.assertEqual(curve_lookup(data, 0.5), [(5, "interpolated")])
        self.assertEqual(curve_lookup(data, 15, "y"), [(1.5, "interpolated")])
        self.assertEqual(curve_lookup(data, 3), [])
        self.assertEqual(curve_lookup(data, 3, extrapolate=True), [(30, "extrapolated")])
        self.assertEqual(curve_lookup(data, -1, extrapolate=True), [(-10, "extrapolated")])
        self.assertEqual(curve_lookup(data, 30, "y", True), [(3, "extrapolated")])

    def test_log_estimates_descending_and_multiple_matches(self):
        data = curve([1, 10, 100], [1, 100, 10000], "log", "log")
        self.assertAlmostEqual(curve_lookup(data, 1000, extrapolate=True)[0][0], 1e6)
        self.assertAlmostEqual(curve_lookup(data, np.sqrt(10))[0][0], 10)
        self.assertEqual(curve_lookup(data, 0, extrapolate=True), [])
        self.assertEqual(curve_lookup(curve([2, 1, 0], [20, 10, 0]), 3, extrapolate=True),
                         [(30, "extrapolated")])
        self.assertEqual(curve_lookup(curve([0, 1, 2], [0, 10, 0]), 5, "y"),
                         [(0.5, "interpolated"), (1.5, "interpolated")])

    def test_no_bridge_across_gaps_or_constant_endpoint(self):
        for data, target in ((curve([0, 1, 2], [0, np.nan, 20]), 0.5),
                             (curve([0, 1, 2], [0, 10, np.nan]), 3),
                             (curve([1], [2]), 3),
                             (curve([1, 1], [2, 3]), 2)):
            self.assertEqual(curve_lookup(data, target, extrapolate=True), [])


class InteractionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = AnalogToolboxWindow()
        self.window.show()
        self.app.processEvents()
        self.addCleanup(self.window.close)
        self.window.draw_plot([0, 1, 2], [0, 1e-6, 2e-6], "VGS", "ID")

    def enter_lookup(self, axis, text, panel=None):
        field = (panel or self.window.lookup_panel).inputs[axis]
        field.selectAll()
        QTest.keyClicks(field, text)

    def test_inline_lookup_both_directions_and_invalid_input(self):
        panel = self.window.lookup_panel
        with patch("final.QInputDialog.getText") as prompt, patch("final.QMessageBox.information") as dialog:
            self.enter_lookup("x", "500 mV")
            self.assertEqual(panel.inputs["y"].text(), "500 nA")
            self.enter_lookup("y", "1 uA")
            self.assertEqual(panel.inputs["x"].text(), "1 V")
            self.enter_lookup("x", "invalid")
            self.assertEqual(panel.inputs["y"].text(), "")
            self.assertEqual(self.window.plot_states[0]["estimates"], [])
            prompt.assert_not_called()
            dialog.assert_not_called()

    def test_inline_extrapolation_switching_fullscreen_and_clear(self):
        window = self.window
        panel = window.lookup_panel
        self.enter_lookup("x", "3 V")
        self.assertEqual(panel.inputs["y"].text(), "")
        window.extrapolate_action.setChecked(True)
        self.assertEqual(panel.inputs["y"].text(), "3 µA")
        self.assertIn("extrapolated", panel.hint.text())
        window.plot_tabs.setCurrentIndex(1)
        self.assertFalse(panel.inputs["x"].isEnabled())
        self.assertEqual(panel.inputs["x"].text(), "")
        window.plot_tabs.setCurrentIndex(0)
        self.assertEqual(panel.inputs["x"].text(), "3 V")
        window.open_full_screen_plot()
        full = window.full_screen_plot_window
        self.addCleanup(full.close)
        self.enter_lookup("y", "1 uA", full.lookup_panel)
        self.assertEqual(full.lookup_panel.inputs["x"].text(), "1 V")
        self.assertEqual(panel.inputs["x"].text(), "1 V")
        window.clear_measurements()
        self.assertEqual(full.lookup_panel.inputs["x"].text(), "")
        self.assertEqual(panel.inputs["y"].text(), "")

    def test_forward_lookup_units_extrapolation_and_clear(self):
        window = self.window
        with patch("final.QInputDialog.getText", return_value=("500 mV", True)), \
                patch("final.QMessageBox.information") as result:
            window.find_y_action.trigger()
        self.assertIn("ID ≈ 500 nA (interpolated)", result.call_args.args[2])
        self.assertEqual(window.plot_states[0]["estimates"], [(0.5, 0.5e-6, "interpolated")])
        window.extrapolate_action.setChecked(True)
        with patch("final.QInputDialog.getText", return_value=("3 V", True)), \
                patch("final.QMessageBox.information") as result:
            window.find_y_action.trigger()
        self.assertIn("ID ≈ 3 µA (extrapolated)", result.call_args.args[2])
        window.clear_measurements()
        self.assertEqual(window.plot_states[0]["estimates"], [])

    def test_zoom_buttons_wheel_reset_and_plot_isolation(self):
        window = self.window
        axis = window.axes[0]
        home = axis.get_xlim(), axis.get_ylim()
        other_home = window.axes[1].get_xlim()
        window.zoom_in_action.trigger()
        self.assertLess(np.ptp(axis.get_xlim()), np.ptp(home[0]))
        window.zoom_out_action.trigger()
        np.testing.assert_allclose(axis.get_xlim(), home[0])
        canvas = window.canvases[0]
        canvas.draw()
        px, py = axis.transData.transform((0.5, 0.5e-6))
        event = MouseEvent("scroll_event", canvas, px, py, button="up", step=1)
        canvas.callbacks.process("scroll_event", event)
        self.assertLess(np.ptp(axis.get_xlim()), np.ptp(home[0]))
        self.assertEqual(window.axes[1].get_xlim(), other_home)
        window.reset_zoom_action.trigger()
        np.testing.assert_allclose((axis.get_xlim(), axis.get_ylim()), home)

    def test_log_zoom_and_fullscreen_actions(self):
        window = self.window
        window.xscale_combo.setCurrentText("Log")
        window.yscale_combo.setCurrentText("Log")
        window.draw_plot([1, 10, 100], [1e-9, 1e-6, 1e-3], "VGS", "ID")
        window.open_full_screen_plot()
        full = window.full_screen_plot_window
        self.addCleanup(full.close)
        self.app.processEvents()
        home = full.axis.get_xlim(), full.axis.get_ylim()
        main_limits = window.axes[0].get_xlim()
        window.zoom_in_action.trigger()
        self.assertLess(np.ptp(np.log(full.axis.get_xlim())), np.ptp(np.log(home[0])))
        self.assertGreater(min(full.axis.get_ylim()), 0)
        self.assertEqual(window.axes[0].get_xlim(), main_limits)
        window.reset_zoom_action.trigger()
        np.testing.assert_allclose((full.axis.get_xlim(), full.axis.get_ylim()), home)
        with patch("final.QInputDialog.getText", return_value=("10 V", True)), \
                patch("final.QMessageBox.information") as result:
            window.find_y_action.trigger()
        self.assertIs(result.call_args.args[0], full)
        self.assertIn("ID ≈ 1 µA (sample)", result.call_args.args[2])
        full.canvas.draw()
        tick_text = [tick.get_text() for tick in full.axis.get_yticklabels()]
        self.assertTrue(any("µA" in label for label in tick_text))
        self.assertFalse(any("^" in label or "e-" in label for label in tick_text))
        self.assertEqual(full.axis.yaxis.get_offset_text().get_text(), "")
