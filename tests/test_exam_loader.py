from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from core.exam_loader import (
    attach_image_to_exam,
    export_template,
    import_exam_source,
    load_exam_set,
    parse_exam_text,
    save_exam_set,
)


class TestExamLoader(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_parse_bracket_and_shorthand_formats(self) -> None:
        raw = """
        TITLE: Custom Notepad Test
        q1. Hello world passage one.
        Q2: Welcome to the library.
        [Q3]
        IMAGE: photo3.jpg
        q4.
        IMAGE: photo4.png
        [PART3_INTRO]
        Telephone interview about coffee.
        q5. How often do you drink coffee?
        q6. Do you prefer hot or iced coffee?
        q7. Should cafes ban laptops on weekends?
        [PART4_INFO]
        IMAGE: sched.png
        TEXT:
        09:00 AM Opening
        q8. When does it open?
        q9. Is it at 10 AM?
        q10. Tell me all afternoon events.
        q11. Do you agree that remote work is better?
        """
        exam = parse_exam_text(raw, self.tmp)
        self.assertEqual(exam.title, "Custom Notepad Test")
        self.assertEqual(exam.questions[1].text, "Hello world passage one.")
        self.assertEqual(exam.questions[2].text, "Welcome to the library.")
        self.assertEqual(exam.questions[3].image_filename, "photo3.jpg")
        self.assertEqual(exam.questions[4].image_filename, "photo4.png")
        self.assertEqual(exam.part3_intro, "Telephone interview about coffee.")
        self.assertEqual(exam.part4_info_image, "sched.png")
        self.assertIn("09:00 AM Opening", exam.part4_info_text)
        self.assertEqual(exam.questions[10].text, "Tell me all afternoon events.")
        self.assertEqual(exam.questions[11].text, "Do you agree that remote work is better?")

    def test_export_save_and_import_roundtrip(self) -> None:
        src_folder = self.tmp / "src_set"
        export_template(src_folder, title="My Roundtrip Test")
        loaded = load_exam_set(src_folder)
        self.assertEqual(loaded.title, "My Roundtrip Test")

        # Attach a dummy image to Q3
        dummy_img = self.tmp / "sample.png"
        dummy_img.write_bytes(b"\x89PNG\r\n\x1a\n")
        attached_name = attach_image_to_exam(loaded, "q3", dummy_img)
        self.assertEqual(attached_name, "q3.png")
        save_exam_set(loaded)

        exams_root = self.tmp / "exams"
        imported = import_exam_source(src_folder, exams_root)
        self.assertEqual(imported.title, "My Roundtrip Test")
        self.assertTrue((imported.folder_path / "q3.png").exists())


if __name__ == "__main__":
    unittest.main()
