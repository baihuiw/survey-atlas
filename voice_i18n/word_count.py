"""Use the same TinySegmenter model in Python and the Japanese browser counter."""
import re
from functools import lru_cache

@lru_cache(maxsize=1)
def japanese_tokenizer():
    from tinysegmenter import TinySegmenter
    return TinySegmenter()

def word_count(value, language):
    value = value or ""
    if language != "ja":
        return len(value.split())
    # Split on spaces first for stable handling of mixed Japanese/Latin text.
    return sum(any(char.isalnum() for char in token)
               for chunk in value.split()
               for token in japanese_tokenizer().tokenize(chunk))
