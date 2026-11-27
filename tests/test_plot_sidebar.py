import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLCONFIGDIR", "/tmp/adt-matplotlib-tests")

import numpy as np
from PyQt5.QtWidgets import QApplication
import qdarktheme

from csv_handler import CSV_COLUMN_NAMES
from final import AnalogToolboxWindow


class PlotSidebarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        qdarktheme.setup_theme("dark")

    def setUp(self):
        self.window = AnalogToolboxWindow()
        self.addCleanup(self.window.close)

    def load_csv(self):
        # Two widths at identical biases must not mix in a plotted curve.
        data = np.zeros((4, 20))
        fields = {"L": [0.2e-6] * 4, "W": [2e-6, 2e-6, 4e-6, 4e-6],
                  "vgs": [0.5, 0.7, 0.5, 0.7], "vds": [0.9] * 4,
                  "id": [20e-6, 40e-6, 40e-6, 80e-6],
                  "gm": [200e-6, 200e-6, 400e-6, 400e-6],
                  "gds": [10e-6] * 4, "cgg": [10e-15] * 4}
        for key, values in fields.items():
            data[:, CSV_COLUMN_NAMES.index(key)] = values
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name) / "device.csv"
        np.savetxt(path, data, delimiter=",")
        with patch("final.QFileDialog.getOpenFileName", return_value=(str(path), "")):
            self.window.load_csv_clicked()
        self.assertEqual(self.window.data_source_type, "csv")
        return temp.name

    def test_csv_width_selection_and_reload(self):
        self.load_csv()
        window = self.window
        self.assertTrue(window.width_combo.isEnabled())
        np.testing.assert_allclose(window.plot_states[0]["y_data"], [20e-6, 40e-6])
        window.width_combo.setCurrentIndex(1)
        np.testing.assert_allclose(window.plot_states[0]["y_data"], [40e-6, 80e-6])
        window.plot_tabs.setCurrentIndex(1)
        window.width_combo.setCurrentIndex(0)
        window.plot_tabs.setCurrentIndex(0)
        self.assertEqual(window.width_combo.currentIndex(), 1)
        window.plot_tabs.setCurrentIndex(1)
        self.assertEqual(window.width_combo.currentIndex(), 0)
        window.import_plot_combo.setCurrentIndex(0)
        window.import_plot_button.click()
        self.assertEqual(window.width_combo.currentIndex(), 1)
        np.testing.assert_allclose(window.plot_states[1]["y_data"], [40e-6, 80e-6])
        self.load_csv()
        self.assertEqual(window.width_combo.currentIndex(), 0)
        self.assertIsNone(window.plot_states[0])
        np.testing.assert_allclose(window.plot_states[1]["y_data"], [20e-6, 40e-6])

    def test_lookup_button_loads_csv_and_cancel_preserves_plot(self):
        directory = self.load_csv()
        with patch("final.QFileDialog.getOpenFileName", return_value=(str(Path(directory) / "device.csv"), "")):
            self.window.open_lut_button.click()
        self.assertEqual(self.window.source_display.text(), "device.csv")
        state = self.window.plot_states[0]
        with patch("final.QFileDialog.getOpenFileName", return_value=("", "")):
            self.window.open_lut_button.click()
        self.assertIs(self.window.plot_states[0], state)

    def test_quick_charts_use_selected_plot_and_preserve_bias(self):
        self.assertTrue(all(not button.isEnabled() for button in self.window.design_chart_buttons))
        self.load_csv()
        window = self.window
        window.width_combo.setCurrentIndex(1)
        first = window.plot_states[0]
        window.plot_tabs.setCurrentIndex(2)
        window.design_chart_buttons[1].click()
        chart = window.plot_states[2]
        np.testing.assert_allclose(chart["x_data"], [5, 10])
        np.testing.assert_allclose(chart["y_data"], [400e-6 / (2 * np.pi * 10e-15)] * 2)
        self.assertEqual(chart["y_scale"], "log")
        self.assertEqual(chart["controls"]["sweep_combo"], "VGS")
        self.assertEqual(window.width_combo.currentIndex(), 1)
        self.assertIs(window.plot_states[0], first)
        window.design_chart_buttons[3].click()
        self.assertEqual(window.sweep_combo.currentText(), "VDS")
        self.assertFalse(window.vds_spin.isEnabled())
        self.assertTrue(window.vgs_spin.isEnabled())
        self.assertEqual(window.yscale_combo.currentText(), "Linear")

    def test_design_overview_uses_current_bias_for_all_plots(self):
        self.load_csv()
        window = self.window
        window.plot_all_button.click()
        window.plot_tabs.setCurrentIndex(2)
        window.width_combo.setCurrentIndex(1)
        window.design_overview_button.click()
        self.assertEqual(window.active_plot_index, 2)
        self.assertEqual([state["x_name"] for state in window.plot_states],
                         ["vgs", "gmid", "gmid", "vds"])
        for state in window.plot_states:
            self.assertEqual(state["controls"]["width_combo"], 4e-6)
        window.plot_tabs.setCurrentIndex(1)
        self.assertEqual(window.yaxis_combo.currentText(), "ft")
        self.assertEqual(window.yscale_combo.currentText(), "Log")

    def test_missing_quantities_disable_only_affected_charts(self):
        self.load_csv()
        del self.window.plot_data_source["ft"]
        self.window.update_design_charts()
        self.assertFalse(self.window.design_chart_buttons[1].isEnabled())
        self.assertTrue(self.window.design_chart_buttons[0].isEnabled())
        self.assertFalse(self.window.design_overview_button.isEnabled())

    def test_plot_tabs_restore_import_and_clear_independent_settings(self):
        self.load_csv()
        window = self.window
        window.yaxis_combo.setCurrentText("gmid")
        first = window.plot_states[0]["y_data"].copy()
        window.plot_tabs.setCurrentIndex(1)
        window.yaxis_combo.setCurrentText("gm")
        window.plot_tabs.setCurrentIndex(0)
        self.assertEqual(window.yaxis_combo.currentText(), "gmid")
        np.testing.assert_equal(window.plot_states[0]["y_data"], first)
        window.plot_tabs.setCurrentIndex(1)
        self.assertEqual(window.yaxis_combo.currentText(), "gm")
        window.import_plot_combo.setCurrentIndex(0)
        window.import_plot_button.click()
        self.assertEqual(window.yaxis_combo.currentText(), "gmid")
        np.testing.assert_equal(window.plot_states[1]["y_data"], first)
        window.plot_all_button.click()
        self.assertTrue(all(state is not None for state in window.plot_states))
        window.clear_plot_btn.click()
        self.assertIsNone(window.plot_states[1])
        self.assertIsNotNone(window.plot_states[0])
        window.clear_all_button.click()
        self.assertEqual(window.plot_states, [None] * 4)

    @unittest.skipUnless(Path("180nch.mat").exists(), "Bundled LUT not available")
    def test_real_mat_loading_plotting_and_theme(self):
        with patch("final.QFileDialog.getOpenFileName", return_value=("180nch.mat", "")):
            self.window.open_lut_button.click()
        self.assertEqual(self.window.data_source_type, "mat")
        self.assertEqual(self.window.xaxis_combo.currentText(), "VGS")
        self.assertEqual(self.window.yaxis_combo.currentText(), "ID")
        quantities = {self.window.xaxis_combo.itemText(i)
                      for i in range(self.window.xaxis_combo.count())}
        self.assertTrue({"ID", "GM", "gmid", "intrinsic", "ft", "VGS", "W"} <= quantities)
        self.assertTrue(quantities.isdisjoint({"TEMP", "CORNER", "INFO"}))
        self.assertEqual(len(self.window.plot_states[0]["y_data"]), 73)
        self.assertFalse(self.window.width_combo.isEnabled())
        self.window.yaxis_combo.setCurrentText("gmid")
        self.assertTrue(np.isfinite(self.window.plot_states[0]["y_data"]).any())
        self.window.design_overview_button.click()
        self.assertEqual([state["x_name"] for state in self.window.plot_states],
                         ["VGS", "gmid", "gmid", "VDS"])
        for index, button in enumerate(self.window.design_chart_buttons):
            button.click()
            state = self.window.plot_states[0]
            expected = self.window.design_chart_fields(index)
            self.assertEqual((state["x_name"], state["y_name"]), expected)
            self.assertTrue(np.isfinite(state["y_data"]).any())
        self.window.toggle_theme()
        self.assertEqual(self.window.axes[0].get_facecolor(), (1, 1, 1, 1))
        self.window.plot_all_button.click()
        self.assertTrue(all(state is not None for state in self.window.plot_states))
        self.window.clear_all_button.click()
        self.assertEqual(self.window.plot_states, [None] * 4)


if __name__ == "__main__":
    unittest.main()
