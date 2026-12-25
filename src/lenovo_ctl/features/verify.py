r"""Pre/post write verification helper for EC register writes."""

from __future__ import annotations

import time
from typing import Callable, TypeVar

from ..exceptions import VerificationError
from ..models import WriteResult

T = TypeVar("T")


def verified_write(
    *,
    label: str,
    read_fn: Callable[[], T],
    write_fn: Callable[[], None],
    predicate: Callable[[T], bool],
    before: T | None = None,
    verify: bool = True,
    retries: int = 10,
    delay_s: float = 0.06,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> WriteResult[T]:
    before_state = read_fn() if before is None else before
    write_fn()

    if not verify:
        after = read_fn()
        return WriteResult(
            before=before_state,
            after=after,
            verified=False,
            attempts=1,
            note="已跳过写后校验 (--no-verify)",
        )

    after = before_state
    for attempt in range(1, retries + 1):
        after = read_fn()
        if predicate(after):
            return WriteResult(before=before_state, after=after, verified=True, attempts=attempt)
        if attempt < retries and delay_s > 0:
            sleep_fn(delay_s)

    raise VerificationError(
        f"{label} 写后校验失败（已重试 {retries} 次）：before={before_state} after={after}",
        before=before_state,
        after=after,
        attempts=retries,
    )
