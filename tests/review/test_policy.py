from mortis_engine.review import policy


def test_discovery_nominates_while_assessment_keeps_the_evidence_bar():
    options = {"review_sensitivity": "balanced", "review_mode": "commits"}
    assessment = policy.instructions(options)
    discovery = policy.instructions(options, discovery=True)
    assert "normal operation can produce" in assessment and "introduced by the change" in assessment
    assert "Speculation" in assessment
    assert "Report likely defects" in discovery and "normal operation" not in discovery
    assert "Security restrictions remain mandatory." in discovery
    assert discovery.startswith(assessment.split("Require")[0])
    assert "present at this revision" in policy.instructions({**options, "review_mode": "all"})
    # Legacy runs without a selected sensitivity keep their original, policy-free instructions.
    assert policy.instructions({}) == policy.instructions({}, discovery=True) == ""


def test_assessment_confirms_likely_defects_but_still_rejects_speculation():
    from mortis_engine.review import assessment

    text = assessment.INSTRUCTIONS
    assert "a specific interleaving does not need to be demonstrated" in text
    assert "no supplied counterevidence rules it out" in text
    assert "Missing context that could rebut the defect means uncertain" in text
    assert "Reject speculative future changes" in text and "disproven claims" in text
