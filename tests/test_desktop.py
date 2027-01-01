import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from docx import Document

from app import EXAMPLE, Preferences, TextBlock, Window, application


class Desktop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = application()

    def setUp(self):
        self.window = Window()
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.dirty = False
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()

    def test_demo_edit_export_no_network(self):
        with (
            tempfile.TemporaryDirectory() as td,
            patch("resources.urlopen", side_effect=AssertionError("unexpected network")),
        ):
            w = self.window
            w.open_example()
            self.app.processEvents()
            self.assertTrue(w.save.isEnabled())
            cells = w.content.widget().findChildren(TextBlock)
            self.assertEqual(len(cells), 8)
            self.assertTrue(cells[0].isReadOnly())
            self.assertFalse(cells[1].isReadOnly())
            cells[1].setPlainText("Edited title")
            self.assertTrue(w.dirty)
            w.copy_page()
            self.assertIn("Edited title", self.app.clipboard().text())
            out = Path(td) / "result.docx"
            with patch(
                "app.QFileDialog.getSaveFileName", return_value=(str(out), "Word document (*.docx)")
            ):
                w.save_as()
            self.assertEqual(Document(out).tables[0].cell(1, 1).text, "Edited title")
            self.assertFalse(w.dirty)

    def test_preferences_and_swap(self):
        w = self.window
        w.open_file(EXAMPLE)
        w.src.setCurrentIndex(w.src.findData("fr"))
        w.swap_languages()
        self.assertEqual((w.src.currentData(), w.tgt.currentData()), ("en", "fr"))
        dialog = Preferences(w, w.options, w.count)
        dialog.text.setPlainText("door = porte")
        dialog.accept()
        self.assertEqual(dialog.values["terms"], {"door": "porte"})


if __name__ == "__main__":
    unittest.main()
