"""
Text from users in files that are opened in a spreadsheet program.

A cell that starts with `=`, `+`, `-` or `@` (or a tab or carriage return)
may be run as a formula, e.g. `=HYPERLINK(...)`. Names, remarks and other
text typed by users must not become formulas when an organiser or a hotel
opens the export (OWASP "CSV injection").
"""

from typing import Any

from openpyxl.cell.cell import Cell

#: What makes a spreadsheet program read a cell as a formula.
FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def csv_text(value: Any) -> Any:
    """Make text safe for a CSV cell.

    Text that could be read as a formula gets an apostrophe in front, which
    spreadsheet programs show as text.

    Args:
        value: The cell's value; anything but text is returned unchanged.

    Returns:
        The value, with an apostrophe in front of text that could be a formula.
    """
    if isinstance(value, str) and value.startswith(FORMULA_START):
        return f"'{value}"
    return value


def set_text(cell: Cell, value: str) -> Cell:
    """Write text into a worksheet cell, never as a formula.

    openpyxl turns a string starting with `=` into a formula; the cell is
    made a string cell instead, so the text shows as typed.

    Args:
        cell: The cell.
        value: The text.

    Returns:
        The cell.
    """
    cell.value = value
    if isinstance(value, str):
        cell.data_type = "s"
    return cell
