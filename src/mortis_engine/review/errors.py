class ReviewStopped(ValueError):
    """The review was cancelled or exceeded its deadline."""


class Cancelled(Exception):
    """A host stopped the work. A host raises it from its `stopped` callback or from its session.

    It is not a `ValueError`, so no workflow records it as a failed unit: it always reaches the caller.
    """
