from app.rag.queries import matches_focus


def test_evidence_must_match_the_question_disease_and_symptom():
    query = "路易体痴呆会有什么运动表现？"
    assert not matches_focus(query, "Frontotemporal disorders may affect movement.")
    assert matches_focus(query, "Lewy body dementia may affect movement.")


def test_evidence_must_mention_the_queried_intervention():
    query = "Can cinnamon oil reverse dementia?"
    assert not matches_focus(query, "The article discusses dementia care.")
