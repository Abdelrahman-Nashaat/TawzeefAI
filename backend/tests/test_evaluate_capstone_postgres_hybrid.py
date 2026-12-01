import pytest

from app.evaluate_capstone_postgres_hybrid import capstone_fixture, run


def test_capstone_fixture_maps_supported_and_unsupported_cases():
    fixture = capstone_fixture()

    assert fixture['version'] == 'capstone-handbook-retrieval-v1'
    assert len(fixture['documents']) == 1
    document = fixture['documents'][0]
    assert document['audience'] == 'staff'
    assert document['collection'] == 'handbook'
    assert len(document['pages']) == 15

    supported = [case for case in fixture['cases'] if case['expected'] is not None]
    unsupported = [case for case in fixture['cases'] if case['expected'] is None]
    assert len(supported) == 30
    assert len(unsupported) == 4
    assert all(case['collection'] == 'handbook' for case in fixture['cases'])

    page_by_title = {document['title']: document['pages']}
    for case in supported:
        source = case['expected']
        assert source['title'] in page_by_title
        assert source['page'] > 0
        page = page_by_title[source['title']][source['page'] - 1]
        assert page.strip()


def test_evaluation_requires_explicit_disposable_database_opt_in(monkeypatch):
    monkeypatch.delenv('TAWZEEF_TEST_POSTGRES', raising=False)

    with pytest.raises(RuntimeError, match='disposable database'):
        run('')
