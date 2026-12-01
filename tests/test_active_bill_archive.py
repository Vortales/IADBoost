# -*- coding: utf-8 -*-
"""Рабочий пакет и побайтная сохранность перенесённых проектов."""
import hashlib
import re
import sys
import unittest
from pathlib import Path

from docx import Document

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_acts324_337 as drafts

ACTIVE = ROOT / "Законопроекты"
ARCHIVE = ROOT / "Архив/Законопроекты 301-312 до разделения (архив)"
CODE = ROOT / "Архив/Скрипты сборки законопроектов/Выпуски 301-312 до разделения"
OLDER_ARCHIVE = ROOT / "Архив/Законопроекты 299-300 и 304-307 (перенесены в архив)"
ARCHIVE_MANIFEST_SHA = "2bbe3d7153d4bb5a90bc261a43aa09703d97e476682b9b2150a06c6ded2541d4"
OLDER_MANIFEST_SHA = "122c994bf8e7eb02710006e8cd121afe04aca4689396d943bbed117a2c86275f"
TEMPLATE_SHA = "11bf05feeef06c4e939d53a43ef69ace6ec669479023d197e5cb4f2559ae20f8"
ARCHIVED_CODE = {
    "build_act303.py": "03a55a7afa880e9ac8c4c0a470a1b373a3a9f290ea608d0aa478936abdaae831",
    "build_acts301_302.py": "433a6b57bb78086ae31581ce32b85eeb811dc1def2c1b4395b742b5512e525ec",
    "build_acts304_312.py": "b1a94daad7d2e9aa60c209d4a807f8d2a4e62962cbcd9c2a2ffc930e237514b1",
    "test_act303.py": "e01c35b443ed66d0e6549901785c263b197ffbdcf951738c315213e8ac33f0cb",
    "test_active_bill_archive.py": "64270ddaffa9a85adef109de8c95c32706f3ea2ad02bc450a6c0c3e35bcfda63",
    "test_acts301_302.py": "f7660ccf50d12ef5742fe06db3b61de494745799a6f07404af253fe10b04df47",
    "test_acts304_312.py": "a111b4816cfc33e01c6fb917785da0625106aa86d50a3f059cf76bd71080fcba",
    "test_draft_cross_references.py": "3e268e3434acda85f7bb9ed881f2bcc33c54a44d560c7e90e6f097447644d3cd",
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest_files(folder):
    records = {}
    for line in (folder / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        expected, relative = line.split("  ", 1)
        path = Path(relative)
        if path.is_absolute() or ".." in path.parts or relative in records:
            raise ValueError(relative)
        records[relative] = expected
    return records


class ActiveBillsAndArchiveTests(unittest.TestCase):
    def test_only_324_to_337_and_template_are_active(self):
        specs = drafts.specs()
        self.assertEqual([s.bill["num"] for s in specs], list(range(324, 338)))
        self.assertEqual({p.name for p in ACTIVE.iterdir() if p.is_dir()},
                         {s.folder for s in specs} | {"_ШАБЛОН"})
        for spec in specs:
            folder = ACTIVE / spec.folder
            files = list(folder.glob("*.docx"))
            with self.subTest(act=spec.bill["num"]):
                self.assertEqual([p.name for p in files], [spec.bill["file"]])
                self.assertEqual(Document(files[0]).paragraphs[0].text, f"ACT. {spec.bill['num']}")
                self.assertTrue((folder / "ПОЯСНЕНИЕ К ПАПКЕ.md").is_file())
        template = next((ACTIVE / "_ШАБЛОН").glob("*.docx"))
        self.assertEqual(digest(template), TEMPLATE_SHA)
        self.assertTrue((ACTIVE / "ACT.324-337.Комплект.zip").is_file())
        self.assertFalse((ACTIVE / "ACT.304-312.Комплект.zip").exists())

    def test_archived_301_to_312_files_match_pre_move_hashes(self):
        manifest = ARCHIVE / "SHA256SUMS.txt"
        self.assertEqual(digest(manifest), ARCHIVE_MANIFEST_SHA)
        entries = manifest_files(ARCHIVE)
        self.assertEqual(len(entries), 26)
        folders = [p for p in ARCHIVE.iterdir() if p.is_dir()]
        numbers = {int(re.match(r"Законопроекты (\d+) - ", p.name).group(1)) for p in folders}
        self.assertEqual(numbers, set(range(301, 313)))
        self.assertEqual(len(folders), 12)
        for folder in folders:
            with self.subTest(folder=folder.name):
                self.assertEqual(len(list(folder.glob("*.docx"))), 1)
                self.assertTrue((folder / "ПОЯСНЕНИЕ К ПАПКЕ.md").is_file())
                self.assertEqual({p.name for p in folder.iterdir() if p.is_file()},
                                 {Path(name).name for name in entries if Path(name).parts[0] == folder.name})
        for relative, expected in entries.items():
            with self.subTest(file=relative):
                self.assertEqual(digest(ARCHIVE / relative), expected)
        self.assertIn("ACT.304-312.Комплект.zip", entries)
        self.assertIn("Указатель ACT.301-312 (исторический).md", entries)
        self.assertIn("не входят в текущий пакет", (ARCHIVE / "README.md").read_text(encoding="utf-8"))

    def test_old_builders_and_related_tests_are_preserved_in_archive(self):
        for name, expected in ARCHIVED_CODE.items():
            with self.subTest(file=name):
                self.assertEqual(digest(CODE / name), expected)
        for name in ("build_act303.py", "build_acts301_302.py", "build_acts304_312.py"):
            self.assertFalse((ROOT / "tools" / name).exists())
        for name in ("test_act303.py", "test_acts301_302.py", "test_acts304_312.py"):
            self.assertFalse((ROOT / "tests" / name).exists())

    def test_older_archive_was_not_changed(self):
        self.assertEqual(digest(OLDER_ARCHIVE / "SHA256SUMS.txt"), OLDER_MANIFEST_SHA)
        entries = manifest_files(OLDER_ARCHIVE)
        self.assertEqual(len(entries), 12)
        for relative, expected in entries.items():
            with self.subTest(file=relative):
                self.assertEqual(digest(OLDER_ARCHIVE / relative), expected)


if __name__ == "__main__":
    unittest.main()
