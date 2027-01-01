"""Log records that hold text only, for the tests (issue #237)."""

import logging


def keep_text_only():
    """From now on a log record holds its finished message and traceback as
    text, not the objects they are made of. pytest keeps the records until
    a test ends; an error among them refers to the frames it was raised
    under, and where that is the main loop, also to those of the test that
    runs it, with the closed dialog or window whose end the test awaits."""
    make = logging.getLogRecordFactory()
    formatter = logging.Formatter()

    def text_only(*args, **kwargs):
        record = make(*args, **kwargs)
        record.msg, record.args = record.getMessage(), ()
        if record.exc_info:
            record.exc_text = formatter.formatException(record.exc_info)
            record.exc_info = None
        return record

    logging.setLogRecordFactory(text_only)
