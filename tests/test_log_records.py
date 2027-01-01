"""The records pytest keeps of a test's log hold text only (issue #237,
tests/log_records.py)."""

import gc
import logging
import weakref

import pytest

log = logging.getLogger("cirro.test")


class Dialog:
    """Stands in for a dialog: whatever a caller's frame refers to."""


def fail():
    raise OSError("no network")


def log_as_argument():
    try:
        fail()
    except OSError as error:
        log.warning("%s: legend: %s", "precip-eu", error)


def log_with_traceback():
    try:
        fail()
    except OSError:
        log.exception("legend")


@pytest.mark.parametrize("answer", [log_as_argument, log_with_traceback])
def test_a_logged_error_does_not_hold_its_callers_objects(caplog, answer):
    """As when a failed download answers while the main loop runs in a
    function that closes a dialog."""

    def close():
        dialog = Dialog()
        answer()
        return weakref.ref(dialog)

    dialog = close()
    gc.collect()
    assert caplog.records
    assert dialog() is None


def test_a_record_keeps_its_message_and_traceback(caplog):
    log_as_argument()
    log_with_traceback()
    assert [record.getMessage() for record in caplog.records] == [
        "precip-eu: legend: no network",
        "legend",
    ]
    assert "in fail" in caplog.text and "OSError: no network" in caplog.text
