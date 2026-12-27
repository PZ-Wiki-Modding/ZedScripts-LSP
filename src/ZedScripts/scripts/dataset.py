import logging
import re
import json
from pathlib import Path
from typing import TYPE_CHECKING, TypedDict
from pprint import pformat
from deprecated import deprecated

from pz_scripts_data.schema import (
    ScriptsBlocksFile,
    ParameterDefinition, ScriptsBlock, VariantDefinition,
    FloatType, ParameterMainType,

    ArrayParameterType, ObjectParameterType, TranslationParameterType,
    BlockParameterType, CallbackParameterType, FileParameterType,
)

from .. import SCRIPTS_BLOCKS_DATA_LINK, ROOTS_DATA_LINK
from ..utils import indent_text
from . import (
    ValueType, UnknownScriptBlockError,
    is_valid_type, cant_self_validate
)
from .version import GameVersion, DataVersion
from .. import SCRIPTS_DATA_MANIFEST
from ..providers.http import load_json
from ..environment.config import DatasetModel, DatasetTag

if TYPE_CHECKING:
    from ..environment.config import ReleaseModel


class Release(TypedDict):
    date: str
    version: int

class Datasets(TypedDict):
    blocks: str
    roots: str



class Manifest:
    instance: 'Manifest | None' = None

    def __init__(self, latest_build: GameVersion, releases: dict[GameVersion, Release], stable: DataVersion):
        self.latest_build:  GameVersion                = latest_build
        self.releases:      dict[GameVersion, Release] = releases
        self.stable:        DataVersion                = stable

        self.releases_list: list[str] = self.make_releases_list()

        # cache manifest
        Manifest.instance = self

    def __repr__(self) -> str:
        return f"Manifest(latest_build={self.latest_build}, releases={len(self.releases)}, stable={self.stable})"

    def make_releases_list(self) -> list[str]:
        """Transforms into a list of strings all available dataset versions."""
        releases_list: list[str] = []
        for version, release in self.releases.items():
            for v in range(release['version']):
                releases_list.append(str(version.to_data_version(v)))
        return sorted(releases_list)

    @staticmethod
    def from_dict(data: dict) -> "Manifest":
        return Manifest(
            latest_build=GameVersion.find_or_make(data["latest_build"]),
            releases={GameVersion.find_or_make(k): v for k, v in data["releases"].items()},
            stable=DataVersion(data["stable"]),
        )

    @staticmethod
    def find_release(game_version: GameVersion) -> Release | None:
        assert Manifest.instance is not None
        for version, release in Manifest.instance.releases.items():
            if version == game_version:
                return release
        return None

    @staticmethod
    def get_latest_version(major: int, minor: int, patch: int) -> int:
        assert Manifest.instance is not None
        release = Manifest.find_release(GameVersion.from_values(major, minor, patch))
        if release is None:
            raise ValueError(f"No release found for version {major}.{minor}.{patch}")
        return release['version']

    @staticmethod
    def from_release_model(dataset_config: 'ReleaseModel') -> 'DataVersion':
        game_version = GameVersion.from_values(dataset_config.major, dataset_config.minor, dataset_config.patch)
        version = dataset_config.version
        if version is None:
            version = Manifest.get_latest_version(dataset_config.major, dataset_config.minor, dataset_config.patch)
        data_version = game_version.to_data_version(version)
        return data_version



    @staticmethod
    def load() -> "Manifest":
        # if for some reason the LSP gets active a long time
        # this will not get updated (but tbh this should absolutely not be a problem)
        if Manifest.instance is not None:
            return Manifest.instance

        # load the manifest from the JSON file
        logging.info("Loading manifest...")
        manifest_data = load_json(SCRIPTS_DATA_MANIFEST)
        if manifest_data is None:
            raise RuntimeError("Failed to load manifest data")
        
        logging.debug(pformat(manifest_data))
        return Manifest.from_dict(manifest_data)

    def get_latest(self) -> tuple[DataVersion,Release]:
        versions = sorted(self.releases.keys())
        latest_version = versions[-1]
        release = self.releases[latest_version]
        return latest_version.to_data_version(release['version']), release

    def get_stable(self) -> DataVersion:
        stable_version = self.stable
        return stable_version


    def get_best_dataset_tag(self, key: DataVersion | DatasetTag) -> DataVersion:
        # find classic keyword cases
        match key:
            case DatasetTag.LATEST:
                return self.get_latest()[0]
            case DatasetTag.STABLE:
                return self.get_stable()
            case _:
                if not isinstance(key, DataVersion):
                    return NotImplemented

        # try to find the key in available releases
        to_find = str(key)
        releases_list = self.releases_list

        pos: int | None = releases_list.index(to_find) if to_find in releases_list else None
        if pos is not None:
            return DataVersion(releases_list[pos])

        # if not found, return stable
        logging.warning("Dataset version not found, falling back to stable.")
        return self.get_stable()



    def get_dataset_links(self, dataset_config: DatasetModel) -> Datasets:
        """
        Retrieve the dataset links for the specified tag_key.
        """
        key = dataset_config.to_data_version()
        best_tag = self.get_best_dataset_tag(key)
        if best_tag is None:
            raise ValueError(f"No dataset found for key: {key}")

        return {
            "blocks": SCRIPTS_BLOCKS_DATA_LINK.format(best_tag=best_tag),
            "roots": ROOTS_DATA_LINK.format(best_tag=best_tag),
        }



class VariantHierarchy(list[VariantDefinition]):
    """Represents a parent hierarchy of script blocks variants."""
    def __init__(self, source: str, *args: VariantDefinition) -> None:
        super().__init__(args)
        self.source = source

    def to_source(self) -> list[str]:
        source_list = [self.source]
        for variant in self:
            source_list.append(variant.source)
        return source_list


class Dataset:
    def __init__(self):
        self.manifest: Manifest = Manifest.load()

        self.blocks: ScriptsBlocksFile
        self.roots: ScriptsBlocksFile

    def __repr__(self) -> str:
        return f"Dataset(manifest={self.manifest}, blocks={len(self.blocks)}, roots={len(self.roots)})"

    def load(self, dataset_config: DatasetModel = DatasetModel()) -> None:
        logging.info(f"Loading dataset... ({dataset_config})")
        links = self.manifest.get_dataset_links(dataset_config)

        local = dataset_config.local

        # load datasets (possibly from cache, or from local dataset)
        logging.info(f"Retrieving datasets...")

        # if we need to load from local datasets provided by the users, load them
        # TODO: send a server notification instead of warnings
        blocks = None
        roots = None
        if local is not None and local.blocks:
            blocks_path = Path(local.blocks)
            if blocks_path.exists():
                logging.info(f"Blocks (local): {local.blocks}")
                blocks = json.load(blocks_path.open())
            else:
                logging.warning(f"Blocks (local) path does not exist: {local.blocks}")
        if local is not None and local.roots:
            roots_path = Path(local.roots)
            if roots_path.exists():
                logging.info(f"Roots (local): {local.roots}")
                roots = json.load(roots_path.open())
            else:
                logging.warning(f"Roots (local) path does not exist: {local.roots}")


        if blocks is None:
            logging.info(f"Blocks (remote): {links['blocks']}")
            blocks = load_json(links["blocks"])
        if roots is None:
            logging.info(f"Roots (remote): {links['roots']}")
            roots = load_json(links["roots"])

        # loaded datasets
        logging.debug("Blocks JSON:")
        logging.debug(blocks)
        logging.debug("Roots JSON:")
        logging.debug(roots)

        # convert to proper type and store it
        lowered_blocks = ScriptsBlocksFile.model_validate(blocks)
        lowered_roots = ScriptsBlocksFile.model_validate(roots)

        self.blocks = lowered_blocks
        self.roots = lowered_roots

    def test_for_root(self, path: Path) -> str | None:
        """
        Determine the root type for the given file path based on the dataset's root patterns.

        Args:
            path (Path): The file path to test against the dataset's root patterns.

        Returns:
            str | None: The name of the root type if a matching pattern is found, otherwise None.
        """
        # the path is used to determine the root type
        # for that we need to resolve, normalize and use posix paths
        resolved_path = path.resolve().as_posix()

        # for each rootFile type, we test their identification patterns
        # to determine if the document is a zedscript doc
        for rootFile in self.roots.values():
            patterns = rootFile.pattern or []
            for pattern in patterns:
                regex = re.compile(pattern)
                if regex.search(resolved_path) is not None:
                    return rootFile.def_id
        return None

    def is_script_block(self, type: str) -> bool:
        """
        Determine if the given type corresponds to a script block in the dataset.

        Args:
            type (str): The type to check against the dataset's script blocks.

        Returns:
            bool: True if the type corresponds to a script block, False otherwise.
        """
        return type.lower() in self.blocks.keys()

    def is_root(self, type: str) -> bool:
        """
        Determine if the given type corresponds to a root in the dataset.

        Args:
            type (str): The type to check against the dataset's roots.

        Returns:
            bool: True if the type corresponds to a root, False otherwise.
        """
        return type.lower() in self.roots.keys()

    def get_script_block_data(self, type: str) -> ScriptsBlock:
        """
        Retrieve the script block data for the given type from the dataset.
        You first need to verify that the type corresponds to a script block 
        or root in the dataset or the function will raise a ValueError.

        :param type: The type of the script block or root to retrieve.
        :raises ValueError: If the type does not correspond to a script block or root in the dataset.
        :return: The data associated with the specified script block or root type.
        """
        key = type.lower()
        if self.is_script_block(key):
            return self.blocks[key]
        if self.is_root(key):
            return self.roots[key]
        # print stacktrace
        import traceback
        logging.debug("Stacktrace for missing script block data:\n" + "".join(traceback.format_stack()))
        raise UnknownScriptBlockError(f"Script block data for type '{type}' not found")

    def get_required_parameters(self, type: str) -> list[ParameterDefinition]:
        block_data = self.get_script_block_data(type)
        assert block_data is not None, f"{type} block should be validated before retrieving required parameters"
        required_parameters = [param for param in block_data.parameters.values() if param.required]
        return required_parameters

    def get_block_variant_tree(self, type: str) -> VariantHierarchy:
        """
        Retrieve the script blocks variant tree of the specified script block type.
        First element in the tree will be the specified script block type itself,
        followed by its variant hierarchy if applicable.

        :param type: The type of the script block to retrieve the tree for.
        :return: The hierarchical tree of the script block type as a VariantHierarchy.
        """
        block_data = self.get_script_block_data(type)
        assert block_data is not None, f"{type} block should be validated before retrieving its tree"

        # if it's a variant of another block then include that 
        # block's tree before the current block's type in the tree
        variant = block_data.variant
        variant_tree: VariantHierarchy = VariantHierarchy(type)
        if variant is not None:
            new_list = self.get_block_variant_tree(variant.source)
            variant_tree.extend(new_list)

        return variant_tree            

    @deprecated(reason="Use the 'can_block_have_parameter' method on the ScriptsBlock instance instead.")
    def can_block_have_parameter(self, block_data: ScriptsBlock, parameter: str) -> bool:
        return block_data.can_block_have_parameter(parameter)

    def get_parameter_data(self, block_data: ScriptsBlock, parameter: str) -> ParameterDefinition:
        parameters = block_data.parameters
        return parameters[parameter.lower()]


    def get_parameter_type(self, value: str, parameter_data: ParameterDefinition) -> ValueType:
        """
        Determine the type of a parameter value based on its content and 
        the expected type specified in the parameter data.

        Args:
            value (str): The value of the parameter to determine the type for.
            parameter_data (ScriptBlockParameter): The metadata describing the expected type of the parameter.

        Raises:
            ValueError: If the expected type is an unsupported type from the dataset.

        Returns:
            ValueType: The determined type of the parameter value.
        """
        type_data = parameter_data.data_type

        # default to string in any case
        if type_data is None:
            return ValueType.STRING

        expected_type: ParameterMainType = type_data.main

        # assert type is something we know about
        if expected_type not in ValueType:
            raise ValueError(f"Unknown parameter type '{expected_type}'")

        return self.test_for_type(expected_type, value)

    def test_for_type(self, expected_type: ParameterMainType, value: str) -> ValueType:
        #   return early types we can't really determine from the value itself
        if cant_self_validate(expected_type):
            return ValueType(expected_type)

        # check if boolean
        if value.lower() in ["true", "false"]:
            return ValueType.BOOLEAN

        # check if float or integer
        try:
            float(value) # try to convert it

            # it means that our value is a float or an integer
            # so we need to distinguish between float and integer
            if "." in value:
                return ValueType.FLOAT

            # if the expected type is float, then it's a float
            # because floats are allowed to not contain dots 
            # (simply representing whole numbers)
            elif is_valid_type(expected_type, FloatType):
                return ValueType.FLOAT

            # else then we are simply an integer number
            return ValueType.INTEGER
        except ValueError:
            pass

        # default to string if no other type matches
        return ValueType.STRING

    def gather_no_comma_based_roots(self) -> list[str]:
        """Gather all root blocks that are not based on commas."""
        no_comma_blocks: list[str] = []
        for root_block in self.roots.root.values():
            no_comma = root_block.no_comma
            if no_comma is not None and no_comma:
                no_comma_blocks.append(root_block.def_id)
        return no_comma_blocks

    def get_parameter_completion_text(self, block_data: ScriptsBlock, param_data: ParameterDefinition) -> str:
        name = param_data.name

        value = "value"
        type_data = param_data.data_type
        default = param_data.default_value
        if default is not None:
            value = default

        # have a value based on the type
        elif type_data is not None:
            main = type_data.main
            match main:
                case "string":
                    value = "string"
                case "boolean":
                    value = "boolean"
                case "integer":
                    value = "integer"
                case "float":
                    value = "float"

            if isinstance(type_data, ArrayParameterType):
                array_data = type_data.array
                assert array_data is not None
                separator = array_data.separator
                value = f"value1{separator}value2"
            elif isinstance(type_data, ObjectParameterType):
                object_data = type_data.object
                assert object_data is not None
                pairs_separator = object_data.pairs_separator
                kv_sep = object_data.key_value_separator
                value = f"key1{kv_sep}value1{pairs_separator}key2{kv_sep}value2"
            elif isinstance(type_data, BlockParameterType):
                block_ref = type_data.block
                assert block_ref is not None
                fulltype = block_ref.full_type
                if fulltype:
                    value = "module.id"
                else:
                    value = "id"

        # should end with a comma ?
        no_comma = block_data.no_comma
        if no_comma is not None and no_comma:
            end_comma = ""
        else:
            end_comma = ","
        
        return f"{name} = {value}{end_comma}"

    def get_block_completion_text(self, block_data: ScriptsBlock) -> str:
        insert_text = f"{block_data.name}"

        # ID ?
        id = block_data.block_id
        if id is not None:
            insert_text = f"{insert_text} id"
        
        # opening bracket
        insert_text += " {\n"

        # required parameters
        required_parameters = block_data.get_required_parameters()
        for param in required_parameters:
            param_data = block_data.get_parameter_data(param)
            if param_data is None:
                logging.warning(f"Malformed dataset: Parameter '{param}' is not defined for block '{block_data.name}'.")
                continue
            insert_text += f"\t{self.get_parameter_completion_text(block_data, param_data)}\n"

        # required children ?
        required_children = block_data.needs_children
        if required_children is not None and len(required_children) > 0:
            for child in required_children:
                if not self.is_script_block(child):
                    logging.warning(f"Malformed dataset: Child '{child}' is not a script block.")
                    continue
                child_data = self.get_script_block_data(child)
                insert_text += indent_text(self.get_block_completion_text(child_data), 1)
            insert_text += "\n"

        # closing bracket
        insert_text += "}"

        return insert_text