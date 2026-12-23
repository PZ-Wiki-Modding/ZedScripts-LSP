import os
import logging
import time
from pathlib import Path

from lsprotocol import types
from pygls.lsp.server import LanguageServer
from pygls.protocol.language_server import LanguageServerProtocol

from .__about__ import __version__
from .utils import uri_to_path
from .environment import WorkspaceType
from .environment.workspace import Workspace
from .environment.document import Document
from .providers.diagnostics import DiagnosticReport
from .providers.semantic_tokens import get_tokens
from .providers.locale import zedlocalizer
from .providers import capabilities, notifications
from .providers.notifications import ZedNotification



# for future implementation of custom protocol features
class ZedLanguageProtocole(LanguageServerProtocol): ...



class ZedServer(LanguageServer):
    instance: 'ZedServer | None' = None
    def __init__(self):
        super().__init__(name="zedserver", version=__version__, protocol_cls=ZedLanguageProtocole)
        self.documents: dict[Path, Document] = {}
        self.is_initialized: bool = False
        zedlocalizer.load_locale_files()
        ZedServer.instance = self

    def wait_for_debug_client(self, debug_port) -> None:
        import time
        from .providers.debug import wait_for_port_available, force_close_port
        try:
            import debugpy
        except ImportError:
            logging.error("debugpy is not installed. Debugging will not be available. Install the `debug` group dependencies (`pip install ZedScripts[debug]`).")
            return

        debug_host = "localhost"
        
        # ensure the debug port is available
        if not wait_for_port_available(debug_port, debug_host):
            logging.error(f"Debug port {debug_port} is still in use after waiting. Attempting to bind anyway...")

            # probably a bad idea to do that
            # but realistically, we should only be the ones using that port
            force_close_port(debug_port)
            time.sleep(0.2)


        debugpy.listen((debug_host, debug_port))
        logging.debug(f"Waiting for debug client to attach on {debug_host}:{debug_port}...")
        debugpy.wait_for_client()  # blocks until the "Python: Attach" launch config connects
        logging.debug("Debug client attached.")


    def startup(self, debug_port: int = 5678) -> None:
        logging.info(f"ZedServer {__version__} starting up.")

        logging.debug("ZEDSCRIPTS_DEBUG_WAIT=%s", os.environ.get("ZEDSCRIPTS_DEBUG_WAIT"))
        if os.environ.get("ZEDSCRIPTS_DEBUG_WAIT") == "1":
            self.wait_for_debug_client(debug_port)

        self.start_io()



    def on_document_changed(self, path: Path, text: str) -> None:
        # skip if it's a configuration file
        if Workspace.update_configuration_file(path, text):
            return

        # first check if the file is a zedscripts file
        document = Workspace.find_or_make_document(path)
        if document is None:
            logging.debug(f"Document changed called but not a ZedScripts file: {path}")
            return
        
        logging.debug("Document changed: %s", path)

        # update it
        document.on_document_changed(text)

    def on_document_deleted(self, path: Path) -> None:
        Document.delete(path)

    def on_document_renamed(self, old_file: Path, new_file: Path) -> None:
        Document.rename(old_file, new_file)

    def on_did_change_watched_files(self, params: types.DidChangeWatchedFilesParams) -> None:
        # we are only interested in handling the global configuration file changes
        for change in params.changes:
            path = uri_to_path(change.uri)
            if not Workspace.is_global_configuration_file(path):
                continue

            logging.debug(f"Global configuration file changed. ({change.type})")

            # update the global configuration
            Workspace.update_global_configuration()


    def on_document_diagnostics(self, path: Path, previous_result_id: str | None) -> DiagnosticReport | None:
        document = Workspace.find_or_make_document(path)
        if document is None:
            return None
        return document.on_document_diagnostics(self, previous_result_id)

    def on_semantic_tokens(self, path: Path) -> types.SemanticTokens | None:
        document = Document.find(path)
        if document is None:
            return None
        return document.on_semantic_tokens()

    def on_document_hover(self, path: Path, position: types.Position) -> types.Hover | None:
        document = Document.find(path)
        if document is None:
            return None
        return document.on_hover(position)

    def on_linked_editing_range(self, path: Path, position: types.Position) -> types.LinkedEditingRanges | None:
        document = Document.find(path)
        if document is None:
            return None
        return document.on_linked_editing_range(position)

    def on_definition(self, path: Path, position: types.Position) -> list[types.LocationLink] | None:
        document = Document.find(path)
        if document is None: 
            return None
        return document.on_definition(position)

    # def on_inline_completion(self, path: Path, position: types.Position, context: types.InlineCompletionContext) -> types.InlineCompletionList | None:

    def on_completion(self, path: Path, position: types.Position, context: types.CompletionContext) -> types.CompletionList | None:
        document = Document.find(path)
        if document is None:
            return None
        return document.on_completion(position, context)


zedserver = ZedServer()



## INITIALIZERS

@zedserver.feature(types.INITIALIZE)
def initialize(server: ZedServer, params: types.InitializeParams):
    """
    In here we handle the initialization of the server. For that we provide
    a set of rules and capabilities that the server supports.

    ### Diagnostics
    Our diagnostics depend on other files so we prefer to diagnostic 
    the whole workspace. They could take a while for large workspaces
    (i.e. the game files) so we want to provide feedback when it takes
    a while.
    """
    logging.info("Initializing server.")
    # this will store what the server can currently do
    capabilities.register_client_capabilities(params)

    global_config = Workspace.get_global_configuration()
    if global_config.server.logging_level is not None:
        logging.info("Setting logging level to %s", global_config.server.logging_level)
        logging.getLogger().setLevel(global_config.server.logging_level)

    # init workspaces
    folders = [uri_to_path(folder.uri) 
               for folder in server.workspace.folders.values()]
    for folder in folders:
        logging.info(f"Initializing workspace at {folder}")
        Workspace(folder, WorkspaceType.PROJECT)

    # from the above, we determine what the server capabilities should be
    return types.InitializeResult(
        capabilities=capabilities.get_server_capabilities(),
        server_info=types.ServerInfo(
            name="ZedScripts Language Server",
            version=__version__,
        )
    )


@zedserver.thread()
@zedserver.feature(types.INITIALIZED)
def initialized(server: ZedServer, params: types.InitializedParams) -> None:
    """
    Called after the client sends the 'initialized' notification.
    At this point, the client is ready to receive notifications.
    This is the proper place to load workspaces and send progress notifications.
    """
    logging.info("Server initialized.")
    start_time = time.perf_counter()

    # load workspaces
    folders = [uri_to_path(folder.uri) 
               for folder in server.workspace.folders.values()]
    loaded_file_count, should_load_libraries = Workspace.load_workspaces(folders)

    # load libraries if any ZedScripts files were found
    if should_load_libraries:
        Workspace.load_libraries()

    end_time = time.perf_counter()
    logging.debug("Workspace initialization took %.2f seconds", end_time - start_time)

    server.is_initialized = True

    # validate all documents in the workspace again
    Workspace.reload_diagnostics(server)

    notifications.send_notification(ZedNotification.LOADING_DOCUMENTS_DONE)



## EVENT HANDLERS

@zedserver.feature(types.TEXT_DOCUMENT_DID_OPEN)
def did_open(server: ZedServer, params: types.DidOpenTextDocumentParams) -> None:
    logging.debug(f"Document opened called: {params.text_document.uri}")
    server.on_document_changed(uri_to_path(params.text_document.uri), params.text_document.text)
    
@zedserver.feature(types.TEXT_DOCUMENT_DID_CHANGE)
def did_change(server: ZedServer, params: types.DidChangeTextDocumentParams) -> None:
    logging.debug(f"Document changed called: {params.text_document.uri}")
    document = server.workspace.get_text_document(params.text_document.uri)
    server.on_document_changed(uri_to_path(document.uri), str.join("", document.lines))

@zedserver.feature(types.WORKSPACE_DID_DELETE_FILES)
def workspace_did_delete_files(server: ZedServer, params: types.DeleteFilesParams) -> None:
    logging.debug(f"Files deleted: {[file.uri for file in params.files]}")
    for file in params.files:
        path = uri_to_path(file.uri)
        server.on_document_deleted(path)

@zedserver.feature(types.WORKSPACE_DID_RENAME_FILES)
def workspace_did_rename_files(server: ZedServer, params: types.RenameFilesParams) -> None:
    logging.debug(f"Files renamed: {[(file.old_uri, file.new_uri) for file in params.files]}")
    for file in params.files:
        old_path = uri_to_path(file.old_uri)
        new_path = uri_to_path(file.new_uri)
        server.on_document_renamed(old_path, new_path)



@zedserver.feature(types.TEXT_DOCUMENT_DIAGNOSTIC)
def diagnostic(server: ZedServer, params: types.DocumentDiagnosticParams) -> DiagnosticReport | None:
    logging.debug(f"Document diagnostic requested: {params.text_document.uri}")
    path = uri_to_path(params.text_document.uri)
    return server.on_document_diagnostics(path, params.previous_result_id)



# sadly I'm not sure that implementation works as expected because the client constantly
# asks again and again for workspace diagnostics
# it also doesn't ask for diagnostics of non-opened documents
# 
# # also see when implementing the configuration file:
# # https://microsoft.github.io/language-server-protocol/specifications/lsp/3.18/specification/#diagnostic_refresh
# @zedserver.feature(types.WORKSPACE_DIAGNOSTIC)
# def workspace_diagnostic(server: ZedServer, params: types.WorkspaceDiagnosticParams):
#     """
#     Provides diagnostics for all documents in the workspace.
#     This is called when the client requests workspace-wide diagnostics.
#     """
#     logging.info("Workspace diagnostic requested.")

#     # map of previous result IDs by document URI
#     previous_result_ids = {item.uri: item.value for item in params.previous_result_ids}
#     logging.debug(pformat(previous_result_ids))

#     items: list[types.WorkspaceDocumentDiagnosticReport] = []
#     for document in Document.get_documents():
#         uri = document.get_uri()
#         previous_result_id = previous_result_ids.get(uri)
#         items.append(document.get_lsp_workspace_diagnostics(previous_result_id))

#     return types.WorkspaceDiagnosticReport(items=items)


token_types, token_modifiers = get_tokens()
@zedserver.feature(
        types.TEXT_DOCUMENT_SEMANTIC_TOKENS_FULL,
        types.SemanticTokensLegend(
            token_types=token_types,
            token_modifiers=token_modifiers,
        )
    )
def semantic_tokens(server: ZedServer, params: types.SemanticTokensParams) -> types.SemanticTokens | None:
    logging.debug(f"Semantic tokens requested: {params.text_document.uri}")
    path = uri_to_path(params.text_document.uri)
    return server.on_semantic_tokens(path)


@zedserver.feature(types.TEXT_DOCUMENT_HOVER)
def hover(server: ZedServer, params: types.HoverParams) -> types.Hover | None:
    logging.debug(f"Hover requested: {params.text_document.uri}")
    path = uri_to_path(params.text_document.uri)
    return server.on_document_hover(path, params.position)

@zedserver.feature(types.TEXT_DOCUMENT_LINKED_EDITING_RANGE)
def linked_editing_range(server: ZedServer, params: types.LinkedEditingRangeParams) -> types.LinkedEditingRanges | None:
    logging.debug(f"Linked editing range requested: {params.text_document.uri}")
    path = uri_to_path(params.text_document.uri)
    return server.on_linked_editing_range(path, params.position)

@zedserver.feature(types.TEXT_DOCUMENT_DEFINITION)
def definition(server: ZedServer, params: types.DefinitionParams) -> types.DefinitionResult:
    logging.debug(f"Definition requested: {params.text_document.uri}")
    path = uri_to_path(params.text_document.uri)
    return server.on_definition(path, params.position)

@zedserver.feature(types.WORKSPACE_DID_CHANGE_WATCHED_FILES)
def did_change_watched_files(server: ZedServer, params: types.DidChangeWatchedFilesParams) -> None:
    logging.debug("Watched files changed.")
    return server.on_did_change_watched_files(params)

# @zedserver.feature(types.TEXT_DOCUMENT_INLINE_COMPLETION)
# def inline_completion(server: ZedServer, params: types.InlineCompletionParams) -> types.InlineCompletionList | None:
#     logging.debug(f"Inline completion requested: {params.text_document.uri}")
#     path = uri_to_path(params.text_document.uri)
#     return server.on_inline_completion(path, params.position, params.context)

@zedserver.feature(types.TEXT_DOCUMENT_COMPLETION,
                   options=types.CompletionRegistrationOptions(
                       document_selector=[types.TextDocumentFilterLanguage("ZedScripts")],
                       completion_item=types.ServerCompletionItemOptions(
                           label_details_support=True
                       ),
                       trigger_characters=[' ']
                   ))
def completion(server: ZedServer, params: types.CompletionParams) -> types.CompletionList | None:
    logging.debug(f"Completion requested: {params.text_document.uri}")
    if params.context is None:
        return None
    path = uri_to_path(params.text_document.uri)
    return server.on_completion(path, params.position, params.context)