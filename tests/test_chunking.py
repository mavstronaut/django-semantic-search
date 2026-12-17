import itertools

from search.chunking import chunk_pages, split_sentences
from search.extract import Page


def words(n: int, prefix: str = "w") -> str:
    return " ".join(f"{prefix}{i}" for i in range(n))


def test_split_sentences():
    assert split_sentences("One thing. Two things! Three?") == [
        "One thing.",
        "Two things!",
        "Three?",
    ]


def test_short_page_is_one_chunk():
    chunks = chunk_pages(
        [Page(1, "A short page. Only two sentences.")], max_words=50, overlap_words=10
    )
    assert len(chunks) == 1
    assert chunks[0].page_number == 1


def test_chunks_respect_the_word_limit():
    text = " ".join(f"Sentence {i} has exactly six words." for i in range(60))
    chunks = chunk_pages([Page(1, text)], max_words=40, overlap_words=10)
    assert len(chunks) > 1
    assert all(chunk.word_count <= 40 for chunk in chunks)
    assert [chunk.index for chunk in chunks] == list(range(len(chunks)))


def test_consecutive_chunks_overlap_by_whole_sentences():
    text = " ".join(f"Sentence number {i} is here." for i in range(40))
    chunks = chunk_pages([Page(1, text)], max_words=30, overlap_words=10)
    assert len(chunks) > 2
    for first, second in itertools.pairwise(chunks):
        first_sentences = split_sentences(first.text)
        second_sentences = split_sentences(second.text)
        shared = [s for s in second_sentences if s in first_sentences]
        # The next chunk opens with the previous chunk's last sentences, up to 10 words.
        assert shared
        assert shared == first_sentences[-len(shared) :] == second_sentences[: len(shared)]
        assert sum(len(s.split()) for s in shared) <= 10


def test_one_overlong_sentence_is_split():
    chunks = chunk_pages([Page(1, words(250))], max_words=100, overlap_words=0)
    assert len(chunks) == 3
    assert all(chunk.word_count <= 100 for chunk in chunks)


def test_chunks_never_cross_pages():
    pages = [Page(1, "Page one text."), Page(2, "Page two text.")]
    chunks = chunk_pages(pages, max_words=100, overlap_words=20)
    assert [(c.page_number, c.text) for c in chunks] == [
        (1, "Page one text."),
        (2, "Page two text."),
    ]
