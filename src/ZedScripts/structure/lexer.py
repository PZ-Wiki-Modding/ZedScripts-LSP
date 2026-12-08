from __future__ import annotations

import logging
import enum
import string
from typing import Any
from collections import UserList
# from warnings import deprecated

from lsprotocol import types

from . import ELEMENTS_DELIMITERS, PUNCTUATORS, TokenType


class TextPosition:
    """
    Position in a text file.
    Positions are zero indexed - in most cases you will want to convert to one-index when displaying to the user.
    """

    def __init__(self, line: int, offset: int) -> None:
        self.line: int = line
        self.offset: int = offset

    def __hash__(self) -> int:
        return hash((self.line, self.offset))

    @staticmethod
    def from_index(text: str, i: int, offset: TextPosition | None = None) -> TextPosition:
        """
        Returns the TextPosition of a character in a string by its index.
        :param text: The string containing the character.
        :param i: Index of the character.
        :param offset: If specified, the result will be offset as though the start was at this position.
        :return: Position of the character relative to the start of the string.
        """
        if offset is None:
            offset = TextPosition(0, 0)
        lines: int = text.count("\n", 0, i)
        if lines == 0:
            return TextPosition(offset.line, offset.offset + i)
        else:
            return TextPosition(offset.line + lines, i - text.rfind("\n", 0, i) - 1)

    def to_index(self, string: str) -> int:
        newline: int = -1
        for _ in range(self.line):
            newline = string.index("\n", newline + 1)
        return newline + self.offset + 1

    def relative_to(self, other: TextPosition) -> TextPosition:
        """
        Returns a new TextPosition that represents the same position as this one, relative to ``other``.
        :param other:
        :return:
        """
        assert self.line > other.line or (self.line == other.line and self.offset >= other.offset)
        line = self.line - other.line
        offset = self.offset
        if line == 0:
            offset -= other.offset
        return TextPosition(line, offset)

    def __gt__(self, other: Any) -> bool:
        if not isinstance(other, TextPosition):
            return NotImplemented
        return self.line > other.line or self.line == other.line and self.offset > other.offset

    def __ge__(self, other: Any) -> bool:
        if not isinstance(other, TextPosition):
            return NotImplemented
        return self.line > other.line or self.line == other.line and self.offset >= other.offset

    def __lt__(self, other: Any) -> bool:
        if not isinstance(other, TextPosition):
            return NotImplemented
        return other > self

    def __le__(self, other: Any) -> bool:
        if not isinstance(other, TextPosition):
            return NotImplemented
        return other >= self

    def __eq__(self, other: Any) -> bool:
        if not isinstance(other, TextPosition):
            return False
        return self.line == other.line and self.offset == other.offset

    def __repr__(self) -> str:
        return f"<{str(self.line)}:{str(self.offset)}>"

    def to_lsp(self) -> types.Position:
        return types.Position(line=self.line, character=self.offset)


class TextRange:
    """
    Range of characters in a text file.

    Range positions should be thought of as between characters:
    A range starting at ``0:0`` and ending at ``0:5`` contains the characters ``0:0`` - ``0:4``.
    """

    def __init__(self, start: TextPosition, end: TextPosition) -> None:
        self.start: TextPosition = start
        self.end: TextPosition = end

    def __repr__(self) -> str:
        return f"<{repr(self.start)}-{repr(self.end)}>"

    def __hash__(self) -> int:
        return hash((self.start, self.end))

    def __eq__(self, other: Any) -> bool:
        """When comparing with another TextRange, check for equality. If comparing with a 
        TextPosition, check if the position is within the start and end range."""
        if isinstance(other, TextRange):
            return self.start == other.start and self.end == other.end
        elif isinstance(other, TextPosition):
            return self.start <= other and self.end >= other
        return False

    def __lt__(self, other: Any) -> bool:
        if isinstance(other, TextRange):
            return (self.start, self.end) < (other.start, other.end)
        elif isinstance(other, TextPosition):
            return (self.start, self.end) < (other, other)
        return NotImplemented

    def __le__(self, other: Any) -> bool:
        if isinstance(other, TextRange):
            return (self.start, self.end) <= (other.start, other.end)
        elif isinstance(other, TextPosition):
            return (self.start, self.end) <= (other, other)
        return NotImplemented

    def __gt__(self, other: Any) -> bool:
        if isinstance(other, TextRange):
            return (self.start, self.end) > (other.start, other.end)
        elif isinstance(other, TextPosition):
            return (self.start, self.end) > (other, other)
        return NotImplemented

    def __ge__(self, other: Any) -> bool:
        if isinstance(other, TextRange):
            return (self.start, self.end) >= (other.start, other.end)
        elif isinstance(other, TextPosition):
            return (self.start, self.end) >= (other, other)
        return NotImplemented

    def to_lsp(self) -> types.Range:
        return types.Range(start=self.start.to_lsp(), end=self.end.to_lsp())


def chars_in_range(text: str, range: TextRange) -> str:
    """
    Returns a substring of ``text`` containing all characters in the range described by ``range``.

    If ``range`` is not contained within ``text``, an empty string is returned.
    In general, this function is only intended to be used with ranges originally generated from ``text``.
    :param text: The text document.
    :param range: The range of characters to extract.
    :return: Substring of ``text`` described by ``range``.
    """
    lines = text.split('\n')
    if range.end.line >= len(lines):
        return ""

    line_delta = range.end.line - range.start.line

    if line_delta == 0:
        return lines[range.start.line][range.start.offset:range.end.offset]

    result: str = lines[range.start.line][range.start.offset:] + "\n"
    if line_delta > 1:
        result += str.join("\n", lines[range.start.line + 1:range.end.line]) + "\n"
    result += lines[range.end.line][:range.end.offset]
    return result


class Token:
    def __init__(
            self, type: TokenType, pos: TextPosition, end: TextPosition,
            text: str
    ) -> None:
        self.type: TokenType = type
        self.pos: TextPosition = pos
        """Start position of the token."""
        self.end: TextPosition = end
        """End position of the token."""
        self.text = text

    def __repr__(self) -> str:
        return f"Token(type={self.type}, text={self.text!r}, pos={self.pos}, end={self.end})"

    def pos_of(self, i: int) -> TextPosition:
        """
        Returns the TextPosition of the character at index i in the string.
        :param i: Index of the character.
        :return: Position of the character.
        """
        return TextPosition.from_index(self.text, i, self.pos)

    # @deprecated("Use end property instead.")
    def end_pos(self) -> TextPosition:
        """
        Calculates the end position of the token.
        The end position of a token is the same as the start position of the next token.
        :return:
        """
        return self.end

    def __str__(self) -> str:
        return self.text

    def __eq__(self, value: object) -> bool:
        if not isinstance(value, Token):
            return NotImplemented
        return (
            self.type == value.type and
            self.pos == value.pos and
            self.end == value.end and
            self.text == value.text
        )


class TokenCollection(UserList[Token]):
    def at(self, pos: TextPosition) -> Token | None:
        for token in self.data:
            if token.end > pos:
                if token.pos < pos:
                    raise RuntimeError("pos is not contained within the collection")
                return token
        raise RuntimeError("pos is not contained within the collection")

    def pos_of(self, i: int) -> TextPosition:
        """
        Returns the TextPosition of the character at index ``i`` in the total string of the collection.
        :param i: Character index.
        :return: Position of the character.
        """
        # FIXME: this is a naive implementation, as it assumes there are no gaps between tokens
        #  it is valid for a gap to exist when comments are involved
        total_length: int = 0

        if len(str(self)) == i:
            return self.data[-1].end

        token: Token | None = None
        for token in self.data:
            token_length = len(str(token))
            if total_length + token_length > i:
                break
            total_length += token_length
        assert token is not None

        return token.pos_of(i - total_length)

    def to_range(self) -> TextRange:
        if not self.data:
            return TextRange(TextPosition(0, 0), TextPosition(0, 0))
        return TextRange(self.data[0].pos, self.data[-1].end)

    def strip(self) -> TokenCollection:
        # early return
        end = len(self.data)
        if end == 0:
            return TokenCollection(self.data)

        start: int = 0
        while start < len(self.data):
            if self.data[start].type is not TokenType.WHITESPACE:
                break
            start += 1

        while end >= start:
            if self.data[end - 1].type is not TokenType.WHITESPACE:
                break
            end -= 1

        return TokenCollection(self.data[start:end])

    def __str__(self) -> str:
        return str.join("", [token.text for token in self.data])

    def __repr__(self) -> str:
        return f"TokenCollection({" ".join([token.text for token in self.data])})"

    def split(self, separator: str = ".") -> list['TokenCollection']:
        if not separator in PUNCTUATORS and not separator.isspace():
            logging.warning(f"Separator '{separator}' is not a recognized punctuator or whitespace.")
            return [self]

        result: list['TokenCollection'] = []

        current_tokens: list[Token] = []
        for token in self.data:
            if token.text == separator:
                if current_tokens:
                    result.append(TokenCollection(current_tokens))
                    current_tokens = []
            else:
                current_tokens.append(token)
        if current_tokens:
            result.append(TokenCollection(current_tokens))

        return result


# TODO: this class is kinda redundant after all
class TokenBuilder:
    def __init__(self, pos: TextPosition, type: TokenType) -> None:
        self.type: TokenType = type
        self.pos: TextPosition = pos
        self.text: str = ""

    def add(self, char: str) -> None:
        self.text += char

    def build(self, end: TextPosition) -> Token:
        return Token(self.type, self.pos, end, self.text)


class Lexer:
    def __init__(self, text: str, is_newline_comma_block: bool = False) -> None:
        self.text: str = text
        self.is_newline_comma_block: bool = is_newline_comma_block
        self.tokens = TokenCollection()
        self.pos: int = -1
        self.line: int = 0
        self.offset: int = 0

    def has_next(self, num_characters: int = 1) -> bool:
        return self.pos + num_characters < len(self.text)

    def next(self) -> str:
        assert self.has_next()
        self.pos += 1
        char: str = self.text[self.pos]
        if char == "\n":
            self.offset = 0
            self.line += 1
        else:
            self.offset += 1
        return char

    def peek(self, num_characters: int = 1) -> str:
        """
        Peek ahead in the text by the specified number of characters without advancing the current position.
        `num_characters = 0` would be the current character.

        Args:
            num_characters (int, optional): The number of characters to peek ahead. Defaults to 1.

        Returns:
            str: The character at the specified lookahead position.
        """
        assert self.pos + num_characters < len(self.text), f"Peek position out of range (pos: {self.pos}, num_characters: {num_characters}, len: {len(self.text)})"
        return self.text[self.pos + num_characters]

    def start_token(self, type: TokenType) -> TokenBuilder:
        return TokenBuilder(TextPosition(self.line, self.offset), type)

    def tokenize_comment(self) -> None:
        assert self.check_comment()

        token = self.start_token(TokenType.COMMENT)
        # we already know the first two characters are comment indicators
        token.add(self.next())
        token.add(self.next())

        while self.has_next():
            char = self.next()
            token.add(char)
            if char == "*" and self.peek(1) == "/":
                token.add(self.next())
                break

        self.tokens.append(
            token.build(
                TextPosition(self.line, self.offset)
            )
        )

    def check_comment(self) -> bool:
        """True if the current position in the text indicates the start of a comment."""
        return (self.peek(1) == "/"
            and self.has_next(2)
            and self.peek(2) == "*")

    def tokenize_punctuator(self) -> None:
        token = self.start_token(TokenType.PUNCTUATOR)
        token.add(self.next())
        self.tokens.append(
            token.build(
                TextPosition(self.line, self.offset)
            )
        )

    def tokenize_text(self) -> None:
        token = self.start_token(TokenType.TEXT)

        is_newline_comma_block = self.is_newline_comma_block
        while self.has_next():
            char = self.peek()
            if (self.check_comment() 
                or char in ELEMENTS_DELIMITERS and not is_newline_comma_block
                or char in string.whitespace
                or char in PUNCTUATORS):
                break
            token.add(self.next())

        self.tokens.append(
            token.build(
                TextPosition(self.line, self.offset)
            )
        )

    def tokenize_whitespace(self) -> None:
        token = self.start_token(TokenType.WHITESPACE)

        while self.has_next():
            char = self.peek()
            if char not in string.whitespace:
                break
            token.add(self.next())

        self.tokens.append(
            token.build(
                TextPosition(self.line, self.offset)
            )
        )

    def tokenize(self) -> TokenCollection:
        self.tokens.clear()
        is_newline_comma_block = self.is_newline_comma_block
        while self.has_next():
            char = self.peek()
            if self.check_comment():
                self.tokenize_comment()
                continue
            elif char in PUNCTUATORS:
                self.tokenize_punctuator()
                continue
            if (not is_newline_comma_block and char in ELEMENTS_DELIMITERS 
                 or is_newline_comma_block and char == "\n"):
                token = self.start_token(TokenType.ELEMENT_DELIMITER)
                token.add(self.next())
                self.tokens.append(
                    token.build(
                        TextPosition(self.line, self.offset)
                    )
                )
                continue
            elif char in string.whitespace:
                self.tokenize_whitespace()
                continue
            self.tokenize_text()

        return TokenCollection(self.tokens)

    @classmethod
    def get_lexical_tokens(cls, raw: str, is_newline_comma_block: bool = False) -> TokenCollection:
        lexer = cls(raw, is_newline_comma_block)
        return lexer.tokenize()


if __name__ == "__main__":
    from pathlib import Path
    workspace = Path(__file__).parent.parent.parent.parent
    file = workspace / "tests" / "scripts" / "food.txt"
    raw = file.read_text()
    tokens = Lexer.get_lexical_tokens(raw)
    for token in tokens:
        print(str(token.type).ljust(25) + f'"{repr(str(token))}"' + f' ({token.pos}-{token.end})')

    print()

    tokens = Lexer.get_lexical_tokens("Parameter = Base.Item")
    splitted_tokens = tokens.split()
    for i, split in enumerate(splitted_tokens):
        print(f"Split {i}:")
        for token in split:
            print(str(token.type).ljust(25) + f'"{repr(str(token))}"' + f' ({token.pos}-{token.end})')
