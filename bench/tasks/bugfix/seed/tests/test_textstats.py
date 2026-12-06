import unittest

from textstats import reading_time, sentence_count, top_words, word_count


class WordCount(unittest.TestCase):
    def test_spaces(self):
        self.assertEqual(word_count("one two  three"), 3)

    def test_other_whitespace(self):
        self.assertEqual(word_count("one\ttwo\nthree\r\nfour"), 4)

    def test_empty(self):
        self.assertEqual(word_count("   \n "), 0)


class SentenceCount(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(sentence_count("Hi. Who? Yes!"), 3)

    def test_ellipsis_and_runs(self):
        self.assertEqual(sentence_count("Wait... what?! No."), 3)

    def test_no_terminal_punctuation(self):
        self.assertEqual(sentence_count("a trailing fragment"), 1)

    def test_empty(self):
        self.assertEqual(sentence_count("  "), 0)

    def test_decimal_is_not_a_sentence_end(self):
        self.assertEqual(sentence_count("Pi is 3.14 today. Done."), 2)


class TopWords(unittest.TestCase):
    def test_case_insensitive(self):
        self.assertEqual(top_words("The the THE cat", 1), [("the", 3)])

    def test_ties_sorted_alphabetically(self):
        self.assertEqual(top_words("b a c b a c d", 3), [("a", 2), ("b", 2), ("c", 2)])

    def test_punctuation_and_newlines(self):
        self.assertEqual(top_words("dog.\ndog, cat\tcat! (dog)", 2), [("dog", 3), ("cat", 2)])


class ReadingTime(unittest.TestCase):
    def test_rounds_up(self):
        self.assertEqual(reading_time("w " * 201), 2)

    def test_short_text_is_one_minute(self):
        self.assertEqual(reading_time("just a few words"), 1)

    def test_empty_is_zero(self):
        self.assertEqual(reading_time(""), 0)

    def test_custom_wpm(self):
        self.assertEqual(reading_time("w " * 100, wpm=50), 2)


if __name__ == "__main__":
    unittest.main()
