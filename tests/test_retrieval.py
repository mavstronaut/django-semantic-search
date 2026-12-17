import pytest

from search.retrieval import _snippet, reciprocal_rank_fusion, search


def test_reciprocal_rank_fusion_rewards_agreement():
    scores = reciprocal_rank_fusion([(1, 0.9), (2, 0.8)], [(2, 0.5), (3, 0.4)])
    assert max(scores, key=scores.get) == 2
    assert set(scores) == {1, 2, 3}


def test_keyword_search_finds_exact_codes(handbook):
    hits = search("Form MP-2", mode="keyword")
    assert hits[0].document_title == "Membership and Billing"
    assert hits[0].keyword_match


def test_hybrid_search_ranks_the_right_document_first(handbook):
    hits = search("how much is a locker a month", mode="hybrid")
    assert hits[0].document_title == "Storage Lockers"
    assert hits[0].similarity is not None


def test_semantic_search_returns_nothing_when_nothing_is_close(handbook):
    assert search("quarterly tax filing deadline", mode="semantic", min_similarity=0.9) == []


def test_one_result_per_document(handbook):
    hits = search("laser cutter", mode="hybrid", limit=10, min_similarity=0.0)
    ids = [hit.document_id for hit in hits]
    assert len(ids) == len(set(ids))


def test_search_can_be_limited_to_documents(handbook):
    lockers = handbook["lockers.md"]
    hits = search("laser cutter", mode="hybrid", document_ids=[lockers.pk], min_similarity=0.0)
    assert {hit.document_id for hit in hits} <= {lockers.pk}


def test_blank_query_returns_nothing(handbook):
    assert search("   ") == []


def test_unknown_mode_is_an_error(handbook):
    with pytest.raises(ValueError):
        search("locker", mode="fuzzy")


def test_snippet_escapes_html_before_adding_highlights():
    snippet = _snippet('\x02Locker\x03 <img src=x onerror="alert(1)"> & more')
    assert (
        snippet == "<mark>Locker</mark> &lt;img src=x onerror=&quot;alert(1)&quot;&gt; &amp; more"
    )


@pytest.mark.django_db
def test_document_markup_never_reaches_the_snippet():
    from search.ingest import ingest_bytes

    ingest_bytes(b"Locker rules: <script>alert(1)</script> lockers cost $12.", "x.txt")
    hit = search("locker rules", mode="keyword")[0]
    assert "<script" not in hit.snippet
    assert "<mark>Locker</mark>" in hit.snippet
