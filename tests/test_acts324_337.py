# -*- coding: utf-8 -*-
"""Независимость, совместимость и качество документов ACT. 324-337."""
import hashlib
import re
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
import build_acts324_337 as draft
import check_docx
from test_draft_cross_references import forbidden_references

PART_HEAD = re.compile(r"^ч\.\s*(\d+(?:\.\d+)*)(?:\.(?!\d)|\s|$)", re.I | re.M)
INTERNAL_RULES = re.compile(r"(?:правил\w*\s+(?:проекта|сервера|игры)|игров\w*\s+правил|\bПГО\b)", re.I)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def order(number):
    return tuple(int(part) for part in number.split("."))


def insert_part(body, patch):
    matches = list(PART_HEAD.finditer(body))
    if any(match.group(1) == patch.marker for match in matches):
        raise AssertionError(f"Часть уже существует: {patch.locator}")
    greater = next((match for match in matches if order(match.group(1)) > order(patch.marker)), None)
    if greater:
        pos = greater.start()
    else:
        tail = re.search(r"^(?:Глава|Раздел)\s+", body, re.I | re.M)
        pos = tail.start() if tail else len(body)
    left, right = body[:pos].rstrip("\n"), body[pos:].lstrip("\n")
    return left + "\n" + patch.new + ("\n" + right if right else "")


def apply_specs(specs, original):
    """Применить выбранные проекты к базовым статьям, а не к другим проектам."""
    keys = {(p.source, p.article) for s in specs for p in s.patches}
    state = {key: original[key] for key in keys}
    for spec in specs:
        for item in spec.patches:
            key = item.source, item.article
            if item.kind == "replace":
                body = state[key]
                if body is None or body.count(item.old) != 1:
                    raise AssertionError(f"ACT. {item.bill}: исходный текст изменился: {item.locator}")
                state[key] = body.replace(item.old, item.new, 1)
            elif item.kind == "add_part":
                state[key] = insert_part(state[key], item)
            elif item.kind == "add_article":
                if state[key] is not None:
                    raise AssertionError(f"Статья уже существует: {item.locator}")
                state[key] = item.new
            else:
                raise AssertionError(item.kind)
    return state


class Acts324To337Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.specs = draft.specs()
        cls.by_number = {s.bill["num"]: s for s in cls.specs}
        cls.patches = [p for s in cls.specs for p in s.patches]
        cls.original = {}
        for p in cls.patches:
            key = p.source, p.article
            if key in cls.original:
                continue
            cls.original[key] = None if p.kind == "add_article" else draft.article(*key)

    def find_patch(self, number, locator):
        matches = [p for p in self.by_number[number].patches if p.locator == locator]
        self.assertEqual(len(matches), 1, (number, locator))
        return matches[0]

    def doc(self, number):
        spec = self.by_number[number]
        return Document(draft.OUT / spec.folder / spec.bill["file"])

    def test_projects_have_distinct_topics_and_preliminary_numbers(self):
        self.assertEqual(list(self.by_number), list(range(324, 338)))
        self.assertEqual(len({s.folder for s in self.specs}), 14)
        self.assertEqual(len({s.topic for s in self.specs}), 14)
        self.assertEqual({n: len(self.by_number[n].patches) for n in (324, 325, 332, 333, 337)},
                         {324: 1, 325: 1, 332: 1, 333: 1, 337: 12})
        for spec in self.specs:
            number = spec.bill["num"]
            note = (draft.OUT / spec.folder / "ПОЯСНЕНИЕ К ПАПКЕ.md").read_text(encoding="utf-8")
            with self.subTest(act=number):
                self.assertEqual(spec.bill["date"], "")
                self.assertTrue(spec.bill["file"].startswith(f"ACT.{number}."))
                self.assertIn("Номер предварительный", note)
                self.assertIn("официальную актуальность необходимо проверить", note)
                self.assertIn("не является принятым законом", note)
                self.assertIn("повторное одобрение", note)
                # Один проект не условливает свою норму или пояснение принятием другого.
                self.assertFalse(re.search(r"\bACT\.\s*\d+", " ".join(p.new for p in spec.patches)))
                self.assertEqual(re.findall(r"\bACT\.\s*(\d+)", note), [str(number)])

    def test_comparative_text_is_taken_from_full_source_and_does_not_overlap(self):
        groups = {}
        for item in self.patches:
            with self.subTest(act=item.bill, locator=item.locator):
                if item.kind == "replace":
                    original = self.original[item.source, item.article]
                    self.assertEqual(original.count(item.old), 1)
                    groups.setdefault((item.source, item.article), []).append(item)
                elif item.kind == "add_part":
                    original = self.original[item.source, item.article]
                    self.assertNotIn(item.marker, [m.group(1) for m in PART_HEAD.finditer(original)])
                elif item.kind == "add_article":
                    heads = [m.group(1) for line in draft.source_lines(item.source)
                             if (m := draft.ARTICLE_HEAD.match(line))]
                    self.assertNotIn(item.marker, heads)
                else:
                    self.fail(item.kind)
        for key, edits in groups.items():
            original = self.original[key]
            spans = []
            for item in edits:
                start = original.index(item.old)
                end = start + len(item.old)
                for previous_start, previous_end, prior in spans:
                    self.assertTrue(end <= previous_start or start >= previous_end,
                                    (item.bill, item.locator, prior))
                spans.append((start, end, item.locator))

    def test_every_bill_applies_independently_to_the_snapshot(self):
        for spec in self.specs:
            with self.subTest(act=spec.bill["num"]):
                applied = apply_specs([spec], self.original)
                for item in spec.patches:
                    self.assertIn(item.new, applied[item.source, item.article], item.locator)
        self.assertFalse(any(p.source == draft.PC and p.article == "2" for p in self.patches))

    def test_every_combination_applies_in_both_orders(self):
        # Полный перебор 2^14 подмножеств, а не только выборочное сравнение пар.
        for mask in range(1 << len(self.specs)):
            chosen = [s for i, s in enumerate(self.specs) if mask & (1 << i)]
            try:
                forward = apply_specs(chosen, self.original)
                reverse = apply_specs(list(reversed(chosen)), self.original)
            except AssertionError as error:
                self.fail(f"Подмножество {[s.bill['num'] for s in chosen]}: {error}")
            if forward != reverse:
                self.fail(f"Порядок влияет на результат: {[s.bill['num'] for s in chosen]}")

    def test_adjacent_search_fragments_work_alone_and_together(self):
        personal = self.by_number[330]
        vehicle = self.by_number[331]
        key = draft.FIB, "9"
        p = self.find_patch(330, "Статья 9, часть 1, пункт «и», фрагмент о личном досмотре")
        v = self.find_patch(331, "Статья 9, часть 1, пункт «и», фрагмент о транспорте")
        original = self.original[key]
        for selection in ([personal], [vehicle], [personal, vehicle]):
            combined = apply_specs(selection, self.original)[key]
            line = next(line for line in combined.splitlines() if line.startswith("и) проверять у лиц"))
            with self.subTest(acts=[s.bill["num"] for s in selection]):
                self.assertNotIn(",;", line)
                self.assertNotIn(";;", line)
                self.assertTrue(line.endswith(";"))
                if personal in selection:
                    self.assertIn(p.new, line)
                else:
                    self.assertIn(p.old, line)
                if vehicle in selection:
                    self.assertIn(v.new, line)
                    self.assertNotIn(v.old, line)
                else:
                    self.assertIn(v.old, line)
        self.assertIn(p.old + v.old + ";", original)

    def test_key_substantive_safeguards(self):
        dea = self.by_number[324].patches[0].new
        cid = self.by_number[325].patches[0].new
        self.assertIn("DEA", dea)
        self.assertIn("в пределах полномочий Бюро", dea)
        self.assertNotIn("Drug Enforcement", dea)
        self.assertNotIn("CID", dea)
        self.assertIn("Criminal Investigative Division", cid)
        self.assertNotIn("DEA", cid)
        for path in (ROOT / "Законодательная база").glob("*.json"):
            self.assertNotRegex(path.read_text(encoding="utf-8"), r"\bDEA\b", path.name)

        search = self.by_number[326].patches[0].new
        for phrase in ("Прокурор", "старший прокурор", "заместитель Генерального прокурора",
                       "Генеральный прокурор", "уполномоченный", "задержанного", "карманы",
                       "сумки", "первичный и вторичный", "неприкосновенности",
                       "Обязательность вторичного обыска в случаях"):
            self.assertIn(phrase, search)
        self.assertNotRegex(search.lower(), r"(?:применять|использовать)\s+наручник")
        self.assertIn("наручников и иных специальных средств", draft.article(draft.PC, "35"))

        prosecutor = self.by_number[327].patches[0].new
        for phrase in ("принявшего вызов", "через приложение «Контакты»", "территории КПЗ или допросной",
                       "фактически принял", "само присутствие не считается принятием вызова",
                       "При невозможности прибытия руководства", "решение принимает сотрудник Офиса"):
            self.assertIn(phrase, prosecutor)
        self.assertIn("дает оценку правомерности задержания", draft.article(draft.PC, "19"))
        self.assertNotIn("вызов прокурора не требуется", prosecutor.lower())
        supervisor = self.by_number[328].patches[0].new
        for phrase in ("начальство задержанного", "уже присутствует", "подтвердило свою личность",
                       "полномочия и участие", "его вызов не требуется", "считается прибывшим"):
            self.assertIn(phrase, supervisor)
        self.assertNotIn("прокурор", supervisor.lower())
        self.assertIn("вызов прокурора", draft.note_text(self.by_number[328]))

        grounds = self.by_number[329].patches[0].new
        self.assertIn("За исключением иных случаев, предусмотренных настоящим Кодексом", grounds)
        self.assertIn("ч. 7. Если служебная собака среагировала", draft.article(draft.PC, "29"))
        personal = self.by_number[330].patches[0].new
        self.assertIn("личный досмотр и досмотр находящихся при них вещей", personal)
        self.assertIn(draft.PC_INSTR, personal)
        self.assertNotIn("транспортных средств", personal)

        vehicle = self.find_patch(331, "Статья 9, часть 2").new
        for phrase in ("обычном патрулировании", "нарушением Уголовного кодекса", "ордера",
                       "близости транспортным средствам", "ограблении бизнеса, банка или дома",
                       "нападении на Форт-Занкудо или остров Кайо-Перико", "массовых беспорядках",
                       "увеличении оборота незаконного оружия", "военном положении", "решению суда или прокурора",
                       "фигурирующего в материалах дела", "Во всех случаях обязательны основания и порядок обыска",
                       "всего процесса обыска хранится не менее 48 часов"):
            self.assertIn(phrase, vehicle)
        pc30 = draft.article(draft.PC, "30")
        self.assertIn("Осмотр транспортного средства - визуальное обследование", pc30)
        self.assertIn("Обыск транспортного средства - процессуальное действие", pc30)
        self.assertIn("непрерывной видеозаписи", pc30)

        appearance = self.by_number[332].patches[0].new
        evidence = self.by_number[333].patches[0].new
        self.assertIn("ходатайствовать перед прокурором или судом", appearance)
        self.assertNotIn("выносить постановление о наложении", appearance)
        self.assertIn("без согласования", evidence)
        self.assertIn("частью 3 настоящей статьи", evidence)
        self.assertIn("не делает материалы недопустимыми", evidence)
        self.assertIn("допустимость каждого доказательства", evidence)
        dismissal = " ".join(p.new for p in self.by_number[334].patches)
        self.assertIn("в порядке части 3 настоящей статьи", dismissal)
        self.assertNotIn("по первому требованию", dismissal)
        suspension = self.by_number[335].patches[0].new
        self.assertIn("перед компетентным органом", suspension)
        self.assertNotIn("своим постановлением временно приостановить", suspension)
        force = self.by_number[336].patches[0].new
        self.assertIn("необходимости и соразмерности", force)
        self.assertIn(draft.PC_INSTR, force)
        self.assertNotIn("малейшей угрозе", force)

    def test_technical_project_has_twelve_identified_changes(self):
        items = self.by_number[337].patches
        self.assertEqual(len(items), 12)
        lawyer = self.find_patch(337, "Статья 18, часть 4")
        self.assertEqual(lawyer.new, lawyer.old.replace("п. «к» ч. 1", "п. «л» ч. 1"))
        fib9 = draft.article(draft.FIB, "9")
        self.assertEqual(len(re.findall(r"^и\)", fib9, re.M)), 2)
        self.assertEqual(len(re.findall(r"^м\)", fib9, re.M)), 0)
        renamed = self.find_patch(337, "Статья 9, часть 1, пункт об экспертизах")
        self.assertEqual(renamed.new, "м)" + renamed.old[2:])
        self.assertFalse(any(p.article == "20" and p.source == draft.PC for p in items))

    def test_docx_comparison_format_fonts_and_unsigned_metadata(self):
        for spec in self.specs:
            number = spec.bill["num"]
            path = draft.OUT / spec.folder / spec.bill["file"]
            with self.subTest(act=number):
                self.assertEqual(check_docx.check(str(path)), [])
                with zipfile.ZipFile(path) as archive:
                    self.assertIsNone(archive.testzip())
                    self.assertFalse(any(name.startswith("word/media/") for name in archive.namelist()))
                    app = etree.fromstring(archive.read("docProps/app.xml"))
                    ns = "{http://schemas.openxmlformats.org/officeDocument/2006/extended-properties}"
                    self.assertIsNone(app.find(ns + "Pages"))
                doc = Document(path)
                self.assertEqual(doc.paragraphs[0].text, f"ACT. {number}")
                self.assertEqual(doc.paragraphs[3].text, "")
                self.assertEqual(doc.paragraphs[5].text, "ЗАКОНОПРОЕКТ")
                self.assertEqual(len(doc.tables), 1)
                table = doc.tables[0]
                self.assertEqual([c.text for c in table.rows[0].cells], ["настоящая редакция", "предложенный вариант"])
                self.assertEqual(len(table.rows), len(spec.bill["rows"]) + 1)
                self.assertTrue(table.rows[0]._tr.xpath("./w:trPr/w:tblHeader"))
                section, footer = doc.sections[0], doc.sections[0].footer
                footer_text = " ".join(p.text for p in footer.paragraphs)
                self.assertIn("Attest: __________________", footer_text)
                self.assertNotIn("Marcus Nomad", footer_text)
                self.assertFalse(footer._element.xpath(".//w:drawing"))
                self.assertIn("PAGE", footer._element.xpath(".//w:instrText/text()"))
                table_width = int(table._tbl.tblPr.find(qn("w:tblW")).get(qn("w:w")))
                indent = int(table._tbl.tblPr.find(qn("w:tblInd")).get(qn("w:w")))
                left = section.left_margin.twips + indent
                self.assertGreaterEqual(left, 432)
                self.assertLessEqual(left + table_width, section.page_width.twips - 432)
                for row, (old, proposed), item in zip(table.rows[1:], spec.bill["rows"], spec.patches):
                    self.assertEqual(row.cells[0].text, draft.plain(old))
                    self.assertEqual(row.cells[1].text, draft.plain(proposed))
                    before = row.cells[0].text.split("\n", 2)[2]
                    after = row.cells[1].text.split("\n", 2)[2]
                    if item.kind == "replace":
                        self.assertEqual(draft.article(item.source, item.article).count(before), 1)
                        self.assertIn("F4CCCC", [x.get(qn("w:fill")) for x in row.cells[0]._tc.iter(qn("w:shd"))])
                    else:
                        self.assertEqual(before, "В действующей редакции отсутствует.")
                    self.assertIn(item.new, after)
                    self.assertEqual(forbidden_references(after), [])
                    self.assertIn("D9EAD3", [x.get(qn("w:fill")) for x in row.cells[1]._tc.iter(qn("w:shd"))])
                paragraphs = list(doc.paragraphs)
                for row in table.rows:
                    for cell in row.cells:
                        paragraphs.extend(cell.paragraphs)
                text = "\n".join(p.text for p in paragraphs) + footer_text
                self.assertNotRegex(text, r"[—–]")
                self.assertNotRegex(text, r"\bID\b")
                self.assertNotRegex(text, INTERNAL_RULES)
                self.assertNotIn("[[", text)
                for paragraph in paragraphs:
                    for run in paragraph.runs:
                        if run.text:
                            self.assertEqual(run.font.name, "Times New Roman")
                self.assertFalse(doc.core_properties.author)
                self.assertFalse(doc.core_properties.last_modified_by)
                self.assertIsNone(doc.core_properties.created)
                self.assertIsNone(doc.core_properties.modified)

    def test_index_links_notes_manifest_and_zip(self):
        index = draft.OUT / "README.md"
        text = index.read_text(encoding="utf-8")
        self.assertNotRegex(text, INTERNAL_RULES)
        links = re.findall(r"\]\(([^)]+)\)", text)
        self.assertEqual(len(links), 29)
        for link in links:
            with self.subTest(link=link):
                self.assertTrue((index.parent / unquote(link)).is_file())
        paths = draft.bundle_paths(self.specs)
        manifest = draft.OUT / "SHA256SUMS.txt"
        entries = {}
        for line in manifest.read_text(encoding="utf-8").splitlines():
            expected, name = line.split("  ", 1)
            self.assertNotIn(name, entries)
            self.assertFalse(Path(name).is_absolute())
            self.assertNotIn("..", Path(name).parts)
            entries[name] = expected
        self.assertEqual(set(entries), {p.relative_to(draft.OUT).as_posix() for p in paths})
        for path in paths:
            self.assertEqual(digest(path), entries[path.relative_to(draft.OUT).as_posix()])
            if path.suffix == ".md":
                self.assertNotRegex(path.read_text(encoding="utf-8"), INTERNAL_RULES)
        expected = {p.relative_to(draft.OUT).as_posix(): p for p in paths + [manifest]}
        with zipfile.ZipFile(draft.BUNDLE) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(len(archive.namelist()), 30)
            self.assertEqual(set(archive.namelist()), set(expected))
            for name, path in expected.items():
                with self.subTest(file=name):
                    self.assertEqual(archive.read(name), path.read_bytes())

    def test_isolated_rebuild_and_partial_build_are_safe(self):
        with TemporaryDirectory() as temporary:
            target = Path(temporary)
            bundle = target / "ACT.324-337.Комплект.zip"
            with patch.object(draft, "OUT", target), patch.object(draft, "BUNDLE", bundle), redirect_stdout(StringIO()):
                with self.assertRaises(FileNotFoundError):
                    draft.main(only=327)
                self.assertEqual(list(target.iterdir()), [])
                draft.main()
                self.assertTrue(bundle.is_file())
                original_docs = {s.bill["num"]: digest(target / s.folder / s.bill["file"]) for s in self.specs}
                draft.main(only=327)
                for spec in self.specs:
                    path = target / spec.folder / spec.bill["file"]
                    if spec.bill["num"] != 327:
                        self.assertEqual(digest(path), original_docs[spec.bill["num"]])
                    doc = Document(path)
                    self.assertIn("Attest: __________________", " ".join(p.text for p in doc.sections[0].footer.paragraphs))
                    for row, (old, proposed) in zip(doc.tables[0].rows[1:], spec.bill["rows"]):
                        self.assertEqual(row.cells[0].text, draft.plain(old))
                        self.assertEqual(row.cells[1].text, draft.plain(proposed))
                with zipfile.ZipFile(bundle) as archive:
                    self.assertIsNone(archive.testzip())
                    self.assertEqual(len(archive.namelist()), 30)
                    for path in draft.bundle_paths(self.specs) + [target / "SHA256SUMS.txt"]:
                        self.assertEqual(archive.read(path.relative_to(target).as_posix()), path.read_bytes())
                other = self.by_number[324]
                stale = target / other.folder / other.bill["file"]
                doc = Document(stale)
                doc.tables[0].rows[1].cells[1].paragraphs[-1].runs[-1].text += " изменено"
                doc.save(stale)
                untouched = {p: digest(p) for p in (bundle, target / "README.md", target / "SHA256SUMS.txt",
                                                     target / self.by_number[327].folder / self.by_number[327].bill["file"])}
                with self.assertRaisesRegex(ValueError, "Устарела редакция ACT. 324"):
                    draft.main(only=327)
                self.assertEqual(untouched, {p: digest(p) for p in untouched})

    def test_source_manifests_are_unchanged(self):
        for directory, count in ((ROOT / "Законодательная база", 52), (ROOT / "Правила проекта", 19)):
            entries = (directory / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(entries), count)
            for line in entries:
                expected, name = line.split("  ", 1)
                with self.subTest(file=name):
                    self.assertEqual(digest(directory / name), expected)


if __name__ == "__main__":
    unittest.main()
