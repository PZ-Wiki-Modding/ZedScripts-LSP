import enum
import string

class TokenType(enum.Enum):
    TEXT = enum.auto()
    WHITESPACE = enum.auto()
    NEWLINE = enum.auto()
    ELEMENT_DELIMITER = enum.auto()
    PUNCTUATOR = enum.auto()
    COMMENT = enum.auto()


ELEMENTS_DELIMITERS: set[str] = {"{", "}", ","}
PUNCTUATORS: set[str] = {"=", ":", ";", "."}



WHITESPACE_NO_NEWLINE = string.whitespace.replace("\n", "")
"""Whitespace characters without a newline"""
