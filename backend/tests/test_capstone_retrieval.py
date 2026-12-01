from evaluate_capstone import evaluate


def test_synthetic_capstone_sources_are_retrievable_in_both_languages():
    result = evaluate()
    summary = result['summary']

    assert summary['retrieval_match_at_1'] == summary['retrieval_total'] == 30
    assert summary['retrieval_by_language']['en'] == {
        'total': 15, 'recall_at_3': 15, 'match_at_1': 15,
    }
    assert summary['retrieval_by_language']['ar'] == {
        'total': 15, 'recall_at_3': 15, 'match_at_1': 15,
    }
    assert summary['negative_passed'] == summary['negative_total'] == 4
