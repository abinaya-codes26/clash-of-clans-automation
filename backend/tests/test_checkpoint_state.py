import pytest

from app.errors.checkpoint_errors import CheckpointTransitionError
from app.schemas.checkpoint import CheckpointStatus
from app.services.checkpoint_state import transition_checkpoint


@pytest.mark.parametrize("current_status,target_status", [
    (CheckpointStatus.PENDING, CheckpointStatus.IN_PROGRESS),
    (CheckpointStatus.PENDING, CheckpointStatus.SKIPPED),
    (CheckpointStatus.PENDING, CheckpointStatus.FAILED),
    (CheckpointStatus.IN_PROGRESS, CheckpointStatus.AWAITING_CONFIRMATION),
    (CheckpointStatus.IN_PROGRESS, CheckpointStatus.COMPLETED),
    (CheckpointStatus.IN_PROGRESS, CheckpointStatus.FAILED),
    (CheckpointStatus.IN_PROGRESS, CheckpointStatus.SKIPPED),
    (CheckpointStatus.AWAITING_CONFIRMATION, CheckpointStatus.COMPLETED),
    (CheckpointStatus.AWAITING_CONFIRMATION, CheckpointStatus.FAILED),
    (CheckpointStatus.AWAITING_CONFIRMATION, CheckpointStatus.IN_PROGRESS),
])
def test_every_legal_checkpoint_transition(current_status, target_status):
    result = transition_checkpoint(current_status, target_status)

    assert result.status == target_status
    assert result.changed is True


@pytest.mark.parametrize("status", list(CheckpointStatus))
def test_same_checkpoint_status_is_not_a_transition(status):
    result = transition_checkpoint(status, status)

    assert result.status == status
    assert result.changed is False


@pytest.mark.parametrize("terminal_status,target_status", [
    (terminal_status, target_status)
    for terminal_status in (
        CheckpointStatus.COMPLETED,
        CheckpointStatus.FAILED,
        CheckpointStatus.SKIPPED,
    )
    for target_status in CheckpointStatus
    if terminal_status != target_status
])
def test_terminal_checkpoint_states_reject_transitions(terminal_status, target_status):
    with pytest.raises(CheckpointTransitionError) as captured:
        transition_checkpoint(terminal_status, target_status)

    assert captured.value.detail.code == "TERMINAL_CHECKPOINT_STATE"
    assert captured.value.detail.field == "status"
    assert terminal_status.value in captured.value.detail.message


@pytest.mark.parametrize("current_status,target_status", [
    (CheckpointStatus.PENDING, CheckpointStatus.COMPLETED),
    (CheckpointStatus.PENDING, CheckpointStatus.AWAITING_CONFIRMATION),
    (CheckpointStatus.IN_PROGRESS, CheckpointStatus.PENDING),
    (CheckpointStatus.AWAITING_CONFIRMATION, CheckpointStatus.PENDING),
    (CheckpointStatus.AWAITING_CONFIRMATION, CheckpointStatus.SKIPPED),
])
def test_invalid_checkpoint_transitions(current_status, target_status):
    with pytest.raises(CheckpointTransitionError) as captured:
        transition_checkpoint(current_status, target_status)

    assert captured.value.detail.code == "INVALID_CHECKPOINT_TRANSITION"
    assert captured.value.detail.field == "status"
    assert current_status.value in captured.value.detail.message
    assert target_status.value in captured.value.detail.message


def test_structured_terminal_error_details():
    with pytest.raises(CheckpointTransitionError) as captured:
        transition_checkpoint(CheckpointStatus.COMPLETED, CheckpointStatus.FAILED)

    assert captured.value.detail.code == "TERMINAL_CHECKPOINT_STATE"
    assert captured.value.detail.field == "status"
    assert captured.value.detail.message
