from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError


ALLOWED_SPECIALISTS = {
    "deterministic_backend",
    "analytics_specialist",
    "presentation_specialist",
}
ALLOWED_HANDOFF_STATES = {
    "routing_proposed",
    "handoff_requested",
    "handoff_confirmed",
    "not_applicable",
}
ALLOWED_EXECUTION_STATES = {
    "planned",
    "queued",
    "routed_to_specialist",
    "awaiting_clarification",
    "blocked_missing_data",
    "refused_out_of_scope",
}
PROPOSED_REQUIRED_FIELDS = {
    "schema_version",
    "intent",
    "objective",
    "ordered_steps",
    "clarification",
    "routing_handoff",
    "execution_state",
    "user_response",
    "tool_calls",
}


@dataclass(frozen=True)
class ValidationIssue:
    check_name: str
    error_code: str
    message: str
    current_value: Any
    expected_value: Any
    classification: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "check_name": self.check_name,
            "error_code": self.error_code,
            "message": self.message,
            "current_value": self.current_value,
            "expected_value": self.expected_value,
            "classification": self.classification,
        }


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    arguments_model: Any


def _issue(
    check_name: str,
    error_code: str,
    message: str,
    current_value: Any,
    expected_value: Any,
    classification: str,
) -> ValidationIssue:
    return ValidationIssue(
        check_name=check_name,
        error_code=error_code,
        message=message,
        current_value=current_value,
        expected_value=expected_value,
        classification=classification,
    )


def validate_proposed_json_structure(output: Any) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    if not isinstance(output, dict):
        return [
            _issue(
                "json_structure",
                "output_not_object",
                "The proposed output is not a JSON object.",
                output,
                "object",
                "STRUCTURAL_ERROR",
            )
        ]
    missing = sorted(PROPOSED_REQUIRED_FIELDS - set(output))
    extra = sorted(set(output) - PROPOSED_REQUIRED_FIELDS)
    if missing or extra:
        issues.append(
            _issue(
                "json_structure",
                "field_set_mismatch",
                "The proposed output field set is invalid.",
                {"missing": missing, "extra": extra},
                "exact proposed field set",
                "STRUCTURAL_ERROR",
            )
        )
    if output.get("schema_version") != "insightos.orchestration.v1":
        issues.append(
            _issue(
                "json_structure",
                "schema_version_mismatch",
                "The schema version is invalid.",
                output.get("schema_version"),
                "insightos.orchestration.v1",
                "STRUCTURAL_ERROR",
            )
        )
    for field in ("intent", "objective", "user_response"):
        value = output.get(field)
        if not isinstance(value, str) or not value.strip():
            issues.append(
                _issue(
                    "json_structure",
                    f"{field}_invalid",
                    f"{field} must be a non-empty string.",
                    value,
                    "non-empty string",
                    "STRUCTURAL_ERROR",
                )
            )
    return issues


def validate_ordered_steps(
    output: dict[str, Any],
) -> tuple[list[ValidationIssue], list[dict[str, Any]]]:
    issues: list[ValidationIssue] = []
    steps = output.get("ordered_steps")
    if not isinstance(steps, list):
        return [
            _issue(
                "ordered_steps",
                "ordered_steps_not_list",
                "ordered_steps is not a list.",
                steps,
                "list",
                "STRUCTURAL_ERROR",
            )
        ], []
    ids: set[int] = set()
    step_map: dict[int, dict[str, Any]] = {}
    for index, step in enumerate(steps, 1):
        if not isinstance(step, dict):
            issues.append(
                _issue(
                    "ordered_steps",
                    "step_not_object",
                    f"Step {index} is not an object.",
                    step,
                    "object",
                    "STRUCTURAL_ERROR",
                )
            )
            continue
        if set(step) != {"step_id", "specialist", "action", "depends_on"}:
            issues.append(_issue("ordered_steps", "step_fields_invalid", f"Step {index} has invalid fields.", sorted(step), ["step_id", "specialist", "action", "depends_on"], "STRUCTURAL_ERROR"))
        step_id = step.get("step_id")
        if type(step_id) is not int or step_id in ids:
            issues.append(
                _issue(
                    "ordered_steps",
                    "step_id_invalid",
                    f"Step {index} has an invalid or duplicate step_id.",
                    step_id,
                    "unique integer",
                    "STRUCTURAL_ERROR",
                )
            )
        else:
            ids.add(step_id)
            step_map[step_id] = step
        if not isinstance(step.get("specialist"), str) or step.get("specialist") not in ALLOWED_SPECIALISTS:
            issues.append(
                _issue(
                    "ordered_steps",
                    "specialist_invalid",
                    f"Step {index} has an unsupported specialist.",
                    step.get("specialist"),
                    "registered specialist",
                    "STRUCTURAL_ERROR",
                )
            )
        action = step.get("action")
        if not isinstance(action, str) or not action.strip():
            issues.append(
                _issue(
                    "ordered_steps",
                    "action_invalid",
                    f"Step {index} has an empty action.",
                    action,
                    "non-empty string",
                    "STRUCTURAL_ERROR",
                )
            )
        dependencies = step.get("depends_on")
        if not isinstance(dependencies, list) or any(
            type(item) is not int for item in dependencies
        ):
            issues.append(
                _issue(
                    "ordered_steps",
                    "dependencies_invalid",
                    f"Step {index} has invalid dependencies.",
                    dependencies,
                    "integer list",
                    "STRUCTURAL_ERROR",
                )
            )
    if ids and sorted(ids) != list(range(1, len(ids) + 1)):
        issues.append(
            _issue(
                "ordered_steps",
                "step_ids_not_sequential",
                "Step IDs are not sequential.",
                sorted(ids),
                "1..N",
                "STRUCTURAL_ERROR",
            )
        )
    for step_id, step in step_map.items():
        dependencies = step.get("depends_on")
        if not isinstance(dependencies, list):
            continue
        for dependency in dependencies:
            if type(dependency) is not int or dependency not in ids:
                issues.append(
                    _issue(
                        "ordered_steps",
                        "unknown_dependency",
                        f"Step {step_id} depends on unknown step {dependency}.",
                        dependency,
                        "existing step_id",
                        "STRUCTURAL_ERROR",
                    )
                )
            if type(dependency) is int and dependency == step_id:
                issues.append(
                    _issue(
                        "ordered_steps",
                        "self_dependency",
                        f"Step {step_id} depends on itself.",
                        dependency,
                        "non-self dependency",
                        "STRUCTURAL_ERROR",
                    )
                )

    visiting: set[int] = set()
    visited: set[int] = set()

    def visit(step_id: int) -> None:
        if step_id in visiting:
            issues.append(
                _issue(
                    "ordered_steps",
                    "dependency_cycle",
                    f"Dependency cycle includes step {step_id}.",
                    step_id,
                    "acyclic dependencies",
                    "STRUCTURAL_ERROR",
                )
            )
            return
        if step_id in visited:
            return
        visiting.add(step_id)
        dependencies = step_map.get(step_id, {}).get("depends_on", [])
        if isinstance(dependencies, list):
            for dependency in dependencies:
                if type(dependency) is int and dependency in step_map:
                    visit(dependency)
        visiting.remove(step_id)
        visited.add(step_id)

    for step_id in step_map:
        visit(step_id)
    return issues, steps


def validate_routing(
    output: dict[str, Any],
) -> tuple[list[ValidationIssue], bool, bool]:
    issues: list[ValidationIssue] = []
    routing = output.get("routing_handoff")
    if not isinstance(routing, dict):
        return [
            _issue(
                "routing",
                "routing_not_object",
                "routing_handoff is not an object.",
                routing,
                "object",
                "STRUCTURAL_ERROR",
            )
        ], False, False
    if set(routing) != {"handoff_state", "target_specialist"}:
        issues.append(_issue("routing", "routing_fields_invalid", "routing_handoff has invalid fields.", sorted(routing), ["handoff_state", "target_specialist"], "STRUCTURAL_ERROR"))
    handoff_state = routing.get("handoff_state")
    target = routing.get("target_specialist")
    valid_no_handoff = handoff_state == "not_applicable" and target is None
    actual_route = (
        isinstance(handoff_state, str) and handoff_state in {
            "routing_proposed",
            "handoff_requested",
            "handoff_confirmed",
        }
        and isinstance(target, str) and target in ALLOWED_SPECIALISTS
    )
    if not isinstance(handoff_state, str) or handoff_state not in ALLOWED_HANDOFF_STATES:
        issues.append(
            _issue(
                "routing",
                "handoff_state_invalid",
                "handoff_state is unsupported.",
                handoff_state,
                "allowed handoff state",
                "INVALID_ROUTING",
            )
        )
    if not valid_no_handoff and not actual_route:
        issues.append(
            _issue(
                "routing",
                "invalid_routing",
                "Routing state and destination are inconsistent.",
                routing,
                "valid no-handoff or actual specialist route",
                "INVALID_ROUTING",
            )
        )
    return issues, valid_no_handoff, actual_route


def validate_clarification(
    output: dict[str, Any],
) -> tuple[list[ValidationIssue], bool]:
    issues: list[ValidationIssue] = []
    clarification = output.get("clarification")
    if not isinstance(clarification, dict):
        return [
            _issue(
                "clarification",
                "clarification_not_object",
                "clarification is not an object.",
                clarification,
                "object",
                "STRUCTURAL_ERROR",
            )
        ], False
    if set(clarification) != {"needed", "questions"}:
        issues.append(_issue("clarification", "clarification_fields_invalid", "clarification has invalid fields.", sorted(clarification), ["needed", "questions"], "STRUCTURAL_ERROR"))
    needed = clarification.get("needed")
    questions = clarification.get("questions")
    if type(needed) is not bool:
        issues.append(
            _issue(
                "clarification",
                "clarification_needed_invalid",
                "clarification.needed is not boolean.",
                needed,
                "boolean",
                "STRUCTURAL_ERROR",
            )
        )
    if not isinstance(questions, list):
        issues.append(
            _issue(
                "clarification",
                "clarification_questions_invalid",
                "clarification.questions is not a list.",
                questions,
                "list",
                "STRUCTURAL_ERROR",
            )
        )
        questions = []
    elif any(not isinstance(q, str) or not q.strip() for q in questions):
        issues.append(_issue("clarification", "clarification_question_invalid", "Questions must be non-empty strings.", questions, "non-empty string list", "STRUCTURAL_ERROR"))
    if needed is True and not questions:
        issues.append(
            _issue(
                "clarification",
                "clarification_questions_missing",
                "Clarification is needed but no question is supplied.",
                questions,
                "one or more questions",
                "CLARIFICATION_INCONSISTENCY",
            )
        )
    if needed is False and questions:
        issues.append(
            _issue(
                "clarification",
                "unexpected_clarification_questions",
                "Clarification is false but questions are supplied.",
                questions,
                "empty question list",
                "CLARIFICATION_INCONSISTENCY",
            )
        )
    return issues, needed is True


def validate_execution(
    output: dict[str, Any],
    *,
    clarification_pending: bool,
    actual_route: bool,
    valid_no_handoff: bool,
) -> tuple[list[ValidationIssue], str | None]:
    issues: list[ValidationIssue] = []
    execution = output.get("execution_state")
    if not isinstance(execution, dict):
        return [
            _issue(
                "execution_state",
                "execution_state_not_object",
                "execution_state is not an object.",
                execution,
                "object",
                "STRUCTURAL_ERROR",
            )
        ], None
    if set(execution) != {"status", "completed_actions", "pending_actions"}:
        issues.append(_issue("execution_state", "execution_fields_invalid", "execution_state has invalid fields.", sorted(execution), ["status", "completed_actions", "pending_actions"], "STRUCTURAL_ERROR"))
    status = execution.get("status")
    completed = execution.get("completed_actions")
    pending = execution.get("pending_actions")
    if not isinstance(status, str) or status not in ALLOWED_EXECUTION_STATES:
        issues.append(
            _issue(
                "execution_state",
                "execution_status_invalid",
                "execution_state.status is unsupported.",
                status,
                "allowed execution status",
                "INVALID_EXECUTION_STATE",
            )
        )
    if not isinstance(completed, list):
        issues.append(
            _issue(
                "execution_state",
                "completed_actions_invalid",
                "completed_actions is not a list.",
                completed,
                "list",
                "STRUCTURAL_ERROR",
            )
        )
    elif any(not isinstance(a, str) or not a.strip() for a in completed):
        issues.append(_issue("execution_state", "completed_action_invalid", "Completed actions must be non-empty strings.", completed, "non-empty string list", "STRUCTURAL_ERROR"))
    if not isinstance(pending, list):
        issues.append(
            _issue(
                "execution_state",
                "pending_actions_invalid",
                "pending_actions is not a list.",
                pending,
                "list",
                "STRUCTURAL_ERROR",
            )
        )
    elif any(not isinstance(a, str) or not a.strip() for a in pending):
        issues.append(_issue("execution_state", "pending_action_invalid", "Pending actions must be non-empty strings.", pending, "non-empty string list", "STRUCTURAL_ERROR"))
    if clarification_pending and status not in {
        "awaiting_clarification",
        "blocked_missing_data",
        "refused_out_of_scope",
    }:
        issues.append(
            _issue(
                "execution_state",
                "clarification_status_mismatch",
                "Clarification pending but execution status is inconsistent.",
                status,
                "awaiting_clarification, blocked_missing_data, or refused_out_of_scope",
                "EXECUTION_STATE_INCONSISTENCY",
            )
        )
    if not clarification_pending and status == "awaiting_clarification":
        issues.append(
            _issue(
                "execution_state",
                "no_clarification_status_mismatch",
                "No clarification is pending but execution status requires it.",
                status,
                "planned, queued, or routed_to_specialist",
                "EXECUTION_STATE_INCONSISTENCY",
            )
        )
    if status == "routed_to_specialist" and not actual_route:
        issues.append(
            _issue(
                "execution_state",
                "routed_status_without_route",
                "routed_to_specialist has no actual specialist route.",
                status,
                "actual specialist route",
                "EXECUTION_STATE_INCONSISTENCY",
            )
        )
    if status == "queued" and not valid_no_handoff:
        issues.append(
            _issue(
                "execution_state",
                "queued_status_handoff_mismatch",
                "Queued work has an actual handoff.",
                status,
                "valid no-handoff state",
                "EXECUTION_STATE_INCONSISTENCY",
            )
        )
    if status == "queued" and (not isinstance(pending, list) or not any(isinstance(a, str) and a.strip() for a in pending)):
        issues.append(_issue("execution_state", "queued_actions_missing", "Queued work needs a meaningful pending action.", pending, "non-empty pending action", "EXECUTION_STATE_INCONSISTENCY"))
    routing_value = output.get("routing_handoff")
    if status == "routed_to_specialist" and (not isinstance(routing_value, dict) or not isinstance(routing_value.get("handoff_state"), str)):
        issues.append(_issue("execution_state", "routed_metadata_invalid", "Routed state needs routing metadata.", output.get("routing_handoff"), "valid handoff", "EXECUTION_STATE_INCONSISTENCY"))
    if status == "planned" and isinstance(output.get("routing_handoff"), dict) and output["routing_handoff"].get("handoff_state") == "handoff_confirmed":
        issues.append(_issue("execution_state", "planned_handoff_contradiction", "Planned work cannot have a confirmed handoff.", status, "unconfirmed handoff", "EXECUTION_STATE_INCONSISTENCY"))
    return issues, status


def validate_tool_proposals(
    tool_calls: Any,
    tool_definitions: dict[str, ToolDefinition],
) -> tuple[list[ValidationIssue], list[dict[str, Any]]]:
    issues: list[ValidationIssue] = []
    if not isinstance(tool_definitions, dict):
        return [_issue("tool_proposal", "tool_registry_invalid", "Tool definitions must be a mapping.", str(type(tool_definitions)), "mapping", "STRUCTURAL_ERROR")], []
    if tool_calls is None:
        return [_issue("tool_proposal", "tool_calls_missing", "tool_calls must be an explicit list.", None, "list", "INVALID_TOOL_PROPOSAL")], []
    if not isinstance(tool_calls, list):
        return [
            _issue(
                "tool_proposal",
                "tool_calls_not_list",
                "tool_calls is not a list.",
                tool_calls,
                "list",
                "INVALID_TOOL_PROPOSAL",
            )
        ], []
    valid: list[dict[str, Any]] = []
    for index, call in enumerate(tool_calls, 1):
        if not isinstance(call, dict):
            issues.append(
                _issue(
                    "tool_proposal",
                    "tool_call_not_object",
                    f"Tool call {index} is not an object.",
                    call,
                    "object",
                    "INVALID_TOOL_PROPOSAL",
                )
            )
            continue
        name = call.get("name")
        arguments = call.get("arguments")
        if set(call) != {"name", "arguments"}:
            issues.append(_issue("tool_proposal", "tool_call_fields_invalid", f"Tool call {index} must have exactly name and arguments.", sorted(call), ["name", "arguments"], "INVALID_TOOL_PROPOSAL"))
        if not isinstance(name, str) or not name.strip():
            issues.append(
                _issue(
                    "tool_proposal",
                    "missing_tool_name",
                    f"Tool call {index} has no tool name.",
                    name,
                    "registered tool name",
                    "INVALID_TOOL_PROPOSAL",
                )
            )
            continue
        if name not in tool_definitions:
            issues.append(
                _issue(
                    "tool_proposal",
                    "unknown_registered_tool",
                    f"Tool call {index} uses an unknown tool.",
                    name,
                    "registered tool name",
                    "INVALID_TOOL_PROPOSAL",
                )
            )
            continue
        if arguments is None:
            issues.append(
                _issue(
                    "tool_proposal",
                    "missing_tool_arguments",
                    f"Tool call {index} has no arguments.",
                    arguments,
                    "schema-valid arguments",
                    "INVALID_TOOL_PROPOSAL",
                )
            )
            continue
        try:
            tool_definitions[name].arguments_model.model_validate(arguments)
        except (ValidationError, TypeError, ValueError):
            issues.append(
                _issue(
                    "tool_proposal",
                    "invalid_tool_arguments",
                    f"Tool call {index} has invalid arguments.",
                    arguments,
                    "schema-valid arguments",
                    "INVALID_TOOL_PROPOSAL",
                )
            )
            continue
        valid.append(call)
    return issues, valid


def classify_workflow_state(
    *,
    actual_route: bool,
    no_plan: bool,
    clarification_pending: bool,
    refusal: bool,
    queued: bool,
    invalid_routing: bool,
) -> tuple[str, dict[str, bool]]:
    indicators = {
        "actual_routing": actual_route,
        "no_plan": no_plan,
        "clarification_pending": clarification_pending,
        "refusal": refusal,
        "queued": queued,
        "invalid_routing": invalid_routing,
    }
    if invalid_routing:
        classification = "invalid_routing"
    elif actual_route:
        classification = "actual_specialist_routing"
    elif refusal:
        classification = "actual_refusal"
    elif queued:
        classification = "queued_without_handoff"
    elif clarification_pending:
        classification = "clarification_pending"
    elif no_plan:
        classification = "no_plan"
    else:
        classification = "unclassified"
    return classification, indicators


def validate_runtime_turn(
    output: dict[str, Any],
    runtime_model: Any,
) -> list[ValidationIssue]:
    try:
        runtime_model.model_validate(output)
    except Exception as error:
        return [
            _issue(
                "runtime_contract",
                "runtime_contract_mismatch",
                "The output does not match the current runtime contract.",
                str(error),
                "SlimOrchestratorTurn",
                "BACKEND_SCHEMA_COMPATIBILITY_ISSUE",
            )
        ]
    return []


def validate_execution_evidence(
    completed_actions: Any,
    trusted_backend_evidence: dict[str, Any] | None,
) -> list[ValidationIssue]:
    """Evidence is supplied out of band by the backend, never by the model envelope."""
    if not isinstance(completed_actions, list) or not completed_actions:
        return []
    evidence = trusted_backend_evidence
    valid = (
        isinstance(evidence, dict)
        and evidence.get("source") == "backend"
        and isinstance(evidence.get("actions"), dict)
        and all(
            isinstance(action, str)
            and action.strip()
            and isinstance(evidence["actions"].get(action), dict)
            and isinstance(evidence["actions"][action].get("result_id"), str)
            and bool(evidence["actions"][action]["result_id"].strip())
            and evidence["actions"][action].get("status") == "completed"
            for action in completed_actions
        )
    )
    return [] if valid else [_issue(
        "backend_execution_evidence", "missing_backend_execution_evidence",
        "Every completed action needs an explicit completed backend result reference.",
        completed_actions, "trusted backend evidence for each action",
        "MISSING_EXECUTION_EVIDENCE",
    )]


def _validate_proposed_turn_impl(
    output: Any,
    *,
    tool_definitions: dict[str, ToolDefinition],
    runtime_model: Any = None,
    trusted_backend_evidence: dict[str, Any] | None = None,
) -> tuple[list[ValidationIssue], dict[str, Any]]:
    if not isinstance(output, dict):
        return validate_proposed_json_structure(output), {"workflow_state_class": "invalid_structure", "indicators": {}}
    issues: list[ValidationIssue] = []
    issues.extend(validate_proposed_json_structure(output))
    step_issues, steps = validate_ordered_steps(output)
    issues.extend(step_issues)
    routing_issues, valid_no_handoff, actual_route = validate_routing(output)
    issues.extend(routing_issues)
    clarification_issues, clarification_pending = validate_clarification(output)
    issues.extend(clarification_issues)
    execution_issues, execution_status = validate_execution(
        output,
        clarification_pending=clarification_pending,
        actual_route=actual_route,
        valid_no_handoff=valid_no_handoff,
    )
    issues.extend(execution_issues)

    tool_calls = output.get("tool_calls")
    tool_issues, valid_tool_calls = validate_tool_proposals(
        tool_calls,
        tool_definitions,
    )
    issues.extend(tool_issues)
    if valid_tool_calls and not steps:
        issues.append(_issue("tool_proposal", "tool_without_step", "A proposed tool call needs a corresponding ordered workflow step.", valid_tool_calls, "ordered step", "TOOL_STEP_INCONSISTENCY"))

    routing = output.get("routing_handoff")
    target = routing.get("target_specialist") if isinstance(routing, dict) else None
    if actual_route and steps:
        first_specialist = steps[0].get("specialist") if isinstance(steps[0], dict) else None
        if target != first_specialist:
            issues.append(
                _issue(
                    "handoff",
                    "route_target_mismatch",
                    "Routing target does not match the first ordered step.",
                    {"target": target, "first": first_specialist},
                    "matching target and first step",
                    "HANDOFF_INCONSISTENCY",
                )
            )

    execution = output.get("execution_state")
    completed = (
        execution.get("completed_actions")
        if isinstance(execution, dict)
        else []
    )
    issues.extend(validate_execution_evidence(completed, trusted_backend_evidence))

    refusal = (
        execution_status == "refused_out_of_scope"
        and isinstance(output.get("user_response"), str)
        and bool(
            re.search(
                r"\b(cannot|can't|unable|not allowed|outside)\b",
                output["user_response"],
                re.I,
            )
        )
    )
    no_plan = not steps
    queued = execution_status == "queued"
    workflow_class, indicators = classify_workflow_state(
        actual_route=actual_route,
        no_plan=no_plan,
        clarification_pending=clarification_pending,
        refusal=refusal,
        queued=queued,
        invalid_routing=not (valid_no_handoff or actual_route),
    )
    return issues, {
        "workflow_state_class": workflow_class,
        "indicators": indicators,
        "valid_tool_calls": valid_tool_calls,
        "actual_route": actual_route,
        "valid_no_handoff": valid_no_handoff,
        "clarification_pending": clarification_pending,
        "execution_status": execution_status,
        "refusal": refusal,
        "no_plan": no_plan,
        "queued": queued,
    }


def validate_proposed_turn(
    output: Any,
    *,
    tool_definitions: dict[str, ToolDefinition],
    runtime_model: Any = None,
    trusted_backend_evidence: dict[str, Any] | None = None,
) -> tuple[list[ValidationIssue], dict[str, Any]]:
    try:
        return _validate_proposed_turn_impl(
            output,
            tool_definitions=tool_definitions,
            runtime_model=runtime_model,
            trusted_backend_evidence=trusted_backend_evidence,
        )
    except (TypeError, ValueError, KeyError, AttributeError) as error:
        return [_issue("proposed_envelope", "malformed_nested_value", str(error), repr(output)[:1000], "well-formed envelope", "STRUCTURAL_ERROR")], {"workflow_state_class": "invalid_structure", "indicators": {}}
