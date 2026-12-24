import unittest

from make_senat_results_24_12 import (
    COMPLETED,
    OPEN,
    NOTES,
    result_bbcode,
    result_markdown,
    validate_source,
)


class SenateResults2412Tests(unittest.TestCase):
    def test_source_records_match_all_completed_and_open_polls(self):
        self.assertTrue(validate_source())
        self.assertEqual(len(COMPLETED), 13)
        self.assertEqual(len(OPEN), 2)

    def test_completed_vote_totals_are_consistent(self):
        for poll in COMPLETED:
            if poll.key in {"speaker", "vice-speaker"}:
                counts = [int(part.rsplit("—", 1)[1].strip()) for part in poll.counts.split(";")]
            else:
                counts = [int(part.rsplit("—", 1)[1].strip()) for part in poll.counts.split(";")]
            self.assertEqual(sum(counts), poll.total, poll.key)

    def test_open_polls_are_not_misrepresented_as_final_results(self):
        completed_keys = {poll.key for poll in COMPLETED}
        self.assertTrue({"337", "340"}.isdisjoint(completed_keys))
        self.assertTrue(all("Опрос открыт" in poll.status for poll in OPEN))

    def test_summary_separates_poll_leader_from_legal_status(self):
        markdown = result_markdown()
        bbcode = result_bbcode()
        for text in (markdown, bbcode):
            self.assertIn("не устанавливает", text)
            self.assertIn("ACT.337", text)
            self.assertIn("ACT.340", text)
            self.assertIn("Merkyla Justice", text)
            self.assertIn("Marcus Nomad", text)
        self.assertNotIn("Принят Сенатом", markdown)
        self.assertNotIn("Отклонён Сенатом", markdown)

    def test_notes_do_not_conflate_speaker_and_vice_speaker_initiatives(self):
        joined = " ".join(NOTES)
        self.assertIn("не тождественна", joined)
        self.assertIn("Yad Montenegro", joined)
        self.assertIn("отдельный акт", joined)


if __name__ == "__main__":
    unittest.main()
