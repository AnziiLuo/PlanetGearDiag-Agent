from __future__ import annotations


def enforce_step_budget(current_step_index: int, max_steps: int) -> None:
    if current_step_index >= max_steps:
        raise ValueError("max_steps reached")
