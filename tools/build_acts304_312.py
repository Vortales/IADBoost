# -*- coding: utf-8 -*-
"""ACT. 304-312: отдельные проекты по выбранным пользователем направлениям.

Исходная редакция извлекается только из полных posts[0].lines локальных JSON.
Ранее подготовленные проекты и сами источники этот сборщик не изменяет.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Twips
from lxml import etree

import billkit
from legal_sources import clean
from make_acts import build

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "Законопроекты"
BUNDLE = OUT / "ACT.304-312.Комплект.zip"
BASE = ROOT / "Законодательная база"
PC = "Процессуальный кодекс штата Сан-Андреас.json"
FIB = "Закон О Федеральном Расследовательском Бюро штата Сан-Андреас.json"
OGP = "Закон О деятельности офиса Генерального прокурора штата Сан-Андреас.json"
REGIONAL = "Закон “О деятельности региональных правоохранительных органах штата Сан-Андреас”.json"
LABOUR = "Трудовой кодекс штата Сан-Андреас.json"
TITLES = {
    PC: "Процессуальный кодекс штата Сан-Андреас",
    FIB: "Закон «О Федеральном Расследовательском Бюро»",
    OGP: "Закон «О деятельности Офиса Генерального прокурора штата Сан-Андреас»",
    REGIONAL: "Закон «О деятельности региональных правоохранительных органах штата Сан-Андреас»",
    LABOUR: "Трудовой кодекс штата Сан-Андреас",
}
TOKEN = re.compile(r"\[\[/?(?:R|G|B)\]\]")
ARTICLE_HEAD = re.compile(r"^Статья\s+(\d+(?:\.\d+)*)(?:\.(?!\d)|\s|$)", re.I)


def bold(text: str) -> str:
    return f"[[B]]{text}[[/B]]"


def plain(text: str) -> str:
    return TOKEN.sub("", text)


def source_lines(name: str) -> list[str]:
    if name not in TITLES:
        raise ValueError(f"Неизвестный источник: {name}")
    data = json.loads((BASE / name).read_text(encoding="utf-8"))
    lines = data["posts"][0]["lines"]
    if not isinstance(lines, list) or not all(isinstance(line, str) for line in lines):
        raise ValueError(f"Отсутствует полный текст источника: {name}")
    return [clean(line) for line in lines]


def article(name: str, number: str) -> str:
    lines = source_lines(name)
    hits = [i for i, line in enumerate(lines)
            if (match := ARTICLE_HEAD.match(line)) and match.group(1) == number]
    if len(hits) != 1:
        raise ValueError(f"Статья {number} источника {name}: найдено {len(hits)} заголовков")
    start = hits[0]
    end = next((i for i in range(start + 1, len(lines)) if ARTICLE_HEAD.match(lines[i])), len(lines))
    return "\n".join(lines[start:end])


def unique_line(name: str, number: str, prefix: str) -> str:
    hits = [line for line in article(name, number).splitlines() if line.startswith(prefix)]
    if len(hits) != 1:
        raise ValueError(f"Не найден или не уникален фрагмент {name}, статья {number}: {prefix!r}")
    return hits[0]


@dataclass(frozen=True)
class Patch:
    bill: int
    source: str
    article: str
    locator: str
    old: str
    new: str
    kind: str  # replace, add_part, add_article
    marker: str = ""


@dataclass
class BillSpec:
    folder: str
    bill: dict
    patches: list[Patch]


class Rows:
    def __init__(self, number: int):
        self.number = number
        self.rows: list[tuple[str, str]] = []
        self.patches: list[Patch] = []

    def replace(self, source: str, number: str, locator: str, old: str, new: str) -> None:
        old = clean(old)
        new = clean(new)
        body = article(source, number)
        if not old or body.count(old) != 1:
            raise ValueError(f"Не найден или не уникален исходный фрагмент: {locator}: {old[:100]!r}")
        if not plain(new).strip():
            raise ValueError(f"Пустая редакция: {locator}")
        head = f"{bold(TITLES[source])}\n{locator}\n"
        self.rows.append((head + "[[R]]" + old + "[[/R]]",
                          head + "[[G]]" + new + "[[/G]]"))
        self.patches.append(Patch(self.number, source, number, locator, old, plain(new), "replace"))

    def add_part(self, source: str, number: str, locator: str, part: str, new: str) -> None:
        pattern = rf"^ч\.\s*{re.escape(part)}(?:\.(?!\d)|\s|$)"
        if re.search(pattern, article(source, number), re.I | re.M):
            raise ValueError(f"Предлагаемая часть уже существует: {locator}")
        head = f"{bold(TITLES[source])}\n{locator}\n"
        self.rows.append((head + "В действующей редакции отсутствует.",
                          head + "[[G]]" + clean(new) + "[[/G]]"))
        self.patches.append(Patch(self.number, source, number, locator, "", plain(clean(new)),
                                  "add_part", part))

    def add_article(self, source: str, number: str, locator: str, new: str) -> None:
        existing = [line for line in source_lines(source)
                    if (match := ARTICLE_HEAD.match(line)) and match.group(1) == number]
        if existing:
            raise ValueError(f"Предлагаемая статья уже существует: {locator}")
        head = f"{bold(TITLES[source])}\n{locator}\n"
        self.rows.append((head + "В действующей редакции отсутствует.",
                          head + "[[G]]" + clean(new) + "[[/G]]"))
        self.patches.append(Patch(self.number, source, number, locator, "", plain(clean(new)),
                                  "add_article", number))


def make_spec(number: int, folder: str, filename: str, subtitle: str,
              purpose: str, content: Rows) -> BillSpec:
    b = billkit.bill(number, "", filename, subtitle, purpose,
                     "SECTION. 2. ВНЕСЕНИЕ ПРАВОК В ЗАКОНОДАТЕЛЬСТВО ШТАТА", content.rows)
    b["clear_template_metadata"] = True
    # Чуть более компактная таблица избегает пустой последней страницы при печати.
    b["table_font_size"] = 10.5 if number in (306, 307) else 11
    b["keep_rows_together"] = tuple(
        plain(left).split("\n", 2)[1] for left, right in content.rows
        if max(len(plain(left)), len(plain(right))) < 1100
    )
    # В ACT. 306 полное сравнение части 2 удобнее читать без разрыва посередине.
    if number == 306:
        b["keep_rows_together"] += ("Статья 19, часть 2",)
    return BillSpec(folder, b, content.patches)


def specs() -> list[BillSpec]:
    result = []

    # ACT. 304. DEA фиксируется только в объеме, сообщенном пользователем;
    # английская расшифровка и дополнительные полномочия не придумываются.
    r = Rows(304)
    r.add_article(FIB, "22", "Глава V, статья 22",
        "Статья 22. DEA - подразделение Федерального Расследовательского Бюро, "
        "осуществляющее противодействие незаконному обороту наркотических средств "
        "и психотропных веществ в пределах полномочий Бюро.")
    cid = unique_line(PC, "18", "и) Сотрудники следующих отделов:")
    if cid.count("Criminal Investigation Department") != 1:
        raise ValueError("Исходное наименование CID в ПК изменилось")
    r.replace(PC, "18", "Статья 18, часть 1, пункт «и»", cid,
              cid.replace("Criminal Investigation Department", "Criminal Investigative Division"))
    result.append(make_spec(304, "Законопроекты 304 - DEA и название CID",
        "ACT.304.Закон о ФРБ и Процессуальный кодекс.docx",
        f"о внесении изменений в {bold(TITLES[FIB])} и {bold(TITLES[PC])}",
        "Законопроект закрепляет подразделение DEA и уточняет наименование CID.", r))

    # ACT. 305. Основания, порядок, иммунитет и существующие запреты на спецсредства сохраняются.
    r = Rows(305)
    r.add_part(PC, "29", "Статья 29, часть 8", "8",
        "ч. 8. Прокурор, старший прокурор, заместитель Генерального прокурора, "
        "Генеральный прокурор и иной сотрудник Офиса Генерального прокурора, уполномоченный "
        "на процессуальные действия, при исполнении служебных обязанностей вправе при "
        "необходимости проводить первичный и вторичный личный обыск задержанного, в том числе "
        "обследовать одежду, карманы, сумки и иные находящиеся при нём вещи, а также проверять "
        "его документы. Обыск производится на основаниях и в порядке, предусмотренных настоящим "
        "Кодексом, с соблюдением гарантий неприкосновенности и иных установленных законом ограничений. "
        "Обязательность вторичного обыска в случаях, предусмотренных настоящим Кодексом, сохраняется.")
    result.append(make_spec(305, "Законопроекты 305 - обыск задержанного сотрудником ОГП",
        "ACT.305.Процессуальный кодекс.docx", f"о внесении изменений в {bold(TITLES[PC])}",
        "Законопроект уточняет полномочия сотрудников Офиса Генерального прокурора при обыске задержанного.", r))

    # ACT. 306. Новая часть не заменяет часть 1 и примечания, меняемые ACT. 302.
    r = Rows(306)
    r.add_part(PC, "19", "Статья 19, часть 1.1", "1.1",
        "ч. 1.1. Если в случаях, предусмотренных частями 1 и 4 настоящей статьи, "
        "при задержании присутствует прокурор Офиса Генерального прокурора, а другой "
        "прокурор не принял вызов и не участвует в задержании по пункту «в» части 1 статьи 18 "
        "настоящего Кодекса, присутствующий прокурор вправе гласно объявить о принятии задержания "
        "к рассмотрению. После объявления он обладает полномочиями прокурора, принявшего "
        "вызов, и принимает решение в порядке части 2 настоящей статьи. В этом случае вызов "
        "прокурора по частям 1 и 4 настоящей статьи не требуется.\n"
        "Прокурор для проведения надзора не считается принявшим задержание к рассмотрению "
        "автоматически. Для принятия он гласно объявляет об этом и прекращает участие в "
        "качестве надзорного прокурора.\n"
        "Если начальство задержанного находится на месте и подтвердило личность и полномочия, "
        "его вызов не требуется.")
    old_first = (
        "ч. 2. По приезде руководства задержанного и сотрудника Офиса Генерального прокурора "
        "Штата San-Andreas, сотрудником, осуществившим задержание, должны быть представлены "
        "доказательства совершения правонарушения задержанным сотруднику Офиса Генерального "
        "прокурора и руководству задержанного."
    )
    new_first = (
        "ч. 2. По прибытии или при присутствии на месте задержания руководства задержанного "
        "и сотрудника Офиса Генерального прокурора штата San-Andreas, принявшего вызов или "
        "принявшего задержание к рассмотрению в порядке части 1.1 настоящей статьи, сотрудник, "
        "осуществивший задержание, представляет им доказательства совершения правонарушения "
        "задержанным. При невозможности прибытия руководства доказательства представляются "
        "указанному сотруднику Офиса Генерального прокурора."
    )
    old_part = unique_line(PC, "19", "ч. 2. По приезде руководства задержанного")
    second = "Сотрудник Офиса Генерального прокурора дает оценку"
    third = "В случае, если сотрудник Офиса Генерального прокурора не признает"
    if any(old_part.count(fragment) != 1 for fragment in (old_first, second, third)):
        raise ValueError("Содержание части 2 статьи 19 изменилось")
    new_part = (old_part.replace(old_first, new_first, 1)
                .replace(second, "Указанный сотрудник Офиса Генерального прокурора дает оценку", 1)
                .replace(third, "В случае, если указанный сотрудник Офиса Генерального прокурора не признает", 1))
    r.replace(PC, "19", "Статья 19, часть 2", old_part, new_part)
    r.replace(PC, "20", "Статья 20, часть 2, пункт «в»",
        unique_line(PC, "20", "в) вызова и разбирательства"),
        "в) вызова сотрудника Офиса Генерального прокурора и (или) начальства задержанного "
        "либо разбирательства с участием хотя бы одного из них, если задержанный является "
        "сотрудником государственного органа, сотрудником Weazel News или частным адвокатом;")
    result.append(make_spec(306, "Законопроекты 306 - присутствующие прокурор и начальство",
        "ACT.306.Процессуальный кодекс.docx", f"о внесении изменений в {bold(TITLES[PC])}",
        "Законопроект уточняет участие присутствующего прокурора и начальства задержанного.", r))

    # ACT. 307. Специальные основания частей 4 и 7 статьи 29 остаются в силе.
    r = Rows(307)
    old = unique_line(PC, "29", "ч. 1. Подозреваемый может быть подвергнут")
    new = (
        "ч. 1. За исключением иных случаев, предусмотренных настоящим Кодексом, подозреваемый "
        "может быть подвергнут личному обыску только во время задержания и (или) ареста либо "
        "в случае, если у уполномоченного лица имеется подозрение о наличии у гражданина "
        "запрещенных предметов, веществ, опасных для окружающих при нахождении на территории "
        "государственного органа."
    )
    r.replace(PC, "29", "Статья 29, часть 1", old, new)
    old = unique_line(FIB, "9", "и) проверять у лиц документы")
    new = (
        "и) проверять у лиц документы, удостоверяющие их личность, если имеются достаточные "
        "основания подозревать их в совершении административных правонарушений или преступлений; "
        "осуществлять личный досмотр и досмотр находящихся при них вещей в случаях и порядке, "
        "установленных " + bold("Процессуальным кодексом штата Сан-Андреас") + "; "
        "осуществлять досмотр транспортных средств и находящихся в них грузов при подозрении, "
        "что они используются в целях совершения указанных административных правонарушений "
        "или преступлений;"
    )
    r.replace(FIB, "9", "Статья 9, часть 1, пункт «и» о проверке и досмотре", old, new)
    result.append(make_spec(307, "Законопроекты 307 - основания личного обыска и досмотра",
        "ACT.307.Процессуальный кодекс и Закон о ФРБ.docx",
        f"о внесении изменений в {bold(TITLES[PC])} и {bold(TITLES[FIB])}",
        "Законопроект согласует основания личного обыска и досмотра.", r))

    # ACT. 308. Сохраняем требование согласования, включая исключение для руководства IB.
    r = Rows(308)
    old = unique_line(FIB, "21.1", "- Следователь IB уполномочен выносить постановление о наложении")
    r.replace(FIB, "21.1", "Статья 21.1, часть 2, обязательство о явке", old,
        "- Следователь IB вправе ходатайствовать перед прокурором или судом о применении "
        "обязательства о явке в порядке, установленном " + bold("Процессуальным кодексом штата Сан-Андреас") + ";")
    old = unique_line(FIB, "21.4", "ч. 2 Самостоятельная передача делопроизводств")
    r.replace(FIB, "21.4", "Статья 21.4, часть 2", old,
        "ч. 2 Самостоятельная передача делопроизводств без согласования, предусмотренного "
        "частью 1 настоящей статьи, не допускается, за исключением случая, предусмотренного "
        "частью 3 настоящей статьи. Несогласованная передача сама по себе не делает материалы "
        "недопустимыми доказательствами; допустимость каждого доказательства определяется "
        "в порядке, установленном " + bold("Процессуальным кодексом штата Сан-Андреас") + ".")
    result.append(make_spec(308, "Законопроекты 308 - полномочия и материалы IB",
        "ACT.308.Закон о ФРБ.docx", f"о внесении изменений в {bold(TITLES[FIB])}",
        "Законопроект уточняет порядок применения обязательства о явке и оценки материалов IB.", r))

    # ACT. 309. Во втором предложении примечания 2 ACT. 302 исходный текст не меняет;
    # его совмещение с новой редакцией первого предложения описано в пояснении.
    r = Rows(309)
    old = unique_line(PC, "17", "з) В случае, если задержанный является государственным служащим")
    r.replace(PC, "17", "Статья 17, часть 2, пункт «з»", old,
        "з) В случае, если задержанный является государственным служащим, сотрудником Weazel News "
        "или частным адвокатом с действительной лицензией частного адвоката, вызвать его "
        "начальство в порядке, предусмотренном статьей 19 настоящего Кодекса.")
    old = ("В случае подтверждения вины подчинённого, начальство по первому требованию "
           "обязуется прекратить с ним трудовые отношения")
    r.replace(PC, "19", "Статья 19, часть 1, примечание 2, второе предложение", old,
        "Прекращение трудовых отношений с задержанным осуществляется в порядке части 3 настоящей статьи.")
    result.append(make_spec(309, "Законопроекты 309 - увольнение задержанного",
        "ACT.309.Процессуальный кодекс.docx", f"о внесении изменений в {bold(TITLES[PC])}",
        "Законопроект согласует положения о прекращении трудовых отношений с задержанным.", r))

    # ACT. 310. Общее правило статьи 2 ПК по выбору пользователя не изменяется.
    r = Rows(310)
    old = (
        "В случае, если выявленное противоречие касается закона штата San-Andreas, Генеральный "
        "прокурор вправе своим постановлением временно приостановить его применение до решения "
        "Конституционного суда или иного компетентного органа, с обязательным направлением "
        "соответствующего представления в течение 24 часов с момента приостановки."
    )
    r.replace(OGP, "18", "Статья 18, часть 3, второе предложение", old,
        "При выявлении противоречия в законе штата San-Andreas Генеральный прокурор вправе "
        "поставить перед компетентным органом вопрос о его проверке и устранении противоречия, "
        "а при наличии оснований - о приостановлении применения закона в установленном законом порядке.")
    result.append(make_spec(310, "Законопроекты 310 - рассмотрение противоречий закона",
        "ACT.310.Закон об Офисе Генерального прокурора.docx",
        f"о внесении изменений в {bold(TITLES[OGP])}",
        "Законопроект уточняет порядок реагирования на противоречие в законе.", r))

    # ACT. 311. Существующие законные основания и исключения применения силы не меняются.
    r = Rows(311)
    old = unique_line(FIB, "18", "6. Использование силовых методов задержания")
    r.replace(FIB, "18", "Статья 18, часть 1, пункт 6", old,
        "6. Использование силовых методов задержания и огнестрельного оружия в случаях и порядке, "
        "установленных настоящим Законом и " + bold("Процессуальным кодексом штата Сан-Андреас") + ";")
    result.append(make_spec(311, "Законопроекты 311 - применение силы ATF",
        "ACT.311.Закон о ФРБ.docx", f"о внесении изменений в {bold(TITLES[FIB])}",
        "Законопроект согласует применение силы и оружия сотрудниками ATF с установленным порядком.", r))

    # ACT. 312. Только проверяемые опечатки, явная ссылка и повтор номера пункта.
    r = Rows(312)
    old = unique_line(PC, "18", "ч. 4 Юристы (стажеры)")
    if old.count("п. «к» ч. 1") != 1:
        raise ValueError("Ссылка на юристов-стажеров изменилась")
    r.replace(PC, "18", "Статья 18, часть 4", old, old.replace("п. «к» ч. 1", "п. «л» ч. 1"))
    old = (
        "- Сотрудники федеральных и региональных ведомств вправе вправе на отработку статей "
        "военной компетен\n- ции только по одобрению запроса старшим составом военного органа."
    )
    new = (
        "- Сотрудники федеральных и региональных ведомств вправе на отработку статей военной "
        "компетенции только по одобрению запроса старшим составом военного органа."
    )
    r.replace(PC, "35", "Статья 35, часть 3, военная компетенция", old, new)
    old = unique_line(PC, "35", "- Сотрудники федеральных и региональных ведомств вправе вправе на отработку статей финансовой")
    r.replace(PC, "35", "Статья 35, часть 3, финансовая компетенция", old,
              old.replace("вправе вправе", "вправе"))
    old = "решение об увольнении остается на усмотрение работодателя или сотрудника ОГП.."
    r.replace(PC, "19", "Статья 19, часть 3, фрагмент", old, old[:-1])
    old = unique_line(FIB, "9", "и) проводить криминалистические")
    r.replace(FIB, "9", "Статья 9, часть 1, пункт об экспертизах", old, "м)" + old[2:])
    old = unique_line(FIB, "5", "а.1) Защита Соединенных Штатов от операций иностранной;")
    r.replace(FIB, "5", "Статья 5, часть 1, пункт «а.1»", old,
              old.replace("иностранной; разведки", "иностранной разведки"))
    old = unique_line(FIB, "5", "в) Защита гражданских прав Борьба")
    r.replace(FIB, "5", "Статья 5, часть 1, пункт «в»", old,
              old.replace("прав Борьба", "прав; борьба"))
    old = unique_line(OGP, "14", "- старший прокурор -")
    r.replace(OGP, "14", "Статья 14, часть 4, старший прокурор", old,
              old.replace("заместителей;;", "заместителей;"))
    old = unique_line(OGP, "18", "ч. 2. Генеральный прокурор вправе ограничивать")
    r.replace(OGP, "18", "Статья 18, часть 2", old,
              old.replace("старшие прокуроры. вправе", "старшие прокуроры вправе"))
    old = unique_line(OGP, "18", "ч. 14. Генеральный прокурор, его заместители")
    r.replace(OGP, "18", "Статья 18, часть 14", old,
              old.replace("San-Andreas.Старшие", "San-Andreas. Старшие"))
    old = unique_line(REGIONAL, "20", "ч. 2 При оцеплении участков местности")
    r.replace(REGIONAL, "20", "Статья 20, часть 2", old, old.replace("обобеспечения", "обеспечения"))
    old = unique_line(LABOUR, "32", "ч. 3 Если со дня получения дисциплинарного взыскания")
    r.replace(LABOUR, "32", "Статья 32, часть 3", old, old.replace("в течение которой", "в течение которых"))
    result.append(make_spec(312, "Законопроекты 312 - технические исправления",
        "ACT.312.Технические исправления законодательства.docx",
        "о внесении технических изменений в законодательство штата Сан-Андреас",
        "Законопроект исправляет очевидные описки, повтор обозначения и ошибочную внутреннюю ссылку.", r))

    return result


def polish_unsigned(path: Path) -> None:
    """Убирает подпись образца и удерживает сравнительную таблицу на листе."""
    doc = Document(path)
    if len(doc.sections) != 1 or len(doc.tables) != 1:
        raise ValueError("Неожиданная структура образца ACT. 260")
    section, table = doc.sections[0], doc.tables[0]

    # Поле PAGE остаётся рабочим; вместо имени автора образца - пустое поле.
    paragraphs = [p for p in section.footer.paragraphs if "Attest: Marcus Nomad" in p.text]
    if len(paragraphs) != 1:
        raise ValueError("Не найдено единственное поле удостоверения образца")
    p = paragraphs[0]
    runs = p.runs
    start = next(i for i, run in enumerate(runs) if "Attest:" in run.text)
    tail = "".join(run.text for run in runs[start:])
    if tail.count("Attest: Marcus Nomad") != 1:
        raise ValueError("Неожиданное содержимое поля удостоверения")
    runs[start].text = tail.replace("Attest: Marcus Nomad", "Attest: __________________")
    for run in runs[start + 1:]:
        run.text = ""
    tabs = [run for run in p.runs if run.text == "\t"]
    if len(tabs) < 2:
        raise ValueError("Неожиданное расположение поля удостоверения")
    for run in tabs[-2:]:
        run.text = ""

    # В колонтитуле исходного шаблона есть и графическая подпись. Удаляем
    # не только её элемент, но и связь с изображением внутри пакета DOCX.
    footer = section.footer
    drawings = footer._element.xpath(".//w:drawing")
    if len(drawings) != 1:
        raise ValueError("Не найдена единственная графическая подпись образца")
    image_ids = set(drawings[0].xpath(".//@r:embed"))
    if len(image_ids) != 1:
        raise ValueError("Неожиданная связь графической подписи")
    drawings[0].getparent().remove(drawings[0])
    for rel_id in image_ids:
        if rel_id in footer._element.xpath(".//@r:id | .//@r:embed | .//@r:link"):
            raise ValueError("Изображение подписи используется повторно")
        footer.part.drop_rel(rel_id)

    # В образце таблица касается края страницы; отступ в 0,3 дюйма предотвращает
    # обрезание рамок при печати. Сохраняем две равные колонки и оформление ACT. 260.
    outer_margin = 432
    half = (section.page_width.twips - 2 * outer_margin) // 2
    for name, width in (("w:tblW", 2 * half), ("w:tblInd", outer_margin - section.left_margin.twips)):
        element = table._tbl.tblPr.find(qn(name))
        if element is None:
            raise ValueError(f"Не найден параметр таблицы {name}")
        element.set(qn("w:w"), str(width))
        element.set(qn("w:type"), "dxa")
    for column in table._tbl.tblGrid.gridCol_lst:
        column.set(qn("w:w"), str(half))
    for row in table.rows:
        for cell in row.cells:
            cell.width = Twips(half)
    tr_pr = table.rows[0]._tr.get_or_add_trPr()
    if tr_pr.find(qn("w:tblHeader")) is None:
        tr_pr.append(OxmlElement("w:tblHeader"))
    trailing = table._tbl.getnext()
    if (trailing is not None and trailing.tag == qn("w:p") and not "".join(trailing.itertext())
            and trailing.getnext() is not None and trailing.getnext().tag == qn("w:sectPr")):
        trailing.getparent().remove(trailing)

    # Счётчики страниц и слов от образца не относятся к новому документу.
    parts = [part for part in doc.part.package.parts if str(part.partname) == "/docProps/app.xml"]
    if len(parts) != 1:
        raise ValueError("Не найдены свойства приложения")
    app = etree.fromstring(parts[0].blob)
    ns = "{http://schemas.openxmlformats.org/officeDocument/2006/extended-properties}"
    for name in ("TotalTime", "Pages", "Words", "Characters", "CharactersWithSpaces", "Lines", "Paragraphs"):
        element = app.find(ns + name)
        if element is not None:
            app.remove(element)
    parts[0]._blob = etree.tostring(app, encoding="UTF-8", xml_declaration=True, standalone=True)
    doc.save(path)


def build_bundle(documents: list[BillSpec]) -> None:
    """Упаковывает новые проекты и пояснения, не затрагивая старые материалы."""
    paths = [OUT / "README.md"]
    for item in documents:
        folder = OUT / item.folder
        paths.extend((folder / item.bill["file"], folder / "ПОЯСНЕНИЕ К ПАПКЕ.md"))
    missing = [str(path) for path in paths if not path.is_file()]
    if missing:
        raise FileNotFoundError("Для комплекта отсутствуют файлы: " + ", ".join(missing))
    temporary = BUNDLE.with_suffix(".tmp")
    try:
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for path in paths:
                archive.write(path, path.relative_to(OUT).as_posix())
        os.replace(temporary, BUNDLE)
    finally:
        temporary.unlink(missing_ok=True)
    print("OK", BUNDLE.name)


def main(only: int | None = None) -> None:
    documents = specs()
    numbers = {item.bill["num"] for item in documents}
    if only is not None and only not in numbers:
        raise ValueError(f"Нет проекта ACT. {only}")
    for item in documents:
        if only is not None and item.bill["num"] != only:
            continue
        target = OUT / item.folder
        target.mkdir(parents=True, exist_ok=True)
        # Не заменять документ, пока не убраны чужая подпись и данные шаблона.
        with TemporaryDirectory(prefix=".build-", dir=target) as temporary:
            build(item.bill, temporary)
            draft = Path(temporary) / item.bill["file"]
            polish_unsigned(draft)
            os.replace(draft, target / item.bill["file"])
    build_bundle(documents)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", type=int, choices=range(304, 313), metavar="НОМЕР")
    main(parser.parse_args().only)
