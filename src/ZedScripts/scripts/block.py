import logging
from typing import TYPE_CHECKING, Iterable, Iterator, TypeVar, Generic

from lsprotocol import types

from pz_scripts_data.schema import Need, ScriptsBlock, ParameterDefinition

import ZedScripts
from . import NeedErrorResult, UnknownScriptBlockError
from .. import SCRIPTSDOCS_LINK
from ..utils import path_to_uri
from ..enums.Diagnostic import DiagnosticType
from ..structure.ast import Node, BlockNode, Chunk
from ..structure.lexer import TextRange, TextPosition
from ..providers.semantic_tokens import SemanticTokenType, SemanticTokenModifier
from ..providers.hover import make_hover_information, format_tree
from ..providers.diagnostics import ArgType

if TYPE_CHECKING:
    from .value import Value
    from .dataset import Dataset
    from ..environment.document import Document

NodeT = TypeVar("NodeT", bound=Node)

class Block(Generic[NodeT]):
    def __init__(self, node: NodeT, document: 'Document', type: str):
        self.document: 'Document' = document
        self.node: NodeT = node
        self.type: str = type
        """
        Type of the block. All blocks must have an explicit type.
        """
        self.id: str | None = None
        """
        ID of the block, that is the value after the type (i.e., for a block 'item Shovel', the ID will be 'Shovel'). If the block has no ID, this will be None.
        """
        self.children: list['ScriptBlock'] = []
        """Sub-blocks of this specific block."""
        self.values: list['Value'] = []
        """List of values contained in the block. A value is the part before any comma, but in some cases where the block is no comma based it will be before any newline '\n'.
        
        A value can be a key-value (key=value,) or a simple value (value,)."""

        self._variant_block_data: ScriptsBlock | None = None

    def __repr__(self) -> str:
        return f"Block(type={self.type}, children={len(self.children)}, values={len(self.values)})"

    def __iter__(self) -> Iterator['ScriptBlock']:
        return iter(self.children)

    def get_name(self, dataset: 'Dataset') -> str:
        try:
            if self._variant_block_data:
                data = self.get_block_data(dataset)
                assert data is not None
                variant = data.variant
                if variant:
                    return variant.name
            return self.get_block_data(dataset).name
        except UnknownScriptBlockError:
            return self.type

    def get_tree(self, dataset: 'Dataset') -> str:
        name = self.get_name(dataset)

        parents: list[str] = [name]
        current = self
        while isinstance(current, ScriptBlock) and current.parent is not None:
            parent = current.parent
            name = parent.get_name(dataset)
            parents.insert(0, name)
            current = parent

        return " → ".join(parents)

    def get_root(self) -> 'Root': 
        """
        Find the root block of the whole block hierarchy.

        Returns:
            Root: The root block of the whole tree.
        """
        return NotImplemented

    def get_full_range(self) -> TextRange:
        return self.node.tokens.to_range()

    def get_block_data(self, dataset: 'Dataset') -> ScriptsBlock:
        if self._variant_block_data is not None:
            return self._variant_block_data
        return dataset.get_script_block_data(self.type)

    def get_description(self, dataset: 'Dataset') -> str:
        return NotImplemented

    def get_scriptsdocs_url(self, tree: list[str]) -> str:
        return SCRIPTSDOCS_LINK + "/".join(tree).replace(" ", "-").lower()

    def get_block_at(self, text_position: TextPosition) -> 'Block | None':
        for child in self.children:
            element = child.get_block_at(text_position)
            logging.debug(f"Checking child block '{child.type}' of '{self.type}' ({element})")
            if element is not None:
                return element
        return None

    def get_element_at(self, text_position: TextPosition) -> 'ScriptBlock | Value | None':
        # first check the values
        for value in self.values:
            node = value.node
            if node.contains_position(text_position):
                return value

        # then check the children blocks
        for child in self.children:
            element = child.get_element_at(text_position)
            if element is not None:
                return element

        return None

    def get_hover_information(self, dataset: 'Dataset', text_position: TextPosition) -> types.Hover | None:
        element = self.get_element_at(text_position)
        if element is not None and element is not self:
            return element.get_hover_information(dataset, text_position)
        return None

    def get_parameter_item_completion(self, block_data: ScriptsBlock, param_data: ParameterDefinition) -> types.CompletionItem:
        description = param_data.description
        if description is not None:
            documentation = types.MarkupContent(
                kind=types.MarkupKind.Markdown,
                value=description
            )
        else:
            documentation = None

        # create the text insert
        dataset = self.document.workspace.dataset
        insert_text = dataset.get_parameter_completion_text(block_data, param_data)

        # add new item
        item = types.CompletionItem(
            label=param_data.name,
            # label_details=types.CompletionItemLabelDetails(
            #     description=param_data.short_description,
            # ),
            kind=types.CompletionItemKind.Keyword,
            insert_text=insert_text,
            documentation=documentation,
            detail=description,
        )

        return item

    def get_block_item_completion(self, block_data: ScriptsBlock) -> list[types.CompletionItem]:
        items = []
        description = block_data.description
        if description is not None:
            documentation = types.MarkupContent(
                kind=types.MarkupKind.Markdown,
                value=description
            )
        else:
            documentation = None

        # create the text insert
        dataset = self.document.workspace.dataset
        insert_text = dataset.get_block_completion_text(block_data)

        # add new item
        items.append(types.CompletionItem(
            label=block_data.get_name(),
            label_details=types.CompletionItemLabelDetails(
                description=block_data.short_description,
            ),
            kind=types.CompletionItemKind.Keyword,
            insert_text=insert_text,
            documentation=documentation,
            detail=description,
        ))

        return items

    def get_completion(self, text_position: TextPosition, context: types.CompletionContext) -> types.CompletionList | None:
        dataset = self.document.workspace.dataset
        if not dataset.is_script_block(self.type) and not dataset.is_root(self.type):
            return None

        items: list[types.CompletionItem] = []

        block_data = self.get_block_data(dataset)

        # add parameters completions
        parameters = block_data.get_parameters()
        keys = self.get_keys()
        for param_data in parameters:
            # if parameter is already present and duplicates are not allowed
            # don't add to completion
            allowed_duplicate = param_data.allowed_duplicate
            if allowed_duplicate is not None and not allowed_duplicate:
                if param_data.name.lower() in keys:
                    continue

            # add parameter to completion
            items.append(
                self.get_parameter_item_completion(block_data, param_data)
            )

        # add possible children completions
        children = block_data.children
        logging.debug(f"Children for block type '{self.type}': {children}")
        for child in children:
            if not dataset.is_script_block(child):
                logging.warning(f"Malformed dataset: Child '{child}' is not a script block.")
                continue
            child_data = dataset.get_script_block_data(child)
            items.extend(self.get_block_item_completion(child_data))

        if len(items) == 0:
            logging.debug(f"No completion items found for block type '{self.type}'.")
            return None
        logging.debug(f"Returning completion list for block type '{self.type}'.")
        return types.CompletionList(
            is_incomplete=False, 
            items=items
        )
        

    def validate(self, dataset: 'Dataset') -> bool: ...
    def check_is_variant(self, dataset: 'Dataset') -> bool: ...
    def validate_children(self, dataset: 'Dataset') -> None: ...
    def validate_block(self, dataset: 'Dataset') -> bool:
        # TODO: existance checks should probably 
        # be handled here but it's not handled here for now ?
        block_type = self.type
        if dataset.is_script_block(block_type) or dataset.is_root(block_type):
            # check if specific key-values are missing
            required_parameters = dataset.get_required_parameters(block_type)
            keys = self.get_keys()
            ok = True
            for param in required_parameters:
                if param.name.lower() not in keys:
                    self.add_diagnostic(
                        type=DiagnosticType.BLOCK_MISSING_REQUIRED_PARAMETER,
                        location=self.get_full_range(),
                        args={"type": block_type, "parameter": param.name}
                    )
                    ok = False
            
            return ok

        return True

    def validate_need(self, need: Need) -> tuple[bool, NeedErrorResult | None]:
        # confirm that the parameter exists in the block's key-value pairs
        parameter_name = need.parameter
        if parameter_name is not None:
            # find the parameter in the block's key-value pairs
            parameter = self.get_key_values(parameter_name)
            forbidden = need.forbidden_parameter
            if parameter is None: 
                # if parameter is forbidden, then it passes
                # else it fails validation
                forbidden = need.forbidden_parameter
                if forbidden is not None and forbidden:
                    return True, None
                return False, NeedErrorResult(
                    diagnostic_type=DiagnosticType.VALUE_NEED_MISSING_PARAMETER,
                    args={
                        "parameter": parameter_name,
                        "expected_parameter": parameter_name,
                    }
                )

            # FIXME
            # that part is untested because there's no use of forbidden
            # in the dataset of scripts at the time of writing making this
            else:
                if forbidden is not None and forbidden:
                    return False, NeedErrorResult(
                        diagnostic_type=DiagnosticType.VALUE_NEED_FORBIDDEN_PARAMETER,
                        args={
                            "parameter": parameter_name,
                            "forbidden_parameter": forbidden,
                        }
                    )

            values = {v.value() for v in parameter}
            values_lowered = {v.lower() for v in values}
            required_values = need.values
            if required_values is not None:
                ok = False
                for value in required_values:
                    match value:
                        case bool():
                            if str(value).lower() in values_lowered:
                                ok = True
                        case str():
                            if str(value).lower() in values_lowered:
                                ok = True
                        case _:
                            if str(value).lower() in values_lowered:
                                ok = True
                if not ok:
                    return False, NeedErrorResult(
                        diagnostic_type=DiagnosticType.VALUE_NEED_MISSING_VALUES,
                        args={
                            "expected_parameter": parameter_name,
                            "values": required_values,
                            "values_found": list(values),
                        }
                    )

        # validate id needs
        ids = need.id
        if ids is not None:
            block_id = self.id
            if block_id not in ids:
                return False, NeedErrorResult(
                    diagnostic_type=DiagnosticType.VALUE_NEED_INVALID_ID,
                    args={
                        "block": self.type,
                        "block_id": block_id,
                        "ids": ids,
                    }
                )

        return True, None

    def validate_needs(self, needs: list[Need]) -> bool:
        """
        Validate a list of needs for the block.

        :param needs: A list of Need objects to validate against the block.
        :return: True if all needs are satisfied, False otherwise.
        """
        for need in needs:
            ok, _ = self.validate_need(need)
            if not ok:
                return False
        return True


    def get_keys(self) -> list[str]:
        """
        Get all the keys from the block's key-value pairs.

        Returns:
            list[str]: A list of all keys in the block's key-value pairs, converted to lowercase.
        """
        keys = []
        for value in self.values:
            if value.is_key_value():
                keys.append(value.key().lower())
        return keys

    def get_key_values(self, parameter: str) -> list['Value'] | None:
        """
        Get the parameters from the block's key-value pairs.

        :return: A list of Value objects representing the parameters if they exist, otherwise None.
        """
        values = []
        for value in self.values:
            if value.is_key_value() and value.key().lower() == parameter.lower():
                values.append(value)
        if len(values) == 0:
            return None
        return values

    def check_for_duplicates(self, key: str) -> bool:
        """
        Check if the given key has duplicates within the block's key-value pairs.
        A key is considered a duplicate if it appears more than once in the block's key-value pairs.

        Args:
            key (str): The key to check for duplicates.

        Returns:
            bool: True if the key has duplicates, False otherwise.
        """
        keys = self.get_keys()
        duplicate_count = len([k for k in keys if k == key.lower()])
        return duplicate_count > 1 # > 1 bcs there's itself in the list

    def add_diagnostic(self, type: DiagnosticType, location: TextRange, args: dict[str, ArgType] = {}) -> None:
        config = self.document.workspace.configuration
        self.document.diagnostics.add(config, type=type, location=location, args=args)

    def add_semantic_token(self, type: SemanticTokenType, location: TextRange, modifiers: list[SemanticTokenModifier] = []) -> None:
        """
        Add a semantic token to the document at the specified location with the given type and modifiers.

        Args:
            type (SemanticTokenType): The type of the semantic token.
            location (TextRange): The location in the document where the token should be added.
            modifiers (list[SemanticTokenModifier], optional): A list of modifiers for the semantic token. Defaults to [].
        """
        self.document.semantic_tokens.add(type=type, location=location, modifiers=modifiers)



class ScriptBlock(Block["BlockNode"]):
    def __init__(self, document: 'Document',
                 type: str, id: str | None, 
                 node: BlockNode, parent: Block, 
                 comment: str) -> None:
        super().__init__(node=node, document=document, type=type)
        self.id: str | None = id
        """
        ID of the block.
        Blocks are not required to have an ID: this is represented by None.
        """

        self.comment: str = comment

        self.parent: Block = parent

        self.references: list[Value] = []
        """List of values that reference this block."""

    def __repr__(self) -> str:
        return f"ScriptBlock(type={self.type}, id={self.id})"

    def __str__(self) -> str:
        if self.id is None:
            return f"{self.type}"
        return f"{self.type}:{self.id}"

    def get_block_at(self, text_position: TextPosition) -> 'Block | None':
        result = super().get_block_at(text_position)
        if result is not None:
            return result

        # check if it's within itself
        node = self.node
        logging.debug(f"Checking if node ({node.tokens}) contains position '{text_position}'")
        if node.contains_position(text_position):
            return self

        return None

    def get_element_at(self, text_position: TextPosition) -> 'ScriptBlock | Value | None':
        result = super().get_element_at(text_position)
        if result is not None:
            return result

        # check if it's within itself
        node = self.node
        if node.contains_position(text_position):
            return self

        return None


## information

    def get_root(self) -> 'Root':
        current: Block = self
        i = 0
        while isinstance(current, ScriptBlock) and i < 1000:
            current = current.parent
            i += 1
        assert isinstance(current, Root), "reached iteration limit without finding root"
        return current

    def get_description(self, dataset: 'Dataset') -> str:
        if not dataset.is_script_block(self.type):
            return ''
        block_data = self.get_block_data(dataset)
        return block_data.description or ""

    def get_hover_information(self, dataset: 'Dataset', text_position: TextPosition) -> types.Hover | None:
        node = self.node
        type_node = node.type
        if type_node is not None and type_node.to_range() == text_position:
            # show a tree hierarchy of the parameter
            tree = format_tree(self.get_tree(dataset))
            desc = self.get_description(dataset)

            # show link to ScriptsDocs
            is_block = dataset.is_script_block(self.type)
            if is_block:
                variant_tree = dataset.get_block_variant_tree(self.type).to_source()
                url = self.get_scriptsdocs_url(variant_tree)
                tree += f"\n[Documentation]({url})"

            # format the whole thing
            if desc == "":
                txt = tree
            else:
                txt = f"{tree}\n\n---\n\n{desc}"

            if ZedScripts.IS_DEBUG and is_block:
                script_data = self.get_block_data(dataset)
                txt += "\n\n(debug)\n\n"
                variant = script_data.variant
                txt += f"- def_id: {script_data.def_id}\n"
                if variant is not None:
                    txt += f"- source: {variant.source}\n"

            return make_hover_information(
                txt.strip(),
                range=self.node.type.to_range() if self.node.type is not None else None,
            )
        # TODO: check ID hover info
        return super().get_hover_information(dataset, text_position)


## actions

    def get_ref_id_range(self) -> 'TextRange':
        assert self.node.id is not None, "Block must have an ID"
        return self.node.id.to_range()

    def get_referenced_to_ranges(self, source_document: 'Document | None' = None) -> list['TextRange']:
        ranges: list['TextRange'] = []
        if source_document is None:
            source_document = self.document

        # add ranges for all references to this block
        for ref in self.references:
            # only apply editing ranges for values that are in the same document
            if ref.parent.document != source_document:
                continue
            ranges.append(ref.get_ref_id_range())

        return ranges

    def gather_linked_editing_ranges(self) -> list[TextRange]:
        assert self.node.id is not None, "Block must have an ID"
        ranges: list[TextRange] = []

        ranges.append(self.get_ref_id_range())
        ranges.extend(self.get_referenced_to_ranges())

        return ranges



    def get_linked_editing_ranges(self, text_position: TextPosition) -> list[TextRange] | None:
        # TODO: if it's the ID of a module block
        # we need to change specifically the module of the references only

        # if we're editing its ID, then edit all occurrences of the ID in references to this block
        node = self.node
        id_node = node.id
        if id_node is not None and id_node.to_range() == text_position:
            # find all occurrences of this ID in references to this block
            return self.gather_linked_editing_ranges()
        return None


## definition

    def gather_id_definitions(self) -> list[types.LocationLink]:
        # assert self.node.id is not None, "Block must have an ID"
        # id_node = self.node.id
        
        result: list[types.LocationLink] = []

        for ref in self.references:
            ref_id_range = ref.get_ref_id_range().to_lsp()

            location = types.LocationLink(
                target_uri=path_to_uri(ref.parent.document.path),
                target_range=ref_id_range,
                target_selection_range=ref_id_range,
            )
            result.append(location)

        return result


        

    def get_definition(self, text_position: 'TextPosition') -> list[types.LocationLink] | None:
        # check if we're on the ID of the block
        node = self.node
        id_node = node.id
        if id_node is not None and id_node.to_range() == text_position:
            return self.gather_id_definitions()

        return None


## validation

    def validate(self, dataset: 'Dataset') -> bool:
        self.check_is_variant(dataset)

        # validate self
        if not self.validate_block(dataset):
            # don't validate the rest since they are dependent
            # on the data of this block
            return False

        # validate key-values
        for value in self.values:
            value.validate(dataset)

        # validate children
        self.validate_children(dataset)
        
        return True

    def check_is_variant(self, dataset: 'Dataset') -> bool:
        """
        Check if the block is a variant based on the dataset and its needs.

        :return: True if the block is a variant, False otherwise.
        """
        # not a valid block, can't consider variants
        block_type = self.type
        if not dataset.is_script_block(block_type):
            return True

        # check if it might have any variants
        block_data = self.get_block_data(dataset)
        variants = block_data.variants
        if len(variants) == 0:
            return True

        for variant in variants:
            try:
                variant_data = dataset.get_script_block_data(variant)
            except UnknownScriptBlockError:
                logging.warning(f"Unknown variant '{variant}' for block type '{block_type}'. (Malformed dataset)")
                continue

            # retrieve the variant definition
            variant = variant_data.variant
            if variant is None:
                logging.warning(f"Malformed dataset: missing variant definition for '{variant_data.name}' for block type '{block_type}'.")
                continue

            # logging.debug(f"Checking variant '{variant}' for block type '{block_type}'")

            needs = variant.needs
            if needs is None or len(needs) == 0:
                continue

            # verify we pass every needs
            if not self.validate_needs(needs):
                # logging.debug(f"Block type '{block_type}' does not satisfy needs for variant '{variant}'")
                continue

            # we pass, so this is the variant we are looking for
            logging.info(f"Block type '{block_type}' matches variant '{variant}'")
            self._variant_block_data = variant_data
        
        return False

    def validate_block(self, dataset: 'Dataset') -> bool:
        """
        Validate the block itself, without considering its children or key-values.
        This includes:
        - validating the block type
        - validating its ID

        Args:
            dataset (Dataset): The dataset used for validation.
            diagnostics (DiagnosticCollection): The collection to which any validation diagnostics should be added.

        Returns:
            bool: True if the block is valid, False otherwise.
        """
        super().validate_block(dataset)

        type = self.type
        node = self.node
        if node.type is None or type == "":
            return False
        
        self.add_semantic_token(
            SemanticTokenType.KEYWORD,
            node.type.to_range()
        )

        # validate the type of the block
        if not dataset.is_script_block(type):
            self.add_diagnostic(
                DiagnosticType.BLOCK_UNKNOWN_BLOCK,
                node.type.to_range(),
                {"type": type}
            )
            return False

        # validate the ID of the block
        if not self.validate_id(dataset):
            return False

        return True

    def validate_id(self, dataset: 'Dataset') -> bool:
        type = self.type
        node = self.node
        if node.type is None or type == "":
            return False

        # get ID data
        block_data = self.get_block_data(dataset)
        ID_data = block_data.block_id

        # retrieve ID info
        id = self.id
        has_ID = id is not None

        # no ID data means there shouldn't be any ID
        if has_ID:
            node_id = node.id
            assert node_id is not None, "ID node should not be None when ID is present"

            # add semantic token for the ID
            # that the ID is valid or not
            self.add_semantic_token(
                SemanticTokenType.CLASS,
                node_id.to_range(),
                [SemanticTokenModifier.DECLARATION]
            )

            # there shouldn't be an ID
            if ID_data is None:
                self.add_diagnostic(
                    DiagnosticType.BLOCK_UNEXPECTED_ID,
                    node_id.to_range(),
                    {"type": type, "id": id}
                )
                return False

        # it doesn't have ID needs
        if ID_data is None:
            return True

        # check if ID is optional for this block with a specific parent type
        optional_blocks = ID_data.optional
        if optional_blocks is not None:
            parent_type = self.parent.type
            if parent_type.lower() in [block.lower() for block in optional_blocks]:
                return True # it's optional, so we skip any other checks

        # used to check if the parent block requires an ID for this sub-block
        parents_without = ID_data.parents_without
        should_have_id_from_parent = True
        if parents_without is not None:
            parent_type = self.parent.type
            if parent_type.lower() in [block.lower() for block in parents_without]:
                should_have_id_from_parent = False

        # there should be an ID but there isn't one
        if not has_ID:
            if should_have_id_from_parent:
                self.add_diagnostic(
                    DiagnosticType.BLOCK_MISSING_ID,
                    node.type.to_range(),
                    {"type": type}
                )
                return False

        # there is an ID, so validate it
        else:
            if not should_have_id_from_parent:
                assert parents_without is not None, "parents_without should not be None when checking for unexpected ID with specific parent"
                self.add_diagnostic(
                    DiagnosticType.BLOCK_HAS_ID_IN_PARENT,
                    node.type.to_range(),
                    {"type": type, "parent_type": self.parent.type, "invalid_blocks": parents_without}
                )
                return False

            # verify that the ID can have spaces
            can_have_spaces = ID_data.can_have_space if ID_data.can_have_space is not None else False
            if not can_have_spaces and " " in id:
                self.add_diagnostic(
                    DiagnosticType.BLOCK_ID_CANNOT_CONTAIN_SPACES,
                    node.type.to_range(),
                    {"type": type, "id": id}
                )
                return False

            # check if the ID is an accepted value
            valid_IDs = ID_data.values
            if valid_IDs is not None:
                if id not in valid_IDs:
                    self.add_diagnostic(
                        DiagnosticType.BLOCK_INVALID_ID,
                        node.type.to_range(),
                        {"type": type, "id": id, "validIDs": valid_IDs}
                    )
                    return False

            # forbidden IDs
            forbidden_IDs = ID_data.forbidden
            if forbidden_IDs is not None:
                if id in forbidden_IDs:
                    self.add_diagnostic(
                        DiagnosticType.BLOCK_FORBIDDEN_ID,
                        node.type.to_range(),
                        {"type": type, "id": id, "forbiddenIDs": forbidden_IDs}
                    )
                    return False

            # TODO: implement ID translation diagnostics
            # requires workspace handling setup

        return True


    def validate_children(self, dataset: 'Dataset') -> None:
        # validate all children blocks
        for child in self.children:
            child.validate(dataset)


class Root(Block["Chunk"]):
    def __init__(self, document: 'Document', type: str, node: Chunk, comment: str) -> None:
        super().__init__(node=node, document=document, type=type)
        self.type: str = type
        self.comment: str = comment

    def get_root(self) -> 'Root': 
        return self
    
    def validate(self, dataset: 'Dataset') -> bool:
        if not self.validate_block(dataset):
            return False

        # validate key-values
        for value in self.values:
            value.validate(dataset)

        # validate children
        self.validate_children(dataset)
        return True
    
    def validate_children(self, dataset: 'Dataset') -> None:
        # validate all children blocks
        for child in self.children:
            child.validate(dataset)

    # TODO: this only supports one module block rn
    # but can multiple ones be used by the game ?
    def get_module(self) -> 'ScriptBlock | None':
        """
        Retrieves the module block within the current root block, if it exists.
        """
        for child in self:
            if child.type == "module":
                return child
        return None

    def get_imports(self) -> set[str]:
        """
        Retrieves all the imports of the current module block.
        """
        imports: set[str] = set()

        # find the module block
        module = self.get_module()
        if module is None:
            return set(imports)

        # search for import statements within the module block
        for child in module:
            if child.type != "import":
                continue
            # retrieve all the values
            for value in child.values:
                if not value.is_key_value():
                    imports.add(value.value())
        return imports

    def find_references(self, modules: Iterable[str], id: str, block_type: str) -> list['ScriptBlock']:
        result: set['ScriptBlock'] = set()

        # find the corresponding module block within the current root block
        module: ScriptBlock | None = self.get_module()
        if module is None:
            return list(result)
        module_id = module.id
        if module_id is None or module_id not in modules:
            return list(result)

        # iterate over all children of the module block
        # and find our block
        for child in module:
            if child.type == block_type and child.id == id:
                result.add(child)

        return list(result)