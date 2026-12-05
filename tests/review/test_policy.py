from mortis_engine.review import policy


def test_discovery_nominates_while_assessment_keeps_the_evidence_bar():
    options = {"review_sensitivity": "balanced", "review_mode": "commits"}
    assessment = policy.instructions(options)
    discovery = policy.instructions(options, discovery=True)
    assert "reachable trigger" in assessment and "introduced by the change" in assessment
    assert "Speculation" in assessment
    assert "Report likely defects" in discovery and "reachable trigger" not in discovery
    assert "Security restrictions remain mandatory." in discovery
    assert discovery.startswith(assessment.split("Require")[0])
    assert "present at this revision" in policy.instructions({**options, "review_mode": "all"})
    # Legacy runs without a selected sensitivity keep their original, policy-free instructions.
    assert policy.instructions({}) == policy.instructions({}, discovery=True) == ""
