# -*- coding: utf-8 -*-
"""Проверки комплекта обращения Mekyla Barbosov для Ofek Tsedek."""
import re
import unittest
from pathlib import Path
from urllib.parse import urlparse
from zipfile import ZipFile

from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE as RT


ROOT = Path(__file__).resolve().parent.parent
CASE = ROOT / "Обращения" / "ОГП — Mekyla Barbosov — Ofek Tsedek"
BB_DIR = CASE / "BB-коды"
REPORT = CASE / "Отчёт заместителю Генерального прокурора.docx"
BUNDLE = CASE / "Комплект BB-кодов.zip"
GOOGLE_LAW = (
    "https://docs.google.com/document/d/"
    "1bfbdtSqz28zIKlfKwF40v6Chr2M55dreQbRoIod-m2Y/edit?usp=sharing"
)


class MekylaPackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = sorted(BB_DIR.glob("*.txt"))
        cls.texts = {p.name[:2]: p.read_text(encoding="utf-8") for p in cls.files}
        cls.doc = Document(REPORT)
        cls.report = "\n".join(
            [p.text for p in cls.doc.paragraphs]
            + [cell.text for table in cls.doc.tables for row in table.rows for cell in row.cells]
        )

    def test_separate_numbered_drafts_and_zip_match(self):
        self.assertEqual(list(self.texts), [f"{n:02d}" for n in range(1, 12)])
        with ZipFile(BUNDLE) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(set(z.namelist()), {p.name for p in self.files})
            for path in self.files:
                self.assertEqual(z.read(path.name), path.read_bytes(), path.name)

    def test_every_bbcode_document_is_balanced(self):
        tag = re.compile(r"\[(/?)(FONT|CENTER|RIGHT|B|SIZE|URL)(?:=[^\]]*)?\]", re.I)
        for path in self.files:
            with self.subTest(path=path.name):
                text = path.read_text(encoding="utf-8")
                self.assertTrue(text.startswith("[FONT=Times New Roman]\n"))
                self.assertTrue(text.rstrip().endswith("[/FONT]"))
                stack = []
                for match in tag.finditer(text):
                    closing, name = match.group(1), match.group(2).upper()
                    if closing:
                        self.assertTrue(stack, match.group(0))
                        self.assertEqual(stack.pop(), name, match.group(0))
                    else:
                        stack.append(name)
                self.assertEqual(stack, [])
                for url in re.findall(r"\[URL=([^\]]+)\]", text, re.I):
                    self.assertEqual(urlparse(url).scheme, "https")
                    self.assertTrue(urlparse(url).netloc)
                self.assertNotIn("Marcus Nomad", text)

    def test_all_fifteen_requests_are_answered_and_mapped(self):
        for key in ("02", "09"):
            labels = re.findall(r"\[B\](\d{1,2})\.\s", self.texts[key])
            self.assertEqual(labels, [str(n) for n in range(1, 16)], key)
        request_table = next(table for table in self.doc.tables
                             if table.rows[0].cells[0].text == "№")
        self.assertEqual([row.cells[0].text for row in request_table.rows[1:]],
                         [str(n) for n in range(1, 16)])
        self.assertIn("промежуточным", self.texts["02"])
        self.assertIn("фактическое решение по статье 74", self.texts["09"])

    def test_proceedings_and_unperformed_actions_are_not_conflated(self):
        organizational = self.texts["01"]
        self.assertIn("не является повторным принятием", organizational)
        self.assertIn("№ 2068", organizational)
        self.assertIn("№ 2110", organizational)
        self.assertIn("не является итоговым решением о виновности", organizational)
        self.assertIn("отсутствие ордера само по себе", organizational)
        self.assertIn("Настоящий пункт не означает, что дело уже возбуждено", self.texts["03"])
        self.assertIn("не является решением о продлении срока", self.texts["03"])
        self.assertIn("не является поручением начать досудебное разбирательство", self.texts["04"])
        self.assertIn("не означает передачи мне Вашего производства", self.texts["05"])
        self.assertIn("Ордер AI в отношении него на момент подготовки настоящего обращения отсутствует", self.texts["06"])
        self.assertIn("ордер Access to Investigation № {номер}", self.texts["07"])
        self.assertIn("Ордер Access to Investigation в отношении Генерального прокурора № {номер}", self.texts["08"])
        self.assertIn("После проверки указать, было ли именно постановление № 2110", self.texts["11"])

    def test_report_separates_sources_and_material_uncertainties(self):
        for item in (
            "357.txt", "360.txt", "собраны вместе после поста № 11",
            "Все 15 обнаруженных ссылок", "не открылись", "Google-документ",
            "не идентичен текущему локальному срезу", "статья 34",
            "не удостоверенная историческая редакция", "ордера не доказывает",
            "не позднее 24 часов", "не устанавливает сама по себе общий 24-часовой срок",
            "право заместителя налагать дисциплинарные взыскания",
            "фактическую регистрацию, публикацию, отправку",
        ):
            self.assertIn(item.lower(), self.report.lower(), item)
        self.assertNotIn("Marcus Nomad", self.report)
        self.assertNotIn("правила проекта", self.report.lower())
        self.assertNotIn("{", self.report)

    def test_report_references_and_docx_integrity(self):
        with ZipFile(REPORT) as z:
            self.assertIsNone(z.testzip())
        links = [rel.target_ref for rel in self.doc.part.rels.values()
                 if rel.reltype == RT.HYPERLINK and rel.is_external]
        self.assertIn(GOOGLE_LAW, links)
        self.assertIn("https://forum.majestic-rp.ru/threads/iskovoye-zayavleniye-no360.3750357/post-11858304", links)
        self.assertIn("https://forum.majestic-rp.ru/threads/ugolovnyi-kodeks-shtata-san-andreas.3727266/", links)
        self.assertIn("https://forum.majestic-rp.ru/threads/administrativnyi-kodeks-shtata-san-andreas.3727269/", links)
        self.assertEqual(len(self.doc.tables), 5)
        self.assertGreaterEqual(len(self.doc.paragraphs), 80)
        for link in links:
            self.assertEqual(urlparse(link).scheme, "https")
            self.assertTrue(urlparse(link).netloc)

    def test_material_dates_and_conditional_deadlines(self):
        for item in ("24.11.2026 в 19:33", "28.11 23:54", "29.11 21:09",
                     "01.12 23:54", "30.11 23:59", "01.12 23:32",
                     "15 000", "№ 2010", "№ 2011", "№ 2068", "№ 2110"):
            self.assertIn(item, self.report)
        self.assertIn("не окончательный вывод о просрочке", self.report)
        self.assertIn("в представленных материалах апелляции нет", self.report.lower())
        self.assertIn("отсутствия отношения авторизующего лица к предмету", self.texts["06"])


if __name__ == "__main__":
    unittest.main()
