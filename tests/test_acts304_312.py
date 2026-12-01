# -*- coding: utf-8 -*-
"""Проверки новых сравнительных проектов и их совместимости с ACT. 301-303."""
import hashlib
import json
import re
import shutil
import sys
import unittest
import zipfile
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import unquote

from docx import Document
from docx.oxml.ns import qn
from lxml import etree

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
import build_acts304_312 as new
from test_draft_cross_references import forbidden_references


class Acts304To312Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.specs = new.specs()
        cls.by_number = {s.bill["num"]: s for s in cls.specs}
        cls.patches = [patch for spec in cls.specs for patch in spec.patches]

    def find_patch(self, number, locator):
        hits = [p for p in self.by_number[number].patches if p.locator == locator]
        self.assertEqual(len(hits), 1, (number, locator))
        return hits[0]

    def doc(self, number):
        spec = self.by_number[number]
        return Document(new.OUT / spec.folder / spec.bill["file"])

    def test_expected_projects_are_separate_and_preliminary(self):
        self.assertEqual(list(self.by_number), list(range(304, 313)))
        self.assertEqual(len({s.folder for s in self.specs}), 9)
        for spec in self.specs:
            n = spec.bill["num"]
            with self.subTest(act=n):
                folder = new.OUT / spec.folder
                files = list(folder.glob("*.docx"))
                self.assertEqual(len(files), 1)
                self.assertEqual(files[0].name, spec.bill["file"])
                self.assertTrue(files[0].name.startswith(f"ACT.{n}."))
                self.assertTrue((folder / "ПОЯСНЕНИЕ К ПАПКЕ.md").is_file())
                self.assertIn("Номер предварительный", (folder / "ПОЯСНЕНИЕ К ПАПКЕ.md").read_text())
                self.assertEqual(spec.bill["date"], "")
        tech = new.OUT / self.by_number[312].folder
        self.assertIn("технические исправления", tech.name)
        self.assertNotEqual(tech, new.OUT / self.by_number[311].folder)

    def test_all_comparisons_are_full_text_source_fragments(self):
        # Each old quotation must occur exactly once in the relevant article of
        # posts[0].lines, including text omitted by some section parsers.
        for p in self.patches:
            with self.subTest(act=p.bill, locator=p.locator):
                if p.kind == "replace":
                    self.assertEqual(new.article(p.source, p.article).count(p.old), 1)
                elif p.kind == "add_part":
                    pattern = rf"^ч\.\s*{re.escape(p.marker)}(?:\.(?!\d)|\s|$)"
                    self.assertIsNone(re.search(pattern, new.article(p.source, p.article), re.I | re.M))
                elif p.kind == "add_article":
                    heads = [m.group(1) for line in new.source_lines(p.source)
                             if (m := new.ARTICLE_HEAD.match(line))]
                    self.assertNotIn(p.marker, heads)
                else:
                    self.fail(f"Неизвестный вид изменения: {p.kind}")

    def test_replacements_do_not_overlap_and_apply_together(self):
        groups = {}
        for p in self.patches:
            if p.kind == "replace":
                groups.setdefault((p.source, p.article), []).append(p)
        for (source, number), edits in groups.items():
            original = new.article(source, number)
            spans = []
            for p in edits:
                start = original.index(p.old)
                end = start + len(p.old)
                for a, b, prior in spans:
                    self.assertTrue(end <= a or start >= b, (p.locator, prior))
                spans.append((start, end, p.locator))
            combined = original
            for p in edits:
                self.assertEqual(combined.count(p.old), 1, p.locator)
                combined = combined.replace(p.old, p.new, 1)
            for p in edits:
                self.assertIn(p.new, combined, p.locator)
        # The additions target different parts of PC articles modified above.
        self.assertEqual({(p.source, p.article, p.marker) for p in self.patches if p.kind == "add_part"},
                         {(new.PC, "19", "1.1"), (new.PC, "29", "8")})

    def test_docx_text_font_tables_and_metadata(self):
        names = re.compile(r"(?:Процессуальн\w+|Трудов\w+) кодекс\w* штата Сан-Андреас|Закон\w* «[^»]+»", re.I)
        bold_count = 0
        for spec in self.specs:
            number = spec.bill["num"]
            path = new.OUT / spec.folder / spec.bill["file"]
            with self.subTest(act=number):
                with zipfile.ZipFile(path) as archive:
                    self.assertIsNone(archive.testzip())
                    self.assertFalse(any(name.startswith("word/media/") for name in archive.namelist()),
                                     "Графическая подпись образца должна быть удалена")
                    app = etree.fromstring(archive.read("docProps/app.xml"))
                    ns = "{http://schemas.openxmlformats.org/officeDocument/2006/extended-properties}"
                    self.assertIsNone(app.find(ns + "Pages"), "Не переносить счётчик страниц образца")
                doc = Document(path)
                self.assertEqual(doc.paragraphs[0].text, f"ACT. {number}")
                self.assertEqual(doc.paragraphs[3].text, "")
                self.assertEqual(doc.paragraphs[5].text, "ЗАКОНОПРОЕКТ")
                self.assertIn("SECTION 1", doc.paragraphs[8].text)
                self.assertIn("SECTION. 2", doc.paragraphs[10].text)
                self.assertEqual(len(doc.tables), 1)
                table = doc.tables[0]
                self.assertEqual([c.text for c in table.rows[0].cells],
                                 ["настоящая редакция", "предложенный вариант"])
                self.assertEqual(len(table.rows), len(spec.bill["rows"]) + 1)
                section = doc.sections[0]
                footer = section.footer
                footer_text = " ".join(p.text for p in footer.paragraphs)
                self.assertIn("Attest: __________________", footer_text)
                self.assertNotIn("Marcus Nomad", footer_text)
                self.assertFalse(footer._element.xpath(".//w:drawing"))
                self.assertIn("PAGE", footer._element.xpath(".//w:instrText/text()"))
                self.assertTrue(table.rows[0]._tr.xpath("./w:trPr/w:tblHeader"))
                table_width = int(table._tbl.tblPr.find(qn("w:tblW")).get(qn("w:w")))
                indent = int(table._tbl.tblPr.find(qn("w:tblInd")).get(qn("w:w")))
                left_edge = section.left_margin.twips + indent
                self.assertGreaterEqual(left_edge, 432)
                self.assertLessEqual(left_edge + table_width, section.page_width.twips - 432)
                for row, (left, right) in zip(table.rows[1:], spec.bill["rows"]):
                    self.assertEqual(row.cells[0].text, new.plain(left))
                    self.assertEqual(row.cells[1].text, new.plain(right))
                    self.assertEqual(forbidden_references(row.cells[1].text.split("\n", 2)[2]), [])
                paragraphs = list(doc.paragraphs)
                for row in table.rows:
                    for cell in row.cells:
                        paragraphs.extend(cell.paragraphs)
                text = "\n".join(p.text for p in paragraphs)
                self.assertNotRegex(text, r"[—–]")
                self.assertNotRegex(text, r"\bID\b")
                self.assertNotRegex(text.lower(), r"игров\w*\s+правил")
                for paragraph in paragraphs:
                    for run in paragraph.runs:
                        if not run.text:
                            continue
                        self.assertEqual(run.font.name, "Times New Roman")
                        if names.search(run.text):
                            bold_count += 1
                            self.assertTrue(run.bold, run.text)
                self.assertFalse(doc.core_properties.author)
                self.assertFalse(doc.core_properties.last_modified_by)
        self.assertGreater(bold_count, 40)

    def test_department_names_and_ogp_scope(self):
        dea = self.find_patch(304, "Глава V, статья 22").new
        self.assertIn("DEA", dea)
        self.assertIn("в пределах полномочий Бюро", dea)
        self.assertNotIn("Drug Enforcement", dea)  # official expansion not in the snapshot
        for path in (ROOT / "Законодательная база").glob("*.json"):
            self.assertNotRegex(path.read_text(encoding="utf-8"), r"\bDEA\b", path.name)
        cid = self.find_patch(304, "Статья 18, часть 1, пункт «и»").new
        self.assertIn("Criminal Investigative Division", cid)
        self.assertNotIn("Criminal Investigation Department", cid)
        search = self.find_patch(305, "Статья 29, часть 8").new
        for phrase in ("Прокурор", "старший прокурор", "заместитель Генерального прокурора",
                       "Генеральный прокурор", "уполномоченный", "задержанного", "карманы",
                       "сумки", "документы", "первичный и вторичный", "неприкосновенности",
                       "Обязательность вторичного обыска в случаях"):
            self.assertIn(phrase, search)
        self.assertNotRegex(search.lower(), r"(?:применять|использовать)\s+наручник")

    def test_other_department_observations_are_qualified(self):
        def lines(name):
            data = json.loads((ROOT / "Законодательная база" / name).read_text(encoding="utf-8"))
            return data["posts"][0]["lines"]

        lspd = lines("Устав Департамента полиции Лос-Сантос.json")
        start = next(i for i, line in enumerate(lspd) if line.startswith("Статья 7."))
        end = next(i for i, line in enumerate(lspd) if line.startswith("Статья 8."))
        listing = "\n".join(lspd[start:end])
        other_provisions = "\n".join(lspd[end:])
        for name in ("Alpha", "MCD", "CTRT"):
            with self.subTest(department=name):
                self.assertNotRegex(listing, rf"\b{name}\b")
                self.assertRegex(other_provisions, rf"\b{name}\b")
        sang = lines("San-Andreas National Guard Устав внутренней службы.json")
        usaf = next(line for line in sang if line.startswith("15.3.8."))
        alpha = next(line for line in sang if line.startswith("15.3.9."))
        self.assertIn("US Air Force [USAF]", usaf)
        self.assertIn("службы в AF", usaf)
        self.assertIn("Alpha Force [AF]", alpha)
        note = (new.OUT / self.by_number[304].folder / "ПОЯСНЕНИЕ К ПАПКЕ.md").read_text()
        self.assertIn("следует уточнить", note)

    def test_present_prosecutor_and_supervisor_are_distinct(self):
        part = self.find_patch(306, "Статья 19, часть 1.1").new
        for phrase in ("частями 1 и 4 настоящей статьи", "другой прокурор не принял вызов",
                       "не участвует в задержании", "гласно объявить", "принявшего вызов",
                       "решение в порядке части 2", "частям 1 и 4", "не требуется",
                       "не считается принявшим", "прекращает участие", "начальство задержанного"):
            self.assertIn(phrase, part)
        proof = self.find_patch(306, "Статья 19, часть 2").new
        self.assertIn("при присутствии", proof)
        self.assertIn("принявшего вызов или принявшего задержание к рассмотрению", proof)
        self.assertIn("Указанный сотрудник Офиса Генерального прокурора дает оценку", proof)
        self.assertIn("В случае, если указанный сотрудник", proof)
        self.assertIn("При невозможности прибытия руководства", proof)
        timer = self.find_patch(306, "Статья 20, часть 2, пункт «в»").new
        self.assertIn("вызова сотрудника Офиса Генерального прокурора", timer)
        self.assertIn("либо разбирательства с участием хотя бы одного из них", timer)
        # ACT. 301/302 change other provisions; radio restrictions remain untouched.
        locators = {p.locator for p in self.by_number[306].patches}
        self.assertNotIn("Статья 19, часть 1", locators)
        self.assertNotIn("Статья 19, часть 1, примечание 4", locators)
        self.assertNotIn("Статья 20, часть 3", locators)
        note = (new.OUT / self.by_number[306].folder / "ПОЯСНЕНИЕ К ПАПКЕ.md").read_text()
        self.assertIn("Последнее предложение новой части 1.1 ACT. 306 тогда не включается", note)

    def test_search_grounds_and_ib_guarantees(self):
        pc = self.find_patch(307, "Статья 29, часть 1").new
        self.assertIn("только во время задержания и (или) ареста либо в случае", pc)
        self.assertIn("За исключением иных случаев, предусмотренных настоящим Кодексом", pc)
        source = new.article(new.PC, "29")
        self.assertIn("ч. 4. Подозреваемый может быть подвергнут", source)
        self.assertIn("ч. 7. Если служебная собака среагировала", source)
        fib = self.find_patch(307, "Статья 9, часть 1, пункт «и» о проверке и досмотре").new
        self.assertIn("досмотр находящихся при них вещей", fib)
        self.assertIn("Процессуальным кодексом", fib)
        appearance = self.find_patch(308, "Статья 21.1, часть 2, обязательство о явке").new
        self.assertIn("ходатайствовать перед прокурором или судом", appearance)
        self.assertNotIn("выносить постановление о наложении", appearance)
        evidence = self.find_patch(308, "Статья 21.4, часть 2").new
        self.assertIn("без согласования", evidence)
        self.assertIn("частью 3 настоящей статьи", evidence)
        self.assertIn("допустимость каждого доказательства", evidence)
        self.assertIn("сама по себе не делает материалы недопустимыми", evidence)

    def test_302_and_309_have_a_resolvable_shared_note(self):
        p = self.find_patch(309, "Статья 19, часть 1, примечание 2, второе предложение")
        existing = next(new.OUT.glob("Законопроекты 302 - */*.docx"))
        doc = Document(existing)
        rows = [row for row in doc.tables[0].rows[1:]
                if "Статья 19, часть 1, примечание 2" in row.cells[0].text]
        self.assertEqual(len(rows), 1)
        proposed302 = rows[0].cells[1].text
        self.assertEqual(proposed302.count(p.old), 1)
        consolidated = proposed302.replace(p.old, p.new, 1)
        self.assertIn("пункте «е» части 1 статьи 18", consolidated)
        self.assertIn("в кратчайшие сроки", consolidated)
        self.assertIn("в порядке части 3 настоящей статьи", consolidated)
        self.assertNotIn("по первому требованию обязуется прекратить", consolidated)
        self.assertNotIn("..", consolidated)
        note = (new.OUT / self.by_number[309].folder / "ПОЯСНЕНИЕ К ПАПКЕ.md").read_text()
        self.assertIn("сохранить предлагаемое ACT. 302 первое предложение", note)
        # Сверяем полную совместную редакцию, а не только инструкцию.
        complete_note = consolidated.split("\n", 2)[2].replace("Примечание 2:\n", "Примечание 2: ")
        self.assertIn(complete_note, note)
        source = new.article(new.PC, "19")
        self.assertNotIn("..", source.replace(p.old, p.new, 1).split("Примечание 2:", 1)[1]
                         .split("Примечание 3:", 1)[0])

    def test_no_unapproved_change_to_article_2_or_old_projects(self):
        self.assertFalse(any(p.source == new.PC and p.article == "2" for p in self.patches))
        for n in (301, 302, 303):
            path = next(new.OUT.glob(f"Законопроекты {n} - */ACT.{n}.*.docx"))
            expected = {
                301: "4f823a83c5c22c468496bcfa4cd7f48b4429bfbecb00fc91e454d9429ba89078",
                302: "6fd81a302a810b6b240880263cd222a75f0a5029387d274454e91be638d80ec1",
                303: "8dd8dc6cdd745c9623a58347a4d8facc3257c185304785c34c7dc4cbf97b2037",
            }[n]
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), expected)
        suspension = self.find_patch(310, "Статья 18, часть 3, второе предложение").new
        self.assertIn("перед компетентным органом", suspension)
        self.assertIn("приостановлении применения закона", suspension)
        self.assertNotIn("своим постановлением временно приостановить", suspension)
        force = self.find_patch(311, "Статья 18, часть 1, пункт 6").new
        self.assertIn("настоящим Законом", force)
        self.assertIn("Процессуальным кодексом", force)
        self.assertNotIn("малейшей угрозе", force)

    def test_technical_changes_are_the_identified_fixes(self):
        self.assertEqual(len(self.by_number[312].patches), 12)
        lawyer = self.find_patch(312, "Статья 18, часть 4")
        self.assertEqual(lawyer.new, lawyer.old.replace("п. «к» ч. 1", "п. «л» ч. 1"))
        fib9 = new.article(new.FIB, "9")
        self.assertEqual(len(re.findall(r"^и\)", fib9, re.M)), 2)
        self.assertEqual(len(re.findall(r"^м\)", fib9, re.M)), 0)
        renamed = self.find_patch(312, "Статья 9, часть 1, пункт об экспертизах")
        self.assertEqual(renamed.new, "м)" + renamed.old[2:])
        self.assertFalse(any(p.article == "20" and p.source == new.PC and "пункт «е»" in p.locator
                             for p in self.by_number[312].patches))

    def test_index_links_resolve(self):
        index = new.OUT / "README.md"
        text = index.read_text(encoding="utf-8")
        links = re.findall(r"\]\(([^)]+)\)", text)
        self.assertEqual(len(links), 18)  # отдельные документы и пояснения
        for link in links:
            with self.subTest(link=link):
                self.assertTrue((index.parent / unquote(link)).is_file())

    def test_bundle_contains_exact_current_documents_and_notes(self):
        expected = {"README.md": new.OUT / "README.md"}
        for spec in self.specs:
            folder = new.OUT / spec.folder
            for path in (folder / spec.bill["file"], folder / "ПОЯСНЕНИЕ К ПАПКЕ.md"):
                expected[path.relative_to(new.OUT).as_posix()] = path
        with zipfile.ZipFile(new.BUNDLE) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(len(archive.namelist()), 19)
            self.assertEqual(set(archive.namelist()), set(expected))
            for name, path in expected.items():
                with self.subTest(file=name):
                    self.assertEqual(archive.read(name), path.read_bytes())

    def test_isolated_rebuild_produces_unsigned_bundle(self):
        # Не перезаписываем сданные документы при проверке самого сборщика.
        with TemporaryDirectory() as temporary:
            target = Path(temporary)
            shutil.copy2(new.OUT / "README.md", target / "README.md")
            for spec in self.specs:
                folder = target / spec.folder
                folder.mkdir()
                shutil.copy2(new.OUT / spec.folder / "ПОЯСНЕНИЕ К ПАПКЕ.md", folder)
            bundle = target / "ACT.304-312.Комплект.zip"
            with patch.object(new, "OUT", target), patch.object(new, "BUNDLE", bundle), redirect_stdout(StringIO()):
                new.main()
            with zipfile.ZipFile(bundle) as archive:
                self.assertIsNone(archive.testzip())
                self.assertEqual(len(archive.namelist()), 19)
            for spec in self.specs:
                path = target / spec.folder / spec.bill["file"]
                doc = Document(path)
                self.assertIn("Attest: __________________", doc.sections[0].footer.paragraphs[-1].text)
                self.assertFalse(doc.sections[0].footer._element.xpath(".//w:drawing"))
                for row, (left, right) in zip(doc.tables[0].rows[1:], spec.bill["rows"]):
                    self.assertEqual(row.cells[0].text, new.plain(left))
                    self.assertEqual(row.cells[1].text, new.plain(right))

    def test_notes_do_not_present_assumptions_as_approved_law(self):
        for spec in self.specs:
            text = (new.OUT / spec.folder / "ПОЯСНЕНИЕ К ПАПКЕ.md").read_text(encoding="utf-8")
            with self.subTest(act=spec.bill["num"]):
                self.assertIn("Номер предварительный", text)
                self.assertIn("официальную актуальность необходимо проверить", text)
                self.assertIn("не является принятым законом", text)
                self.assertIn("повторное одобрение", text)
                self.assertNotRegex(text.lower(), r"(?:игров\w*\s+правил|правил\w*\s+игр)")
        dea_note = (new.OUT / self.by_number[304].folder / "ПОЯСНЕНИЕ К ПАПКЕ.md").read_text()
        self.assertIn("Полное официальное название отдела по локальному срезу не подтверждено", dea_note)

    def test_source_manifests_are_unchanged(self):
        for directory, count in ((ROOT / "Законодательная база", 52),
                                 (ROOT / "Правила проекта", 19)):
            entries = (directory / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(entries), count)
            for entry in entries:
                expected, name = entry.split("  ", 1)
                with self.subTest(file=name):
                    self.assertEqual(hashlib.sha256((directory / name).read_bytes()).hexdigest(), expected)


if __name__ == "__main__":
    unittest.main()
