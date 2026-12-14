"""Policies of a new review run, shared by Engine reviews and by hosts that plan their own runs.

A host such as the Code Mortis app saves these options with the run and passes them back when the run
resumes or an assessment is retried. A new run then adopts each new Engine policy with the upgrade, and
a saved run keeps the policies it started with. This module has no I/O.
"""

from . import (
    assessment,
    assessment_policy,
    engine,
    planning,
    policy,
    settings,
    source_lines,
    verification,
    workflows,
)
from .context_package import POLICY as CONTEXT_PACKAGE_POLICY


def new_run(*, review_sensitivity="balanced", second_pass=None, compares=False, context_package=None,
            test_look=None):
    """Return the policy markers and the resolved second pass, context package and test look of a new run.

    `second_pass`, `context_package` and `test_look` are the configured values, or None for the Engine default.
    `compares` is true when the review reuses coverage from an earlier review (incremental or unchanged-tree).
    """
    # Hosts call this directly, so reject values outside the repository settings.
    settings.RepoSettings.model_validate({"review_sensitivity": review_sensitivity, "second_pass": second_pass,
                                         "context_package": context_package, "test_look": test_look}, strict=True)
    return {
        "_evidence_policy": planning.EVIDENCE_POLICY,
        "_test_target_policy": planning.TEST_TARGET_POLICY,
        "_source_line_policy": source_lines.POLICY,
        "_assessment_task_key_policy": workflows.ASSESSMENT_TASK_KEY_POLICY,
        "_discovery_result_policy": engine.DISCOVERY_RESULT_POLICY,
        "_validation_recovery_policy": engine.VALIDATION_RECOVERY_POLICY,
        # Low noise excludes minor consequences, so its new runs keep the original scope.
        "_review_scope_policy": None if review_sensitivity == "low_noise" else policy.REVIEW_SCOPE_POLICY,
        "_assessment_history_policy": assessment.HISTORY_CONTEXT_POLICY,
        "_assessment_order_policy": workflows.ASSESSMENT_ORDER_POLICY,
        "_finding_merge_policy": workflows.FINDING_MERGE_POLICY,
        "_final_repair_policy": engine.FINAL_REPAIR_POLICY,
        "_prompt_version": engine.PROMPT_VERSION,
        "_assessment_policy": assessment_policy.ASSESSMENT_POLICY,
        "_affected_caller_policy": planning.AFFECTED_CALLER_POLICY,
        "_assessment_attribution": assessment.ATTRIBUTION_VERSION,
        "_verification_language_policy": verification.LANGUAGE_POLICY,
        "_context_package_policy": CONTEXT_PACKAGE_POLICY,
        "_test_look_policy": engine.TEST_LOOK_POLICY,
        # A comparison review needs the first pass only.
        "second_pass": (False if compares else "parallel") if second_pass is None else second_pass,
        # The package changes only discovery requests, so a comparison review keeps it.
        "context_package": True if context_package is None else context_package,
        # Like the second pass, a comparison review has no test look by default.
        "test_look": not compares if test_look is None else test_look,
    }
