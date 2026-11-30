from evaluation.evaluate import score


def test_score():
    item = {"expected_keywords": ["Paris", "France"], "expect_sources": True}
    assert score(item, {"answer": "Paris", "sources": ["a.pdf"]}) == {"keyword_recall": 0.5, "has_sources": 1.0}
    assert score(item, {"answer": "x", "sources": []})["has_sources"] == 0.0
