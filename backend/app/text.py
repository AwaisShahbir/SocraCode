"""One way to end a line, whatever computer the text comes from."""

from typing import Annotated

from pydantic import AfterValidator


def unix_lines(text: str) -> str:
    """Windows ends a line with two characters. Left as it is, each one could count as a line of its own."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


# Program text or program input that arrives through the API
ProgramText = Annotated[str, AfterValidator(unix_lines)]
