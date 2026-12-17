from search.evaluation import EvalQuery, QueryResult, Report, load_queries


def result(relevant, ranked, kind="mixed"):
    return QueryResult(EvalQuery("q", "question", tuple(relevant), kind), ranked)


def test_hit_at_k_and_reciprocal_rank():
    row = result(["b"], ["a", "b", "c"])
    assert not row.hit_at(1)
    assert row.hit_at(2)
    assert row.reciprocal_rank() == 0.5


def test_report_metrics():
    report = Report(
        "test",
        [
            result(["a"], ["a"]),
            result(["a"], ["b", "c", "d"]),
            result([], [], kind="none"),
            result([], ["x"], kind="none"),
        ],
    )
    assert report.hit_rate(1) == 0.5
    assert report.mrr() == 0.5
    assert report.abstention_rate() == 0.5
    assert len(report.misses()) == 1


def test_labelled_questions_load_and_point_at_real_documents():
    from search.evaluation import corpus_paths

    slugs = {path.stem for path in corpus_paths()}
    queries = load_queries()
    assert len(queries) == 40
    assert {slug for q in queries for slug in q.relevant} <= slugs
