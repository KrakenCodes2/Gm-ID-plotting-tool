import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLCONFIGDIR", "/tmp/adt-matplotlib-tests")

import numpy as np
from matplotlib.backend_bases import MouseEvent
from PyQt5.QtWidgets import QApplication

from final import AnalogToolboxWindow
from plot_measurements import ruler_crossings, nearest_sample
from matlab_handler import extract_matlab_sweep


def plot(x, y, x_scale="linear", y_scale="linear"):
    return dict(x_data=np.array(x, dtype=float), y_data=np.array(y, dtype=float),
                x_scale=x_scale, y_scale=y_scale)


class MeasurementMathTests(unittest.TestCase):
    def test_linear_multiple_crossings_endpoints_and_flat_overlap(self):
        self.assertEqual(ruler_crossings(plot([0, 2, 4], [0, 2, 0]), 1), [1, 3])
        self.assertEqual(ruler_crossings(plot([0, 2, 4], [0, 2, 0]), 2), [2])
        self.assertEqual(ruler_crossings(plot([0, 2, 4], [1, 1, 1]), 1), [0, 2, 4])
        self.assertEqual(ruler_crossings(plot([0, 2], [0, 2]), 3), [])

    def test_log_coordinates_and_invalid_gaps(self):
        np.testing.assert_allclose(ruler_crossings(plot([1, 100], [0, 2], "log"), 1), [10])
        np.testing.assert_allclose(ruler_crossings(plot([0, 2], [1, 100], y_scale="log"), 10), [1])
        self.assertEqual(ruler_crossings(plot([0, 1, 2], [0, np.nan, 2]), 1), [])
        self.assertEqual(ruler_crossings(plot([-1, 2], [0, 2], "log"), 1), [])
        self.assertEqual(ruler_crossings(plot([0, 2], [1, 100], y_scale="log"), 0), [])

    def test_fixed_matlab_bias_is_constant_for_length_sweep(self):
        source = {"L": np.array([[0.18, 0.36]]), "VGS": np.array([[0.5, 0.7, 0.9]]),
                  "VDS": np.array([[0.9]]), "VSB": np.array([[0]]),
                  "ID": np.arange(6).reshape(2, 3, 1, 1)}
        x, y = extract_matlab_sweep(source, "VGS", "ID", "L",
                                  dict(L=0.18, vgs=0.7, vds=0.9, vsb=0))
        np.testing.assert_allclose(x, [0.7, 0.7])
        np.testing.assert_equal(y, [1, 4])


class MeasurementGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = AnalogToolboxWindow()
        self.window.show()
        self.app.processEvents()
        self.addCleanup(self.window.close)
        self.window.draw_plot([0, 1, 2], [0, 1e-6, 2e-6], "VGS", "ID")

    def click(self, canvas, axis, x, y):
        canvas.draw()
        px, py = axis.transData.transform((x, y))
        event = MouseEvent("button_press_event", canvas, px, py, button=1)
        canvas.callbacks.process("button_press_event", event)

    def test_points_ruler_fullscreen_and_clear_share_state(self):
        window = self.window
        window.point_action.trigger()
        self.click(window.canvases[0], window.axes[0], 1, 1e-6)
        self.click(window.canvases[0], window.axes[0], 1, 1e-6)
        self.assertEqual(window.plot_states[0]["points"], [1])
        with patch("final.QInputDialog.getText", return_value=("1.5e-6", True)):
            window.ruler_value_action.trigger()
        self.assertEqual(window.plot_states[0]["ruler"], 1.5e-6)
        self.assertTrue(any("VGS ≈ 1.5" in text.get_text() for text in window.axes[0].texts))
        window.open_full_screen_plot()
        full = window.full_screen_plot_window
        self.addCleanup(full.close)
        self.app.processEvents()
        self.assertEqual([t.get_text() for t in full.axis.texts],
                         [t.get_text() for t in window.axes[0].texts])
        window.ruler_action.trigger()
        self.click(full.canvas, full.axis, 1, 0.5e-6)
        self.assertAlmostEqual(window.plot_states[0]["ruler"], 0.5e-6, delta=1e-8)
        self.assertIn("estimated curve crossing", full.statusBar().currentMessage())
        window.samples_action.trigger()
        self.assertEqual(window.curves[0].get_marker(), "")
        self.assertEqual(full.curve.get_marker(), "")
        full.navigation_toolbar.pan()
        old_ruler = window.plot_states[0]["ruler"]
        self.click(full.canvas, full.axis, 1, 1e-6)
        self.assertEqual(window.plot_states[0]["ruler"], old_ruler)
        window.clear_measurements_action.trigger()
        self.assertEqual(window.plot_states[0]["points"], [])
        self.assertIsNone(window.plot_states[0]["ruler"])
        self.assertEqual(len(full.axis.texts), 0)

    def test_per_plot_lifecycle_and_invalid_rulers(self):
        window = self.window
        window.place_ruler(0, 1e-6)
        window.plot_tabs.setCurrentIndex(1)
        window.draw_plot([0, 1], [1, 2], "VGS", "gmid")
        window.place_ruler(1, 1.5)
        window.clear_measurements()
        self.assertEqual(window.plot_states[0]["ruler"], 1e-6)
        window.plot_tabs.setCurrentIndex(0)
        window.toggle_theme()
        self.assertEqual(window.plot_states[0]["ruler"], 1e-6)
        window.draw_plot([0, 1, 2], [0, 1e-6, 2e-6], "VGS", "ID")
        self.assertEqual(window.plot_states[0]["ruler"], 1e-6)
        window.place_ruler(0, float("nan"))
        self.assertEqual(window.plot_states[0]["ruler"], 1e-6)
        window.draw_plot([0, 1], [2, 3], "VGS", "gmid")
        self.assertIsNone(window.plot_states[0]["ruler"])
        window.place_ruler(0, -1)
        window.yscale_combo.setCurrentText("Log")
        window.draw_plot([0, 1], [2, 3], "VGS", "gmid")
        self.assertIsNone(window.plot_states[0]["ruler"])
        window.place_ruler(0, 0)
        self.assertIsNone(window.plot_states[0]["ruler"])
        window.reset_plots()
        self.assertEqual(window.plot_states, [None] * 4)

    def test_find_vgs_for_gmid_marks_curve_and_reports_all_matches(self):
        window = self.window
        window.draw_plot([0.4, 0.6, 0.8], [20, 10, 20], "VGS", "gmid")
        with patch("final.QInputDialog.getText", return_value=("15", True)) as prompt, \
                patch("final.QMessageBox.information") as result:
            window.find_x_action.trigger()
        self.assertIn("gmid", prompt.call_args.args[2])
        message = result.call_args.args[2]
        self.assertIn("gmid = 15", message)
        self.assertIn("VGS ≈ 500 mV", message)
        self.assertIn("VGS ≈ 700 mV", message)
        self.assertEqual(window.plot_states[0]["ruler"], 15)
        labels = [text.get_text() for text in window.axes[0].texts]
        self.assertIn("gmid = 15 1/V", labels)
        self.assertIn("VGS ≈ 500 mV", labels)

    def test_lookup_cancel_invalid_and_out_of_range(self):
        window = self.window
        window.place_ruler(0, 1e-6)
        for text, accepted in (("2e-6", False), ("bad", True), ("nan", True), ("inf", True)):
            with self.subTest(text=text), \
                    patch("final.QInputDialog.getText", return_value=(text, accepted)), \
                    patch("final.QMessageBox.information") as result:
                window.find_x_action.trigger()
                result.assert_not_called()
                self.assertEqual(window.plot_states[0]["ruler"], 1e-6)
        with patch("final.QInputDialog.getText", return_value=("3e-6", True)), \
                patch("final.QMessageBox.information") as result:
            window.find_x_action.trigger()
        self.assertIn("No matching VGS", result.call_args.args[2])

    def test_lookup_uses_fullscreen_plot_and_log_scale(self):
        window = self.window
        window.plot_tabs.setCurrentIndex(1)
        window.xscale_combo.setCurrentText("Log")
        window.draw_plot([1, 100], [20, 10], "VGS", "gmid")
        window.open_full_screen_plot()
        full = window.full_screen_plot_window
        self.addCleanup(full.close)
        window.plot_tabs.setCurrentIndex(0)
        with patch("final.QInputDialog.getText", return_value=("15", True)), \
                patch("final.QMessageBox.information") as result:
            window.find_x_action.trigger()
        self.assertIs(result.call_args.args[0], full)
        self.assertIn("VGS ≈ 10", result.call_args.args[2])
        self.assertEqual(window.plot_states[1]["ruler"], 15)
        self.assertIsNone(window.plot_states[0]["ruler"])
        self.assertIn("VGS ≈ 10 V", [text.get_text() for text in full.axis.texts])

    def test_log_snap_and_ruler_preserve_zoom_limits(self):
        window = self.window
        window.xscale_combo.setCurrentText("Log")
        window.draw_plot([1, 10, 100], [0, 1e-6, 2e-6], "VGS", "ID")
        axis = window.axes[0]
        window.canvases[0].draw()
        x, y = axis.transData.transform((10, 1e-6))
        self.assertEqual(nearest_sample(window.plot_states[0], axis, x, y), 1)
        self.assertIsNone(nearest_sample(window.plot_states[0], axis, -100, -100))
        axis.set_xlim(2, 20)
        axis.set_ylim(0.2e-6, 1.2e-6)
        before = axis.get_xlim(), axis.get_ylim()
        window.place_ruler(0, 100)
        self.assertEqual((axis.get_xlim(), axis.get_ylim()), before)


if __name__ == "__main__":
    unittest.main()
