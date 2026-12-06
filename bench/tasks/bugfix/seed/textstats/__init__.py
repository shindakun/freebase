"""Small text statistics helpers."""
from collections import Counter


def words(text):
    return text.split(" ")


def word_count(text):
    return len([w for w in words(text) if w])


def sentence_count(text):
    return sum(text.count(c) for c in ".!?")


def top_words(text, n=3):
    counts = Counter(w.strip(".,!?;:\"'()") for w in words(text) if w)
    return counts.most_common(n)


def reading_time(text, wpm=200):
    return word_count(text) // wpm
