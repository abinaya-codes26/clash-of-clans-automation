import pytest

from app.errors.execution_errors import ExecutionTransitionError
from app.schemas.execution import ExecutionStatus
from app.services.execution_state import transition_execution


@pytest.mark.parametrize("current_status,target_status", [
    (ExecutionStatus.CREATED, ExecutionStatus.RUNNING),
    (ExecutionStatus.CREATED, ExecutionStatus.PAUSED),
    (ExecutionStatus.CREATED, ExecutionStatus.FAILED),
    (ExecutionStatus.CREATED, ExecutionStatus.CANCELLED),
    (ExecutionStatus.RUNNING, ExecutionStatus.AWAITING_CONFIRMATION),
    (ExecutionStatus.RUNNING, ExecutionStatus.PAUSED),
    (ExecutionStatus.RUNNING, ExecutionStatus.RECOVERY_REQUIRED),
    (ExecutionStatus.RUNNING, ExecutionStatus.COMPLETED),
    (ExecutionStatus.RUNNING, ExecutionStatus.FAILED),
    (ExecutionStatus.RUNNING, ExecutionStatus.CANCELLED),
    (ExecutionStatus.AWAITING_CONFIRMATION, ExecutionStatus.RUNNING),
    (ExecutionStatus.AWAITING_CONFIRMATION, ExecutionStatus.PAUSED),
    (ExecutionStatus.AWAITING_CONFIRMATION, ExecutionStatus.RECOVERY_REQUIRED),
    (ExecutionStatus.AWAITING_CONFIRMATION, ExecutionStatus.FAILED),
    (ExecutionStatus.AWAITING_CONFIRMATION, ExecutionStatus.CANCELLED),
    (ExecutionStatus.PAUSED, ExecutionStatus.RUNNING),
    (ExecutionStatus.PAUSED, ExecutionStatus.RECOVERY_REQUIRED),
    (ExecutionStatus.PAUSED, ExecutionStatus.FAILED),
    (ExecutionStatus.PAUSED, ExecutionStatus.CANCELLED),
    (ExecutionStatus.RECOVERY_REQUIRED, ExecutionStatus.RUNNING),
    (ExecutionStatus.RECOVERY_REQUIRED, ExecutionStatus.PAUSED),
    (ExecutionStatus.RECOVERY_REQUIRED, ExecutionStatus.FAILED),
    (ExecutionStatus.RECOVERY_REQUIRED, ExecutionStatus.CANCELLED),
])
def test_every_legal_transition(current_status, target_status):
    result = transition_execution(current_status, target_status)

    assert result.status == target_status
    assert result.changed is True


@pytest.mark.parametrize("status", list(ExecutionStatus))
def test_same_status_is_not_a_new_transition(status):
    result = transition_execution(status, status)

    assert result.status == status
    assert result.changed is False


@pytest.mark.parametrize("terminal_status", [
    ExecutionStatus.COMPLETED,
    ExecutionStatus.FAILED,
    ExecutionStatus.CANCELLED,
])
@pytest.mark.parametrize("target_status", [
    ExecutionStatus.CREATED,
    ExecutionStatus.RUNNING,
    ExecutionStatus.PAUSED,
    ExecutionStatus.RECOVERY_REQUIRED,
])
def test_terminal_states_reject_transitions(terminal_status, target_status):
    with pytest.raises(ExecutionTransitionError) as captured:
        transition_execution(terminal_status, target_status)

    assert captured.value.detail.code == "TERMINAL_EXECUTION_STATE"
    assert captured.value.detail.field == "status"
    assert terminal_status.value in captured.value.detail.message


@pytest.mark.parametrize("current_status,target_status", [
    (ExecutionStatus.CREATED, ExecutionStatus.COMPLETED),
    (ExecutionStatus.CREATED, ExecutionStatus.AWAITING_CONFIRMATION),
    (ExecutionStatus.RUNNING, ExecutionStatus.CREATED),
    (ExecutionStatus.AWAITING_CONFIRMATION, ExecutionStatus.COMPLETED),
    (ExecutionStatus.PAUSED, ExecutionStatus.COMPLETED),
    (ExecutionStatus.RECOVERY_REQUIRED, ExecutionStatus.COMPLETED),
])
def test_invalid_non_terminal_transitions(current_status, target_status):
    with pytest.raises(ExecutionTransitionError) as captured:
        transition_execution(current_status, target_status)

    assert captured.value.detail.code == "INVALID_EXECUTION_TRANSITION"
    assert captured.value.detail.field == "status"
    assert current_status.value in captured.value.detail.message
    assert target_status.value in captured.value.detail.message
