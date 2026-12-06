"""Combine ranked lists into one."""

from collections import defaultdict
from collections.abc import Hashable, Sequence


def reciprocal_rank_fusion[T: Hashable](
    rankings: Sequence[Sequence[T]], *, k: int = 60
) -> list[tuple[T, float]]:
    """Merge ranked lists by reciprocal rank fusion.

    An entry scores ``1 / (k + rank)`` in each list that holds it, with ranks
    counted from 1, and the scores are added. An entry near the top of several
    lists beats one that tops a single list.

    Args:
        rankings: Lists of ids, each ordered best first. An id appears at
            most once in a list.
        k: Dampens how much the very top ranks count. 60 is the usual value.

    Returns:
        Every id with its fused score, best first. Ids with equal scores keep
        the order in which they were first seen.
    """
    scores: defaultdict[T, float] = defaultdict(float)
    for ranking in rankings:
        for rank, entry in enumerate(ranking, start=1):
            scores[entry] += 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda pair: pair[1], reverse=True)
