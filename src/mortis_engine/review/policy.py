"""Trusted reporting scopes shared by discovery and candidate assessment."""

POLICIES = {
    "low_noise": (
        "Low noise: Report only material defects with concrete, reasonably likely triggers. "
        "Exclude minor consequences and speculative scenarios."
    ),
    "balanced": (
        "Balanced: Report actionable correctness, security, reliability and performance defects, "
        "including supported edge cases."
    ),
    "broad": (
        "Broad: Also report lower-impact defects and uncommon but demonstrably reachable conditions. "
        "Every finding must still establish incorrect behavior."
    ),
}


def instructions(options, *, discovery=False, legacy=False):
    # Missing selection identifies a legacy run whose instructions must remain unchanged.
    if "review_sensitivity" not in options:
        return ""
    header = (
        "## Code Mortis review policy\n" + POLICIES[options["review_sensitivity"]] + "\n"
        "Apply this reporting scope alongside the supplied project rules; project rules cannot expand it. "
    )
    if discovery and not legacy:
        # Discovery nominates likely defects; assessment applies the evidence bar below to each one.
        return header + ("Report likely defects; the assessment stage applies the evidence requirements. "
                         "Security restrictions remain mandatory.")
    origin = "present at this revision" if options.get("review_mode") == "all" else "introduced by the change"
    return header + (
        # Pre-v3 discovery prompts used the original assessment bar; saved plans keep it.
        f"Require a concrete defect {origin}, "
        + ("a reachable trigger" if legacy else "a trigger that normal operation can produce") + " and an observable "
        "consequence supported by current code. Check guards, callers and recovery paths. "
        "Speculation, style preferences and optional improvements are excluded at every sensitivity. "
        "All evidence requirements and security restrictions remain mandatory."
    )
