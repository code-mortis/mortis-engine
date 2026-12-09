"""Trusted reporting scopes shared by discovery and candidate assessment."""

# Runs and hosts without this marker keep the original exclusion of style and optional issues.
REVIEW_SCOPE_POLICY = "review-scope/v1"
EXCLUDED = "Speculation, style preferences and optional improvements are excluded at every sensitivity. "
SCOPE_EXCLUDED = (
    "For an issue that is not a runtime defect, current-source evidence of the problem replaces the trigger and "
    "consequence. Low-severity, style, formatting and maintainability issues are in scope. "
    "Speculation is excluded at every sensitivity. "
)
BROAD_BAR = "Every finding must still establish incorrect behavior."
SCOPE_BROAD_BAR = "Every runtime defect must still establish incorrect behavior."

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


def review_scope(options):
    """True when the run reports low-severity review issues; an unknown saved marker fails closed."""
    value = options.get("_review_scope_policy")
    if value not in {None, REVIEW_SCOPE_POLICY}:
        raise ValueError("The saved review scope policy is unsupported.")
    return value == REVIEW_SCOPE_POLICY


def instructions(options, *, discovery=False, legacy=False):
    # Missing selection identifies a legacy run whose instructions must remain unchanged.
    if "review_sensitivity" not in options:
        return ""
    scoped = review_scope(options) and not legacy
    selected = POLICIES[options["review_sensitivity"]]
    # Scoped runs also report style issues, so the broad bar applies to runtime defects only.
    selected = selected.replace(BROAD_BAR, SCOPE_BROAD_BAR) if scoped else selected
    header = (
        "## Code Mortis review policy\n" + selected + "\n"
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
        + (SCOPE_EXCLUDED if scoped else EXCLUDED)
        + "All evidence requirements and security restrictions remain mandatory."
    )
