import enum
from typing import Any

from lsprotocol.types import DiagnosticSeverity, DiagnosticTag

from ..enums.SyntaxErrorType import SyntaxErrorType
from ..providers.diagnostics import DiagnosticDefinition


class DiagnosticType(enum.StrEnum):
    @classmethod
    def _missing_(cls, value: Any) -> 'DiagnosticType | None':
        if isinstance(value, SyntaxErrorType):
            return cls["PARSER_" + value.name]
        return None

    # syntax diagnostics
    PARSER_TOO_MANY_CLOSING_BRACKETS =       enum.auto()
    PARSER_BLOCK_MISSING_TYPE =              enum.auto()
    PARSER_BLOCK_NOT_CLOSED =                enum.auto()
    PARSER_UNPARSED_TOKENS =                 enum.auto()

    # block diagnostics
    BLOCK_UNKNOWN_BLOCK =                    enum.auto()

    # ID related diagnostics
    BLOCK_UNEXPECTED_ID =                    enum.auto()
    BLOCK_MISSING_ID =                       enum.auto()
    BLOCK_HAS_ID_IN_PARENT =                 enum.auto()
    BLOCK_ID_CANNOT_CONTAIN_SPACES =         enum.auto()
    BLOCK_INVALID_ID =                       enum.auto()
    BLOCK_FORBIDDEN_ID =                     enum.auto()
    BLOCK_MISSING_REQUIRED_PARAMETER =       enum.auto()

    # parameters diagnostics
    VALUE_UNKNOWN_PARAMETER =                enum.auto()
    VALUE_DEPRECATED_REPLACEMENT_VERSION =   enum.auto()
    VALUE_DEPRECATED_REPLACEMENT =           enum.auto()
    VALUE_DEPRECATED_VERSION =               enum.auto()
    VALUE_DEPRECATED =                       enum.auto()
    VALUE_DUPLICATE =                        enum.auto()
    VALUE_MISSING =                          enum.auto()
    VALUE_FORBIDDEN =                        enum.auto()
    VALUE_INVALID_TYPE =                     enum.auto()
    VALUE_INVALID_OBJECT_FORMAT =            enum.auto()
    VALUE_INVALID_OBJECT_KEY_TYPE =          enum.auto()
    VALUE_INVALID_OBJECT_VALUE_TYPE =        enum.auto()
    VALUE_WRONGLY_FORMATTED_KEY_VALUE_PAIR = enum.auto()
    VALUE_WITH_NEWLINE =                     enum.auto()
    VALUE_INVALID_BLOCK_REFERENCE =          enum.auto()
    VALUE_CANNOT_PROVIDE_MODULE =            enum.auto()
    VALUE_BLOCK_REF_CANNOT_BE_EMPTY =        enum.auto()
    VALUE_UNMATCHED_BLOCK_REF =              enum.auto()
    VALUE_MULTIPLE_BLOCK_REFS =              enum.auto()
    VALUE_UNMATCHED_FILE_REF =               enum.auto()
    VALUE_MULTIPLE_FILE_REFS =               enum.auto()
    VALUE_INVALID_ARRAY_ITEM_TYPE =          enum.auto()
    VALUE_ARRAY_TOO_FEW_ITEMS =              enum.auto()
    VALUE_ARRAY_TOO_MANY_ITEMS =             enum.auto()

    VALUE_VARIANT_HAS_PARAMETER =            enum.auto()

    VALUE_NEED_MISSING_PARAMETER =           enum.auto()
    VALUE_NEED_MISSING_VALUES =              enum.auto()
    VALUE_NEED_INVALID_ID =                  enum.auto()
    VALUE_NEED_FORBIDDEN_PARAMETER =         enum.auto()

    # debug
    DEBUG_MISSING_PARAMETER_DESCRIPTION =    enum.auto()


# syntax diagnostics
DiagnosticDefinition(DiagnosticType.PARSER_TOO_MANY_CLOSING_BRACKETS,
                     DiagnosticSeverity.Error)
DiagnosticDefinition(DiagnosticType.PARSER_BLOCK_MISSING_TYPE,
                     DiagnosticSeverity.Error)
DiagnosticDefinition(DiagnosticType.PARSER_BLOCK_NOT_CLOSED,
                     DiagnosticSeverity.Warning)
DiagnosticDefinition(DiagnosticType.PARSER_UNPARSED_TOKENS,
                     DiagnosticSeverity.Error)

# block diagnostics
DiagnosticDefinition(DiagnosticType.BLOCK_UNKNOWN_BLOCK,
                     DiagnosticSeverity.Error,
                     args={"type": str},
                     tags=[DiagnosticTag.Unnecessary])

# ID related diagnostics
DiagnosticDefinition(DiagnosticType.BLOCK_UNEXPECTED_ID,
                     DiagnosticSeverity.Error,
                     args={"type": str, "id": str},
                     tags=[DiagnosticTag.Unnecessary])
DiagnosticDefinition(DiagnosticType.BLOCK_MISSING_ID,
                     DiagnosticSeverity.Error,
                     args={"type": str})
DiagnosticDefinition(DiagnosticType.BLOCK_HAS_ID_IN_PARENT,
                     DiagnosticSeverity.Error,
                     args={"type": str, "parent_type": str, "invalid_blocks": list},
                     tags=[DiagnosticTag.Unnecessary])
DiagnosticDefinition(DiagnosticType.BLOCK_ID_CANNOT_CONTAIN_SPACES,
                     DiagnosticSeverity.Error,
                     args={"type": str, "id": str})
DiagnosticDefinition(DiagnosticType.BLOCK_INVALID_ID,
                     DiagnosticSeverity.Error,
                     args={"type": str, "id": str, "validIDs": list})
DiagnosticDefinition(DiagnosticType.BLOCK_FORBIDDEN_ID,
                     DiagnosticSeverity.Error,
                     args={"type": str, "id": str, "forbiddenIDs": list})
DiagnosticDefinition(DiagnosticType.BLOCK_MISSING_REQUIRED_PARAMETER,
                     DiagnosticSeverity.Error,
                     args={"type": str, "parameter": str})

# parameter diagnostics
DiagnosticDefinition(DiagnosticType.VALUE_UNKNOWN_PARAMETER,
                     DiagnosticSeverity.Hint,
                     args={"type": str, "key": str},
                     tags=[DiagnosticTag.Unnecessary])
DiagnosticDefinition(DiagnosticType.VALUE_DEPRECATED_REPLACEMENT_VERSION,
                     DiagnosticSeverity.Warning,
                     args={"description": str, "replacement": str, "version": str},
                     tags=[DiagnosticTag.Deprecated])
DiagnosticDefinition(DiagnosticType.VALUE_DEPRECATED_REPLACEMENT,
                     DiagnosticSeverity.Warning,
                     args={"description": str, "replacement": str},
                     tags=[DiagnosticTag.Deprecated])
DiagnosticDefinition(DiagnosticType.VALUE_DEPRECATED_VERSION,
                     DiagnosticSeverity.Warning,
                     args={"description": str, "version": str},
                     tags=[DiagnosticTag.Deprecated])
DiagnosticDefinition(DiagnosticType.VALUE_DEPRECATED,
                     DiagnosticSeverity.Warning,
                     args={"description": str},
                     tags=[DiagnosticTag.Deprecated])
DiagnosticDefinition(DiagnosticType.VALUE_DUPLICATE,
                     DiagnosticSeverity.Warning,
                     args={"type": str, "key": str})
DiagnosticDefinition(DiagnosticType.VALUE_MISSING,
                     DiagnosticSeverity.Warning,
                     args={"type": str, "key": str})
DiagnosticDefinition(DiagnosticType.VALUE_FORBIDDEN,
                     DiagnosticSeverity.Warning,
                     args={"type": str, "key": str, "forbidden_values": list, "accepted_values": list})
DiagnosticDefinition(DiagnosticType.VALUE_INVALID_TYPE,
                     DiagnosticSeverity.Error,
                     args={"key": str, "value": str, "expected_type": str, "actual_type": str})
DiagnosticDefinition(DiagnosticType.VALUE_INVALID_OBJECT_FORMAT,
                     DiagnosticSeverity.Error,
                     args={"type": str, "key": str, "key_value_separator": str})
DiagnosticDefinition(DiagnosticType.VALUE_INVALID_OBJECT_KEY_TYPE,
                     DiagnosticSeverity.Error,
                     args={"obj_key": str, "key": str, "expected_type": str, "actual_type": str})
DiagnosticDefinition(DiagnosticType.VALUE_INVALID_OBJECT_VALUE_TYPE,
                     DiagnosticSeverity.Error,
                     args={"obj_value": str, "key": str, "expected_type": str, "actual_type": str})
DiagnosticDefinition(DiagnosticType.VALUE_WRONGLY_FORMATTED_KEY_VALUE_PAIR,
                     DiagnosticSeverity.Information,
                     args={"type": str, "key": str, "value": str})
DiagnosticDefinition(DiagnosticType.VALUE_WITH_NEWLINE,
                     DiagnosticSeverity.Information,
                     args={"type": str, "key": str, "value": str})
DiagnosticDefinition(DiagnosticType.VALUE_INVALID_BLOCK_REFERENCE,
                     DiagnosticSeverity.Error,
                     args={"value": str})
DiagnosticDefinition(DiagnosticType.VALUE_CANNOT_PROVIDE_MODULE,
                     DiagnosticSeverity.Error,
                     args={"value": str, "module": str})
DiagnosticDefinition(DiagnosticType.VALUE_BLOCK_REF_CANNOT_BE_EMPTY,
                     DiagnosticSeverity.Error,
                     args={"value": str})
DiagnosticDefinition(DiagnosticType.VALUE_UNMATCHED_BLOCK_REF,
                     DiagnosticSeverity.Error,
                     args={"value": str, "parameter": str, "expected_block": str},
                     needs_init=True)
DiagnosticDefinition(DiagnosticType.VALUE_MULTIPLE_BLOCK_REFS,
                     DiagnosticSeverity.Error,
                     args={"value": str, "parameter": str, "expected_block": str},
                     needs_init=True)
DiagnosticDefinition(DiagnosticType.VALUE_UNMATCHED_FILE_REF,
                     DiagnosticSeverity.Warning,
                     args={"value": str, "parameter": str, "expected_file": str},
                     needs_init=True)
DiagnosticDefinition(DiagnosticType.VALUE_MULTIPLE_FILE_REFS,
                     DiagnosticSeverity.Warning,
                     args={"value": str, "parameter": str, "expected_file": str},
                     needs_init=True)
DiagnosticDefinition(DiagnosticType.VALUE_INVALID_ARRAY_ITEM_TYPE,
                     DiagnosticSeverity.Error,
                     args={"value": str, "expected_type": str, "actual_type": str})
DiagnosticDefinition(DiagnosticType.VALUE_ARRAY_TOO_FEW_ITEMS,
                     DiagnosticSeverity.Error,
                     args={"expected_min": int, "actual": int})
DiagnosticDefinition(DiagnosticType.VALUE_ARRAY_TOO_MANY_ITEMS,
                     DiagnosticSeverity.Error,
                     args={"expected_max": int, "actual": int})

DiagnosticDefinition(DiagnosticType.VALUE_VARIANT_HAS_PARAMETER,
                     DiagnosticSeverity.Information,
                     args={"block": str, "value": str, "parameter": str, "variants": list},
                     tags=[DiagnosticTag.Unnecessary])

DiagnosticDefinition(DiagnosticType.VALUE_NEED_MISSING_PARAMETER,
                     DiagnosticSeverity.Error,
                     args={"parameter": str, "expected_parameter": str})
DiagnosticDefinition(DiagnosticType.VALUE_NEED_MISSING_VALUES,
                     DiagnosticSeverity.Error,
                     args={"parameter": str, "expected_parameter": str, "values": list, "values_found": list})
DiagnosticDefinition(DiagnosticType.VALUE_NEED_INVALID_ID,
                     DiagnosticSeverity.Error,
                     args={"parameter": str, "expected_parameter": str, "ids": list})
DiagnosticDefinition(DiagnosticType.VALUE_NEED_FORBIDDEN_PARAMETER,
                     DiagnosticSeverity.Error,
                     args={"parameter": str, "forbidden_parameter": str})


DiagnosticDefinition(DiagnosticType.DEBUG_MISSING_PARAMETER_DESCRIPTION,
                     DiagnosticSeverity.Information,
                     args={"type": str, "key": str},
                     is_debug=True)


# ensure that all diagnostic types have a corresponding definition
for diagnostic_type in DiagnosticType:
    assert diagnostic_type in DiagnosticDefinition.by_type, f"Missing definition for diagnostic type: {diagnostic_type}"




