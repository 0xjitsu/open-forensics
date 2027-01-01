"""Tiny tests for open-forensics. Run: python3 -m unittest discover -s tests -v"""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import forensics as F


class StatcheckStyle(unittest.TestCase):
    def verdict(self, text):
        rows = F.statcheck(text)
        self.assertEqual(len(rows), 1, rows)
        return rows[0]["verdict"]

    def test_correct_p_is_consistent(self):
        self.assertEqual(self.verdict("t(28) = 2.20, p = .036"), "consistent")

    def test_wrong_p_is_flagged(self):
        self.assertIn(self.verdict("t(28) = 2.20, p = .36"), ("inconsistent", "DECISION ERROR"))

    def test_bonferroni_adjusted_p_is_not_called_an_error(self):
        v = self.verdict("Pairwise tests used the Bonferroni correction. t(19) = 3.285, p = 0.012")
        self.assertIn("adjusted", v)


class Grim(unittest.TestCase):
    def test_possible_and_impossible_means(self):
        self.assertTrue(F.grim_possible("3.45", 20))
        self.assertFalse(F.grim_possible("3.44", 20))


class TorturedPhrases(unittest.TestCase):
    def test_known_phrase_is_found(self):
        res = F.tortured("We trained a profound neural organization.")
        self.assertIsNotNone(res)
        self.assertTrue(any(h["tortured"] == "profound neural organization" for h in res["hits"]))


class InputKind(unittest.TestCase):
    def test_classify(self):
        self.assertEqual(F.classify("10.3389/fpsyg.2023.1106571")[0], "doi")
        self.assertEqual(F.classify("PMC10495583")[0], "pmc")
        self.assertEqual(F.classify("1706.03762")[0], "arxiv")


if __name__ == "__main__":
    unittest.main()
