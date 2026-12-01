import pytest

from app.reranker import MAX_RERANK_CANDIDATES, rerank_prefix


class StubReranker:
    def __init__(self, scores):
        self.scores = scores
        self.seen = []

    def score(self, query, passages):
        self.seen.append((query, passages))
        return self.scores


def test_reranks_only_bounded_prefix_and_keeps_stable_ties():
    items = list(range(25))
    reranker = StubReranker([0.5, 0.9, 0.9] + [0.0] * 17)
    result = rerank_prefix(items, 'query', reranker, str, limit=20)
    assert result[:4] == [1, 2, 0, 3]
    assert result[20:] == items[20:]
    assert len(reranker.seen[0][1]) == 20


def test_disabled_path_returns_original_items_without_scoring():
    items = [1, 2]
    assert rerank_prefix(items, 'query', None, str) is items


@pytest.mark.parametrize('scores', [[1], [float('nan'), 0], [True, 0], ['high', 0]])
def test_rejects_invalid_scores(scores):
    with pytest.raises(ValueError, match='Invalid local reranker scores'):
        rerank_prefix([1, 2], 'query', StubReranker(scores), str)


def test_rejects_unbounded_rerank_limit():
    with pytest.raises(ValueError, match='Invalid reranking request'):
        rerank_prefix([1], 'query', StubReranker([1]), str, limit=MAX_RERANK_CANDIDATES + 1)
