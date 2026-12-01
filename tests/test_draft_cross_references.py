# -*- coding: utf-8 -*-
"""В новых нормах номера сохраняются только для отсылок внутри изменяемого акта."""
import re
import sys
import unittest
from pathlib import Path

from docx import Document

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_acts324_337 as drafts

ARTICLE = r"(?:стать(?:я|и|е|ю|ей|ёй|ями|ям|ях)|ст\.)\s*"
NUMBER = r"\d+(?:\.\d+)*(?:(?:\s*,\s*|\s+(?:и|или)\s+|\s*-\s*)\d+(?:\.\d+)*)*"
ACT = (r"(?:Процессуальн\w*\s+кодекс\w*|Уголовн\w*\s+кодекс\w*|"
       r"(?:Конституционн\w*\s+)?закон\w*|Приложени\w*|кодекс\w*|"
       r"Конституци\w*|ПК|УК|КоАП)")
DIRECT = re.compile(
    rf"\b{ARTICLE}{NUMBER}(?:\s+ч\.\s*\d+(?:\.\d+)*)?\s+"
    rf"(?:(?:указанн\w*|данн\w*|этого|его)\s+)?{ACT}\b", re.I)
INDIRECT = re.compile(rf"\b(?:его|этого|указанн\w*)\s+{ARTICLE}{NUMBER}", re.I)
PARENTHETICAL = re.compile(
    rf"\b{ACT}(?:\s+штата\s+[\w-]+)?\s*[,(]\s*"
    rf"(?:(?:част[ьиью]+|ч\.)\s*\d+(?:\.\d+)*\s+)?{ARTICLE}{NUMBER}", re.I)


def forbidden_references(text):
    return [m.group() for pattern in (DIRECT, INDIRECT, PARENTHETICAL)
            for m in pattern.finditer(text)]


class CrossReferenceTests(unittest.TestCase):
    def test_detector_distinguishes_external_and_internal_references(self):
        for text in ("по пункту «е» части 1 статьи 18 Процессуального кодекса",
                     "статьями 17, 18 и 22 Процессуального кодекса",
                     "в порядке статьи 37 указанного Кодекса",
                     "применяется указанный Кодекс в порядке его статьи 2",
                     "по ст. 16 ПК", "Процессуальный кодекс (статья 29)"):
            with self.subTest(text=text):
                self.assertTrue(forbidden_references(text))
        for text in ("по части 2 статьи 23 настоящего Кодекса",
                     "по статье 8 настоящего Закона в порядке Процессуального кодекса",
                     "части 1.3 статьи 5 настоящего Приложения"):
            with self.subTest(text=text):
                self.assertFalse(forbidden_references(text))

    def test_all_new_provisions_avoid_numbered_external_citations(self):
        for spec in drafts.specs():
            path = drafts.OUT / spec.folder / spec.bill["file"]
            doc = Document(path)
            for row, proposal in zip(doc.tables[0].rows[1:], spec.patches):
                body = row.cells[1].text.split("\n", 2)[2]
                with self.subTest(act=spec.bill["num"], locator=proposal.locator):
                    self.assertEqual(forbidden_references(body), [])
                    self.assertEqual(forbidden_references(proposal.new), [])
            narrative = "\n".join(p.text for p in doc.paragraphs)
            self.assertEqual(forbidden_references(narrative), [])

    def test_names_of_cited_acts_are_bold(self):
        names = re.compile(
            r"(?:Процессуальн\w+|Уголовн\w+|Трудов\w+) кодекс\w* штата Сан-Андреас|"
            r"Закон\w* «[^»]+»", re.I)
        found = 0
        for spec in drafts.specs():
            doc = Document(drafts.OUT / spec.folder / spec.bill["file"])
            for row in doc.tables[0].rows[1:]:
                for paragraph in row.cells[1].paragraphs:
                    for run in paragraph.runs:
                        if names.search(run.text):
                            found += 1
                            with self.subTest(act=spec.bill["num"], name=run.text):
                                self.assertTrue(run.bold)
        self.assertGreater(found, 25)


if __name__ == "__main__":
    unittest.main()
