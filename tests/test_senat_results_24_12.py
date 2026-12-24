import unittest

from make_senat_results_24_12 import (
    COMPLETED,
    OPEN,
    NOTES,
    RESULT_ROWS,
    SPEAKER_CHANGE,
    result_bbcode,
    result_label,
    result_markdown,
    validate_source,
)


class SenateResults2412Tests(unittest.TestCase):
    def test_source_records_match_all_completed_and_open_polls(self):
        self.assertTrue(validate_source())
        self.assertEqual(len(COMPLETED), 13)
        self.assertEqual(len(OPEN), 2)
        self.assertEqual(len(RESULT_ROWS), 15)

    def test_completed_vote_totals_are_consistent(self):
        for poll in COMPLETED:
            counts = [int(part.rsplit("—", 1)[1].strip()) for part in poll.counts.split(";")]
            self.assertEqual(sum(counts), poll.total, poll.key)

    def test_open_polls_are_in_main_table_but_remain_open(self):
        keys = [poll.key for poll in RESULT_ROWS]
        self.assertEqual(keys.index("340") + 1, keys.index("337"))
        self.assertLess(keys.index("337"), keys.index("341"))
        self.assertEqual(RESULT_ROWS[keys.index("340")].time_label,
                         "16:15:08 / ≈25.12.2026 14:15")
        self.assertEqual(RESULT_ROWS[keys.index("337")].time_label,
                         "16:25:50 / ≈25.12.2026 15:26")
        self.assertEqual(result_label(RESULT_ROWS[keys.index("340")]), "Открыт")
        self.assertEqual(result_label(RESULT_ROWS[keys.index("337")]), "Открыт")

    def test_completed_poll_labels_are_accepted_or_not_accepted(self):
        by_key = {poll.key: result_label(poll) for poll in COMPLETED}
        self.assertEqual(by_key["327"], "Принято")
        self.assertEqual(by_key["334"], "Не принято")
        self.assertEqual(by_key["opening"], "Открыто")
        self.assertEqual(by_key["closing"], "Закрыто")
        self.assertEqual(by_key["speaker"], "Yad Montenegro")
        self.assertEqual(by_key["vice-speaker"], "Marcus Nomad")

    def test_official_format_uses_date_emphasis_and_avoids_process_notes(self):
        markdown = result_markdown()
        bbcode = result_bbcode()
        self.assertIn("***24 декабря 2026 года***", markdown)
        self.assertIn("OFFICE of THE SPEAKER of THE SENATE", bbcode)
        self.assertIn("24 декабря 2026 года", bbcode)
        self.assertIn("[COLOR=rgb(150, 46, 46)]", bbcode)
        self.assertIn("[COLOR=rgb(145, 103, 32)]", bbcode)
        self.assertIn('[td width="27%"][CENTER][SIZE=5][B][I]Голоса по вариантам', bbcode)
        for text in (markdown, bbcode):
            lowered = text.lower()
            for term in ("экспорт", "выгрузк", "docx", "download_error", "jsonl", "парсинг"):
                self.assertNotIn(term, lowered)

    def test_speaker_transition_reports_roles_and_applicable_rules(self):
        text = " ".join(SPEAKER_CHANGE)
        for term in ("Marcus Nomad", "Yad Montenegro", "10 голосов", "Статья 8", "статья 8.1",
                     "статья 8.2", "статье 8.3", "статья 8.4", "статья 10",
                     "Заместитель Спикера", "не устанавливает отдельную процедуру",
                     "материалы заседания не подтверждают"):
            self.assertIn(term, text)

    def test_combined_table_distinguishes_open_polls_and_legal_status(self):
        markdown = result_markdown()
        bbcode = result_bbcode()
        for text in (markdown, bbcode):
            self.assertIn("Результаты голосований", text)
            self.assertIn("ACT. 337", text)
            self.assertIn("ACT. 340", text)
            self.assertIn("Принято", text)
            self.assertIn("Не принято", text)
            self.assertIn("Открыт", text)
            self.assertIn("не устанавливает", text)
            self.assertIn("не самостоятельное юридическое решение", text)
        self.assertNotIn("Опросы, оставшиеся открытыми к закрытию заседания", markdown)
        self.assertNotIn("Принят Сенатом", markdown)
        self.assertNotIn("Отклонён Сенатом", markdown)

    def test_notes_do_not_conflate_speaker_and_vice_speaker_initiatives(self):
        joined = " ".join(NOTES)
        self.assertIn("не тождественно голосованию", joined)
        self.assertIn("Merkyla Justice", joined)
        self.assertIn("Marcus Nomad", joined)


if __name__ == "__main__":
    unittest.main()
