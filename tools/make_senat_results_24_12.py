# -*- coding: utf-8 -*-
"""Сводка по завершённым и открытым опросам заседания Сената 24.12.2026.

Опросные результаты не подменяют протокол, кворум или юридическое решение.
Скрипт формирует Markdown, BB-код и информационный PNG; протокол и журнал
заседания намеренно не создаются из неполного экспорта.
"""
from dataclasses import dataclass
from pathlib import Path
import argparse
import re


ROOT = Path(__file__).resolve().parent.parent
SESSION = ROOT / "Повестка" / "24.12.26"
SOURCE = SESSION / "05 Исходные данные" / "Голосования 24.12.2026 - сведения из архива.txt"
OUTPUT_DIR = SESSION / "03 Итоги"
BASENAME = "Итоги заседания Сената 24.12.2026"
LOGO_URL = "https://i.ibb.co/zVnGyqQv/1.png"


@dataclass(frozen=True)
class Poll:
    key: str
    time: str
    end_time: str
    title: str
    counts: str
    total: int
    winner: str
    evidence: str
    url: str = ""

    @property
    def time_label(self):
        return f"{self.time} / {self.end_time}"


@dataclass(frozen=True)
class OpenPoll:
    key: str
    time: str
    title: str
    counts: str
    total: int
    status: str
    evidence: str
    url: str


DISCORD = "https://discord.com/channels/1514607659758653560/1515423283606982776/"

COMPLETED = (
    Poll("opening", "16:04:01", "16:05:53", "Открытие заседания",
         "За — 14; Против — 0; Воздержался — 0", 14, "За",
         "Открытие | 2026-12-24 16:04:01Z | 2026-12-24 16:05:53Z | За=14; Против=0; Воздержался=0 | 14 | За",
         DISCORD + "1585689429186449428"),
    Poll("327", "16:07:06", "16:09:49",
         "ACT. 327 — поправка к Конституции: ссылки на отсутствующую часть 6 статьи 80",
         "За — 13; Против — 1; Воздержался — 1", 15, "За",
         "ACT.327 | 2026-12-24 16:07:06Z | 2026-12-24 16:09:49Z | За=13; Против=1; Воздержался=1 | 15 | За",
         "https://docs.google.com/document/d/1qNe85mLU7hzALLoXcrgxGxfU6ZAgbAw9o-8cOWzT9hI/edit?usp=sharing"),
    Poll("328", "16:11:26", "16:13:25",
         "ACT. 328 — право законодательной инициативы по Конституционному закону «О Сенате»",
         "За — 13; Против — 0; Воздержался — 0", 13, "За",
         "ACT.328 | 2026-12-24 16:11:26Z | 2026-12-24 16:13:25Z | За=13; Против=0; Воздержался=0 | 13 | За",
         "https://docs.google.com/document/d/1XUAIUWEIUgy48ngzo8B2a9cnERVFCdmkSC6qTTeqckg/edit?usp=sharing"),
    Poll("329", "16:12:12", "16:15:20",
         "ACT. 329 — технические изменения в конституционные законы: устранение дубля номера статьи 8.5",
         "За — 14; Против — 0; Воздержался — 2", 16, "За",
         "ACT.329 | 2026-12-24 16:12:12Z | 2026-12-24 16:15:20Z | За=14; Против=0; Воздержался=2 | 16 | За",
         "https://docs.google.com/document/d/1q7ESVcOZNOChytgT4Tk33Df-CfmmZcZHMYI2Odhnzuc/edit?usp=sharing"),
    Poll("331", "16:13:04", "16:17:21",
         "ACT. 331 — технические исправления и нумерация в кодексах штата",
         "За — 14; Против — 0; Воздержался — 0", 14, "За",
         "ACT.331 | 2026-12-24 16:13:04Z | 2026-12-24 16:17:21Z | За=14; Против=0; Воздержался=0 | 14 | За",
         "https://docs.google.com/document/d/1m3lelVpej3w0G26eYz6GAVlk5PUpBmZKpYxfoIeJ0OQ/edit?usp=sharing"),
    Poll("332", "16:13:15", "16:23:45",
         "ACT. 332 — поправка к Конституции о структуре Департамента национальной безопасности",
         "За — 10; Против — 3; Воздержался — 1", 14, "За",
         "ACT.332 | 2026-12-24 16:13:15Z | 2026-12-24 16:23:45Z | За=10; Против=3; Воздержался=1 | 14 | За",
         "https://docs.google.com/document/d/1l5LgHqGGH3BMfkJ9rqNSQyE6y44OJtGQeXBK38QdSBo/edit?usp=sharing"),
    Poll("334", "16:14:42", "16:27:08",
         "ACT. 334 — пороги голосования: изменения статьи 27 Конституционного закона «О Сенате»",
         "За — 6; Против — 9; Воздержался — 0", 15, "Против",
         "ACT.334 | 2026-12-24 16:14:42Z | 2026-12-24 16:27:08Z | За=6; Против=9; Воздержался=0 | 15 | Против",
         "https://docs.google.com/document/d/1ESYm64U00oOUZLdPjAhPc7BFhjk6zVWOfJwyhbpAS2Q/edit?usp=sharing"),
    Poll("341", "16:32:17", "16:34:04",
         "ACT. 341 — разрешение сотрудникам EMS оборота бронежилетов при исполнении обязанностей",
         "За — 13; Против — 1; Воздержался — 1", 15, "За",
         "ACT.341 | 2026-12-24 16:32:17Z | 2026-12-24 16:34:04Z | За=13; Против=1; Воздержался=1 | 15 | За",
         "https://docs.google.com/document/d/1cLoTTuXL2f35oL3lX578IbnWJhnrQidOWP1K1oKrV4I/edit?tab=t.0"),
    Poll("speaker", "16:38:02", "16:59:13",
         "Опрос о выборе Спикера Сената",
         "Yad Montenegro — 10; Pravik Killa — 7; Marcus Nomad — 0", 17, "Yad Montenegro",
         "Выбор Спикера | 2026-12-24 16:38:02Z | 2026-12-24 16:59:13Z | Yad Montenegro=10; Pravik Killa=7; Marcus Nomad=0 | 17 | Yad Montenegro",
         DISCORD + "1585505816545591366"),
    Poll("333", "16:55:27", "17:02:01",
         "ACT. 333 — подчинение региональных правоохранительных органов",
         "За — 9; Против — 5; Воздержался — 1", 15, "За",
         "ACT.333 | 2026-12-24 16:55:27Z | 2026-12-24 17:02:01Z | За=9; Против=5; Воздержался=1 | 15 | За",
         "https://docs.google.com/document/d/1U240zoiuskbomsnwU3wB26eXxclW7bStnh4IxLdR67A/edit?usp=sharing"),
    Poll("initiative", "17:04:52", "17:06:39",
         "Инициатива о признании утратившим силу решения Сената от 13.12.2026 о Jonny Zakonov и партии «Возрождение»",
         "За — 11; Против — 2; Воздержался — 1", 14, "За",
         "Инициатива Adhemar Montenegro | 2026-12-24 17:04:52Z | 2026-12-24 17:06:39Z | За=11; Против=2; Воздержался=1 | 14 | За",
         DISCORD + "1585685038727700622"),
    Poll("vice-speaker", "17:11:16", "17:13:17",
         "Опрос о выборе Вице-Спикера Сената",
         "Merkyla Justice — 5; Marcus Nomad — 9", 14, "Marcus Nomad",
         "Выбор Вице-Спикера | 2026-12-24 17:11:16Z | 2026-12-24 17:13:17Z | Merkyla Justice=5; Marcus Nomad=9 | 14 | Marcus Nomad",
         DISCORD + "1585705542071099535"),
    Poll("closing", "17:13:14", "17:13:54", "Закрытие заседания",
         "За — 10; Против — 0; Воздержался — 0", 10, "За",
         "Закрытие | 2026-12-24 17:13:14Z | 2026-12-24 17:13:54Z | За=10; Против=0; Воздержался=0 | 10 | За",
         DISCORD + "1585689429186449428"),
)

OPEN = (
    OpenPoll("340", "16:15:08",
             "ACT. 340 — изменения Конституционного закона «О судебной системе»",
             "За — 4; Против — 9; Воздержался — 0", 13,
             "Опрос открыт; в сообщении указано 22 ч. до завершения",
             "ACT.340 | 2026-12-24 16:15:08Z | За=4; Против=9; Воздержался=0; всего=13 | В сообщении указано «Осталось: 22 ч.»; опрос активен.",
             "https://docs.google.com/document/d/1WI1WLwp0q4-6n8s_H8lBZXH7tZ4kXx6q_fskSGJUVk8/edit?usp=sharing"),
    OpenPoll("337", "16:25:50",
             "ACT. 337 — проект об официальных наименованиях, почётных званиях и государственном протоколе",
             "За — 7; Против — 7; Воздержался — 0", 14,
             "Опрос открыт; в сообщении указано 23 ч. до завершения",
             "ACT.337 | 2026-12-24 16:25:50Z | За=7; Против=7; Воздержался=0; всего=14 | В сообщении указано «Осталось: 23 ч.»; опрос активен.",
             "https://forum.majestic-rp.ru/threads/proyekt-zakona-ob-ofitsial-nykh-naimenovaniyakh-pochetnykh-zvaniyakh-i-gosudarstvennom-protokole.3752779/"),
)

INTRO = (
    "Эта сводка составлена по экспортированным сообщениям Discord за 24 декабря 2026 года. Время указано по метке UTC в метаданных архива; завершение означает только состояние опроса в экспорте.",
    "Для завершённых опросов приведены зафиксированные варианты и агрегированные числа. «Лидер опроса» не означает автоматически принятие законопроекта, юридическую силу инициативы или оформленное назначение.",
    "Главная тема заседания не содержит повестки или списка явки. Число голосов в опросе не устанавливает кворум и не заменяет численность действующих сенаторов перед голосованием.",
)

NOTES = (
    "В главной теме «24.12.26 ЗАСЕДАНИЕ» опубликованы опросы об открытии (14 за, 0 против, 0 воздержались) и закрытии (10, 0, 0). Полной повестки и отдельного списка присутствующих в экспорте нет.",
    "Опросы ACT.337 и ACT.340 оставались открытыми на момент выгрузки; их значения показаны только как промежуточный снимок и не включены в завершённые голосования.",
    "Экспорт не фиксирует общее число действующих сенаторов перед каждым голосованием. Поэтому сводка не определяет кворум, порог принятия или юридический статус законопроектов по одному числу голосов.",
    "Отдельная инициатива Губернатора Arkadiy Barnaulov о назначении Merkyla Justice не тождественна завершённому опросу между Merkyla Justice и Marcus Nomad. В «Сенат.txt» на конец заседания указаны Yad Montenegro как Спикер и Marcus Nomad как Вице-Спикер; отдельный акт о назначении в архиве отсутствует.",
    "DOCX-экспорты ACT.329 и ACT.334 не загрузились; краткие описания этих проектов взяты из доступных превью Discord, полные тексты не сверялись.",
    "В DOCX проекта ACT.341 поле с названием изменяемого закона осталось шаблонным. В экспорте также не найдено отдельного сообщения об одобрении этого проекта Федеральным судом.",
    "ACT.335 помечен автором как отозванный; ACT.339 объявлен снятым с повестки до времени опроса об открытии. Отдельный протокол и журнал не создавались.",
    "Номера ACT взяты из тем архива. Совпадающие номера в текущем комплекте «Законопроекты/ACT.324-337» могут относиться к другим проектам.",
)


def validate_source():
    text = SOURCE.read_text(encoding="utf-8")
    if "Это запись по экспорту, не оригинальный протокол Сената." not in text:
        raise ValueError("В источнике должна быть оговорка, что это не оригинальный протокол")
    for poll in COMPLETED:
        if poll.evidence not in text:
            raise ValueError(f"Источник не подтверждает строку опроса: {poll.key}")
        if poll.total <= 0:
            raise ValueError(f"Некорректное общее число голосов: {poll.key}")
    for poll in OPEN:
        if poll.evidence not in text:
            raise ValueError(f"Источник не подтверждает открытый опрос: {poll.key}")
    if not all(f"ACT.{key} |" in text for key in ("337", "340")):
        raise ValueError("Нужно явно указать оба открытых опроса ACT.337 и ACT.340")
    lowered = text.lower()
    if "число действующих сенаторов" not in lowered or "кворум" not in lowered:
        raise ValueError("Не найдены ограничения по числу сенаторов и кворуму")
    if "не тождественно опросу Marcus Nomad" not in text:
        raise ValueError("Не отделено предложение Губернатора от отдельного опроса")
    for poll in (*COMPLETED, *OPEN):
        if poll.key in {"opening", "closing", "speaker", "vice-speaker", "initiative"}:
            continue
        if not poll.title.startswith("ACT."):
            raise ValueError(f"Неожиданное обозначение проекта: {poll.key}")
    return True


def _markdown_link(row):
    return f"[{row.title}]({row.url})" if row.url else row.title


def result_markdown():
    lines = [f"# {BASENAME}", "", *INTRO, "", "## Завершённые опросы", "",
             "| Время UTC (сообщение / уведомление) | Вопрос | Зафиксированные голоса | Всего | Лидер опроса |",
             "|---|---|---|---:|---|"]
    for poll in COMPLETED:
        lines.append(f"| {poll.time_label} | {_markdown_link(poll)} | {poll.counts} | {poll.total} | {poll.winner} |")
    lines += ["", "## Открытые опросы на момент выгрузки", "",
              "| Время UTC | Вопрос | Промежуточные голоса | Всего | Состояние |",
              "|---|---|---|---:|---|"]
    for poll in OPEN:
        lines.append(f"| {poll.time} | [{poll.title}]({poll.url}) | {poll.counts} | {poll.total} | {poll.status} |")
    lines += ["", "## Сведения без завершённого голосования", "",
              "- ACT.335 автор пометил как отозванный в 14:27:43Z.",
              "- ACT.339 автор сообщил о снятии с повестки в 15:37:22Z; сообщение предшествует опросу об открытии.",
              "- По ACT.340 опубликовано, что проект отправлен в Федеральный суд на согласование; подтверждения одобрения в архиве нет.",
              "", "## Примечания", ""]
    lines.extend(f"{i}. {note}" for i, note in enumerate(NOTES, 1))
    lines += ["", "Источник — экспорт Discord `discord_forum_export.7z`; подробные ссылки и разбор ограничений см. в [сводке исходных данных](../05%20Исходные%20данные/Голосования%2024.12.2026%20-%20сведения%20из%20архива.txt).", ""]
    return "\n".join(lines)


def _bb_link(row):
    return f"[URL='{row.url}']{row.title}[/URL]" if row.url else row.title


def _bb_table(rows, *, pending=False):
    if pending:
        headers = (("Время UTC", 13), ("Вопрос", 39), ("Промежуточные голоса", 27),
                   ("Всего", 8), ("Состояние", 13))
    else:
        headers = (("UTC: сообщение / завершение", 19), ("Вопрос", 37),
                   ("Голоса", 25), ("Всего", 7), ("Лидер опроса", 12))
    out = ['[TABLE width="100%"]', '[TR]']
    for title, width in headers:
        out.append(f'[td width="{width}%"][CENTER][SIZE=4][B][I]{title}[/I][/B][/SIZE][/CENTER][/td]')
    out.append('[/TR]')
    for row in rows:
        if pending:
            values = (row.time, _bb_link(row), row.counts, str(row.total), row.status)
        else:
            values = (row.time_label, _bb_link(row), row.counts, str(row.total), row.winner)
        out.append('[TR]')
        for index, value in enumerate(values):
            size = 4 if index in (1, 2) else 4
            center = index in (0, 3, 4)
            body = f"[SIZE={size}]{value}[/SIZE]"
            if center:
                body = f"[CENTER]{body}[/CENTER]"
            out.append(f"[td]{body}[/td]")
        out.append('[/TR]')
    out.append('[/TABLE]')
    return "\n".join(out)


def result_bbcode():
    out = [
        "[FONT=Times New Roman]", "[CENTER]",
        f'[IMG width="320px"]{LOGO_URL}[/IMG]', "",
        '[I][B][COLOR=rgb(97, 189, 109)][SIZE=6]STATE of SAN ANDREAS[/SIZE][/COLOR][/B][/I]',
        '[B][I][COLOR=rgb(97, 189, 109)][SIZE=6]SENATE OF THE STATE OF SAN ANDREAS[/SIZE][/COLOR][/I][/B]', "",
        '[I][B][SIZE=6]ИТОГИ ЗАСЕДАНИЯ СЕНАТА[/SIZE][/B][/I]',
        '[B][I][SIZE=6]24 декабря 2026 года[/SIZE][/I][/B]',
        '[SIZE=4]СВОДКА ПО РЕЗУЛЬТАТАМ ОПРОСОВ DISCORD[/SIZE]', "[/CENTER]", "",
    ]
    out.extend(f"[SIZE=5]{p}[/SIZE]" for p in INTRO)
    out += ["", '[CENTER][B][I][SIZE=6]Завершённые опросы[/SIZE][/I][/B][/CENTER]', "",
            _bb_table(COMPLETED), "", '[CENTER][B][I][SIZE=6]Открытые опросы на момент выгрузки[/SIZE][/I][/B][/CENTER]', "",
            '[SIZE=4]Промежуточные значения; не являются итогами голосования.[/SIZE]', "",
            _bb_table(OPEN, pending=True), "", '[CENTER][B][I][SIZE=6]Сведения без завершённого голосования[/SIZE][/I][/B][/CENTER]', "",
            '[LIST=1]',
            '[*][SIZE=5]ACT.335 автор пометил как отозванный в 14:27:43Z.[/SIZE]',
            '[*][SIZE=5]ACT.339 автор сообщил о снятии с повестки в 15:37:22Z; сообщение предшествует опросу об открытии.[/SIZE]',
            '[*][SIZE=5]ACT.340 отправлен в Федеральный суд на согласование; подтверждения одобрения в архиве нет.[/SIZE]',
            '[/LIST]', "", '[CENTER][B][I][SIZE=6]Примечания[/SIZE][/I][/B][/CENTER]', "", '[LIST=1]']
    out.extend(f"[*][SIZE=5]{note}[/SIZE]" for note in NOTES)
    out += ["[/LIST]", "", "[RIGHT][SIZE=4][I]Сводка по экспортированным сообщениям; не является протоколом и не удостоверяет юридический статус решений.[/I][/SIZE][/RIGHT]", "[/FONT]", ""]
    return "\n".join(out)


class Painter:
    """Компактный рендерер сводки, использующий общий стиль документов Сената."""
    def __init__(self, draw, image, faces, base, painting):
        self.draw, self.image, self.faces, self.base, self.painting = draw, image, faces, base, painting
        self.measure = base.DocumentPainter(draw, image, faces, painting)

    def width(self, text, style="r", size=36):
        return self.measure.width(text, style, size)

    def text(self, x, y, value, style="r", size=36, color=None):
        self.measure.text(x, y, value, style, size, color or self.base.INK)

    def line(self, coords, fill=None, width=2):
        self.measure.line(coords, fill=fill or self.base.RULE, width=width)

    def rectangle(self, coords, fill=None, outline=None, width=1):
        self.measure.rectangle(coords, fill=fill, outline=outline, width=width)

    def rich(self, x, y, text, width, size=36, color=None, style="r", line_height=None):
        return self.measure.rich(x, y, text, width, size, color or self.base.INK,
                                 style, line_height)

    def lines(self, text, width, size=36, style="r"):
        return self.measure.lines(text, width, size, style)

    def centered(self, y, text, style, size, color):
        self.text(self.base.CENTER - self.width(text, style, size) / 2, y, text,
                  style, size, color)

    def header(self):
        b = self.base
        if self.painting:
            emblem = __import__("PIL.Image", fromlist=["Image"]).open(
                b.ASSETS / "state_emblem.png").convert("RGB").resize((220, 220))
            self.image.paste(emblem, (b.CENTER - 110, 90))
        self.centered(350, "STATE of SAN ANDREAS", "b", 64, b.GREEN)
        self.centered(430, "SENATE OF THE STATE OF SAN ANDREAS", "b", 29, b.GREEN)
        self.line([(850, 492), (2150, 492)], fill=b.GREEN, width=3)
        self.centered(530, "ИТОГИ ЗАСЕДАНИЯ СЕНАТА", "b", 57, b.INK)
        self.centered(610, "СВОДКА ПО РЕЗУЛЬТАТАМ ОПРОСОВ DISCORD", "r", 28, b.MUTED)
        self.text(b.LEFT, 680, "24 декабря 2026 года", "i", 30, b.MUTED)
        stamp = "Временные отметки в таблицах — UTC"
        self.text(b.RIGHT - self.width(stamp, "i", 30), 680, stamp, "i", 30, b.MUTED)
        self.line([(b.LEFT, 725), (b.RIGHT, 725)], fill=b.RULE, width=2)
        return 770

    def paragraph(self, y, text, size=34, after=14):
        return self.rich(self.base.LEFT, y, text, self.base.BODY_W, size,
                         self.base.INK, line_height=round(size * 1.42)) + after

    def heading(self, y, title):
        self.text(self.base.LEFT, y, title, "b", 39, self.base.GREEN_D)
        self.line([(self.base.LEFT, y + 57), (self.base.RIGHT, y + 57)], width=3)
        return y + 75

    def table(self, y, rows, *, pending=False):
        b = self.base
        widths = (260, 1010, 760, 120, 370)
        assert sum(widths) == b.BODY_W
        heads = (("Время UTC", "Вопрос", "Промежуточные голоса", "Всего", "Состояние")
                 if pending else ("Опрос / уведомление", "Вопрос", "Голоса", "Всего", "Лидер"))
        pad = 16
        head_h = 70
        self.rectangle((b.LEFT, y, b.RIGHT, y + head_h), fill=b.SHADE)
        self.line([(b.LEFT, y), (b.RIGHT, y)], fill=b.GREEN_D, width=4)
        x = b.LEFT
        for title, width in zip(heads, widths):
            fs = 27 if self.width(title, "b", 27) <= width - 2 * pad else 23
            self.text(x + (width - self.width(title, "b", fs)) / 2, y + 18,
                      title, "b", fs, b.GREEN_D)
            x += width
        y += head_h
        for row in rows:
            time = row.time_label if not pending else row.time
            title = f"[B]{row.title.split(' — ', 1)[0]}[/B] — {row.title.split(' — ', 1)[1]}" if " — " in row.title else f"[B]{row.title}[/B]"
            counts = row.counts
            final = row.winner if not pending else row.status
            qlines = self.lines(title, widths[1] - 2 * pad, 34)
            clines = self.lines(counts, widths[2] - 2 * pad, 30)
            flines = self.lines(final, widths[4] - 2 * pad, 29)
            row_h = max(2 * pad + len(qlines) * 45,
                        2 * pad + len(clines) * 42,
                        2 * pad + len(flines) * 40, 78)
            self.line([(b.LEFT, y + row_h), (b.RIGHT, y + row_h)], width=2)
            self.rich(b.LEFT + (widths[0] - self.width(time, "r", 28)) / 2,
                      y + (row_h - 28) / 2, time, widths[0] - 2 * pad, 28,
                      b.INK, line_height=37)
            qx = b.LEFT + widths[0] + pad
            self.rich(qx, y + pad, title, widths[1] - 2 * pad, 34,
                      b.INK, line_height=45)
            cx = b.LEFT + widths[0] + widths[1] + pad
            self.rich(cx, y + pad, counts, widths[2] - 2 * pad, 30,
                      b.INK, line_height=42)
            tx = b.LEFT + sum(widths[:3])
            total = str(row.total)
            self.text(tx + (widths[3] - self.width(total, "r", 34)) / 2,
                      y + (row_h - 34) / 2, total, "r", 34, b.INK)
            fx = b.LEFT + sum(widths[:4]) + pad
            final_lines = self.lines(final, widths[4] - 2 * pad, 29)
            final_height = len(final_lines) * 40
            self.rich(fx, y + (row_h - final_height) / 2, final,
                      widths[4] - 2 * pad, 29, b.AMBER if pending else b.GREEN_D,
                      "b", line_height=40)
            y += row_h
        return y + 25

    def footer(self, y):
        b = self.base
        self.line([(b.LEFT, y), (b.RIGHT, y)], fill=b.RULE, width=2)
        self.centered(y + 24, "СВОДКА ПО ЭКСПОРТУ DISCORD  •  НЕ ЯВЛЯЕТСЯ ПРОТОКОЛОМ",
                      "r", 24, b.MUTED)
        return y + 105


def draw_document(painter):
    y = painter.header()
    for intro in INTRO:
        y = painter.paragraph(y, intro)
    y = painter.heading(y + 10, "I.  ЗАВЕРШЁННЫЕ ОПРОСЫ")
    y = painter.table(y, COMPLETED)
    y = painter.heading(y + 10, "II.  ОТКРЫТЫЕ ОПРОСЫ НА МОМЕНТ ВЫГРУЗКИ")
    y = painter.paragraph(y, "Следующие значения являются промежуточным снимком: в Discord опросы ещё оставались открыты.", size=31, after=10)
    y = painter.table(y, OPEN, pending=True)
    y = painter.heading(y + 10, "III.  СВЕДЕНИЯ БЕЗ ЗАВЕРШЁННОГО ГОЛОСОВАНИЯ И ПРИМЕЧАНИЯ")
    for i, note in enumerate(NOTES, 1):
        y = painter.paragraph(y, f"[B]{i}.[/B] {note}", size=30, after=12)
    return painter.footer(y + 14)


def font_faces(family="times", directory=None):
    from PIL import ImageFont
    if family == "times" and directory is None:
        import make_senat_documents_13_11 as base
        return base.font_faces()
    if directory is None:
        raise ValueError("Для выбранного шрифта требуется --font-dir")
    directory = Path(directory)
    names = (("times.ttf", "timesbd.ttf", "timesi.ttf") if family == "times" else
             ("Tinos-Regular.ttf", "Tinos-Bold.ttf", "Tinos-Italic.ttf"))
    paths = tuple(directory / name for name in names)
    if not all(path.is_file() for path in paths):
        raise ValueError(f"В {directory} должны находиться три файла шрифтов: {', '.join(names)}")
    expected_family = "Times New Roman" if family == "times" else "Tinos"
    for path, expected_style in zip(paths, ("regular", "bold", "italic")):
        actual_family, actual_style = ImageFont.truetype(str(path), 12).getname()
        if actual_family != expected_family or actual_style.lower() != expected_style:
            raise ValueError(f"Неверный шрифт {path}: {actual_family} {actual_style}")
    return paths


def render_png(path, family="times", directory=None):
    from PIL import Image, ImageDraw
    import make_senat_documents_13_11 as base
    faces = font_faces(family, directory)
    scratch = Image.new("RGB", (1, 1), "white")
    measured = Painter(ImageDraw.Draw(scratch), scratch, faces, base, False)
    bottom = draw_document(measured)
    height = int(bottom + 100)
    image = Image.new("RGB", (base.W, height), "white")
    painter = Painter(ImageDraw.Draw(image), image, faces, base, True)
    actual = draw_document(painter)
    if actual != bottom or actual > height - 75:
        raise ValueError("Ошибка расчёта высоты PNG")
    painter.rectangle((116, 70, base.W - 124, height - 70), outline=base.GREEN, width=8)
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="PNG", dpi=(300, 300), optimize=True)
    return image.size


def build(output_dir=OUTPUT_DIR, *, force=False, text_only=False, family="times", font_dir=None):
    validate_source()
    output_dir = Path(output_dir)
    md = output_dir / f"{BASENAME}.md"
    bb = output_dir / f"{BASENAME} - BB-код.txt"
    png = output_dir / f"{BASENAME}.png"
    targets = [md, bb] + ([] if text_only else [png])
    if not force and any(path.exists() for path in targets):
        raise FileExistsError("Итоговые файлы уже существуют; используйте --force только для пересборки")
    output_dir.mkdir(parents=True, exist_ok=True)
    md.write_text(result_markdown(), encoding="utf-8")
    bb.write_text(result_bbcode(), encoding="utf-8")
    if not text_only:
        render_png(png, family, font_dir)
    return targets


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    parser.add_argument("--font-family", choices=("times", "tinos"), default="times")
    parser.add_argument("--font-dir", type=Path)
    parser.add_argument("--text-only", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    for path in build(args.output_dir, force=args.force, text_only=args.text_only,
                      family=args.font_family, font_dir=args.font_dir):
        print(path)


if __name__ == "__main__":
    main()
