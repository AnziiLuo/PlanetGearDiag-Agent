from __future__ import annotations

from parameterization.parameter_validator import ParameterValidator
from schemas.parameter_schema import ParameterValidationIssue


class ParameterPolicy:
    """Aggregate parameter validation issues into go/no-go signal."""

    def __init__(self, validator: ParameterValidator | None = None) -> None:
        self.validator = validator or ParameterValidator()

    def review(
        self,
        skill_name: str,
        parameters: dict[str, object],
        context: dict[str, object],
    ) -> tuple[bool, list[ParameterValidationIssue]]:
        issues = self.validator.validate(skill_name, parameters, context)
        passed = not any(issue.severity == "high" for issue in issues)
        return passed, issues

    @staticmethod
    def requires_human(issues: list[ParameterValidationIssue]) -> bool:
        return any(
            issue.severity == "medium" and "ambiguous" in issue.message.lower()
            for issue in issues
        )
