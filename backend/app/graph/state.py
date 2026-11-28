from typing import TypedDict

from backend.app.schemas import TaskRecord


class WorkforceState(TypedDict, total=False):
    run: dict
    tasks: list[dict]
    outputs: list[dict]
    final_output: str
    error: str


def task_models(values: list[dict]) -> list[TaskRecord]:
    return [TaskRecord.model_validate(value) for value in values]
