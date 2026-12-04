import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from inference.stylist_assistant import build_reply, parse_request  # noqa: E402


class ParseRequestTests(unittest.TestCase):
    def test_roman_urdu_mehndi(self):
        r = parse_request("Kal mehndi pe jana hai, kuch peela aur simple pehenna hai, jeans nahi")
        self.assertEqual("Mehndi", r.occasion)
        self.assertEqual(["yellow"], r.colours)
        self.assertEqual("simple", r.vibe)
        self.assertEqual(["jeans"], r.avoid_pieces)

    def test_english_interview(self):
        r = parse_request("Job interview tomorrow, I want my black trousers and a white shirt")
        self.assertEqual("Office", r.occasion)
        self.assertEqual(["black", "white"], r.colours)
        self.assertEqual(["trousers", "shirt"], r.pieces)

    def test_negated_colour_and_desi(self):
        r = parse_request("Walima pe desi elegant outfit chahiye, no red")
        self.assertEqual("Walima", r.occasion)
        self.assertEqual("desi", r.style)
        self.assertEqual("dressy", r.vibe)
        self.assertEqual(["red"], r.avoid_colours)

    def test_unknown_event_uses_own_words(self):
        r = parse_request("pottery workshop this weekend")
        self.assertEqual("pottery workshop this weekend", r.occasion)

    def test_reply_mentions_missing_pieces(self):
        r = parse_request("party with my lehenga")
        reply = build_reply(r, 0, ["lehenga"])
        self.assertIn("lehenga", reply)


if __name__ == "__main__":
    unittest.main()
