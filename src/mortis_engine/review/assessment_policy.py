"""Public assessment contract shared by Engine reviews and other workflow hosts.

Hosts such as the Code Mortis app run their own jobs, budgets and persistence, and use this module for
what the model is asked and how its answers are checked. Each saved run records its policy version, so
a resumed or retried assessment keeps the exact instructions it started with.
"""

from . import assessment, engine, planning, policy

LEGACY_ASSESSMENT_POLICY = "mortis-assessment/v1"
ASSESSMENT_POLICY = "mortis-assessment/v2"
SUPPORTED_POLICIES = (LEGACY_ASSESSMENT_POLICY, ASSESSMENT_POLICY)

# v1 is the evidence bar before Engine 0.1.12; v2 confirms likely defects that normal operation can trigger.
_V1_CONFIRM = ("Confirmed requires a concrete current cause, reachable triggering condition, observable consequence, "
               "and verbatim current-source evidence establishing the mismatch. ")
_V2_CONFIRM = ("Confirmed requires a concrete current cause, a triggering condition that normal operation can produce "
               "(concurrent requests or workers, configured settings, supported clients and ordinary inputs), an "
               "observable consequence, and verbatim current-source evidence of the mismatch. Unsynchronized access to "
               "shared mutable state from concurrent requests or workers is a reachable trigger; a specific "
               "interleaving does not need to be demonstrated. Confirm when the supplied source makes the defect "
               "likely and no supplied counterevidence rules it out. ")
# Runs pinned to policy.REVIEW_SCOPE_POLICY confirm verified low-severity review issues as well.
_SCOPE_CONFIRM = ("An issue that is not a runtime defect, including a low-severity style, formatting, naming, "
                  "readability, maintainability, test, documentation or accessibility problem, is confirmed when the "
                  "supplied current source verifies it. ")
_PREFERENCE_REJECT = "Reject speculative future changes, preference-only refactoring and disproven claims."
_SCOPE_REJECT = "Reject speculative future changes and disproven claims."
_V1_MISSING = "Missing necessary context means uncertain. "
_V2_MISSING = ("Missing context that could rebut the defect means uncertain; missing context that only fails to "
               "further confirm a likely defect does not. ")
# Runs with a test-look marker (engine.TEST_LOOK_POLICIES) add this to test-look candidates (engine.TEST_COVERAGE_CATEGORY).
TESTING_INSTRUCTIONS = (
    " This candidate alleges missing or ineffective test coverage, not a runtime defect. The required behavior is a "
    "test that exercises the named new or changed behavior and can fail when it breaks. Confirm when the supplied "
    "source shows that behavior and no supplied test exercises it in that way. Correct behavior of the code under "
    "test is not counterevidence. Reject when a supplied test covers the behavior, when the behavior is not new or "
    "changed by this pull request, or when the project has no tests for comparable behavior; if the test files that "
    "could cover it are not supplied, request them in required_paths or return uncertain."
)
DELETED_FILE_INSTRUCTIONS = (
    " The finding concerns a possible dependency on a deleted or renamed file. "
    "Check reachability, replacement modules, aliases and working fallbacks. A matching "
    "name alone is insufficient. Request original or current evidence if needed."
)

# Stable checks shared with hosts; their behavior is covered by the Engine's assessment tests.
output_schema = assessment.output_schema
validate_response = assessment.validate_response
validate_result = assessment.validate_result
exact_repeat = assessment.exact_repeat


def status_on_recurrence(status):
    """Status of an earlier finding that a later review confirms again.

    A resolved finding reopens; user triage states carry over.
    """
    return "open" if status == "resolved" else status


def check(version):
    if version not in SUPPORTED_POLICIES:
        raise ValueError("The saved assessment policy is unsupported.")
    return version


def base_instructions(version=ASSESSMENT_POLICY):
    text = assessment.INSTRUCTIONS
    if check(version) == ASSESSMENT_POLICY:
        return text
    for new, old in ((_V2_CONFIRM, _V1_CONFIRM), (_V2_MISSING, _V1_MISSING)):
        if text.count(new) != 1:
            raise AssertionError("The assessment instructions no longer contain the v2 evidence bar.")
        text = text.replace(new, old)
    return text


def instructions(options, context, snapshot=None, *, version=ASSESSMENT_POLICY):
    """Return the complete assessment instructions for one candidate and its supplied context."""
    text = base_instructions(version)
    if version == ASSESSMENT_POLICY and policy.review_scope(options):
        text = text.replace(_V2_CONFIRM, _V2_CONFIRM + _SCOPE_CONFIRM).replace(_PREFERENCE_REJECT, _SCOPE_REJECT)
    text += "\n\n" + policy.instructions(options, legacy=version == LEGACY_ASSESSMENT_POLICY)
    attribution = context.get("attribution", {})
    if attribution.get("version") == 1:
        text += "\n\n" + assessment.ATTRIBUTION_INSTRUCTIONS
    if (snapshot or {}).get("affected_triggers"):
        text += DELETED_FILE_INSTRUCTIONS
    if attribution.get("affected_changes"):
        text += assessment.AFFECTED_CHANGE_INSTRUCTIONS
    if options.get("review_mode") == "all":
        text = text.replace("introduced by the change", "present in the supplied snapshot")
    if engine.test_look_policy(options) and (snapshot or {}).get("category") == engine.TEST_COVERAGE_CATEGORY:
        text += TESTING_INSTRUCTIONS
    return text


def refutation(options, result, *, version=ASSESSMENT_POLICY):
    """Return the refutation suffix when a confirmed low-noise assessment needs a second, independent check."""
    if (check(version) == ASSESSMENT_POLICY and options.get("review_sensitivity") == "low_noise"
            and result.get("verdict") == "confirmed"
            and not result.get("required_paths") and not result.get("required_base_paths")):
        return assessment.REFUTE_INSTRUCTIONS
    return None


def review_rule(path, *, full_tree=False, prompt_version=engine.PROMPT_VERSION):
    """Return the built-in review rule that a planner attaches to a unit for the given PR prompt version."""
    if prompt_version not in planning.LEGACY_PROMPT_VERSIONS | {engine.PROMPT_VERSION}:
        raise ValueError("The saved PR prompt version is unsupported")
    return planning.system_rule(path, full_tree=full_tree, legacy=prompt_version in planning.LEGACY_PROMPT_VERSIONS)
