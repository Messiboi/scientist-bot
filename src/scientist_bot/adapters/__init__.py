"""Model-independent adapter interfaces and safe local/stub backends."""

from .execution_backend import (
    AxonOSNvidiaBackendStub,
    ExecutionBackend,
    LocalControlledBackend,
)
from .literature import LiteratureHit, LiteratureRetriever, NullLiteratureRetriever
from .model_provider import (
    CompletionRequest,
    CompletionResponse,
    ModelProvider,
    ModelProviderDescriptor,
    NullModelProvider,
)
from .paper_parser import (
    LocalTextPaperParser,
    OpenDataLoaderPaperParser,
    PaperParser,
    PaperParsingError,
    ParsedDocument,
    RuntimeDependencyError,
    parse_java_major_version,
    verify_quote_in_structured_paper,
)
from .repo_inspector import RepoInspectionSummary, RepoInspector, StaticSafeRepoInspector

__all__ = [
    "AxonOSNvidiaBackendStub",
    "CompletionRequest",
    "CompletionResponse",
    "ExecutionBackend",
    "LiteratureHit",
    "LiteratureRetriever",
    "LocalControlledBackend",
    "LocalTextPaperParser",
    "ModelProvider",
    "ModelProviderDescriptor",
    "NullLiteratureRetriever",
    "NullModelProvider",
    "OpenDataLoaderPaperParser",
    "PaperParser",
    "PaperParsingError",
    "ParsedDocument",
    "RepoInspectionSummary",
    "RepoInspector",
    "RuntimeDependencyError",
    "StaticSafeRepoInspector",
    "parse_java_major_version",
    "verify_quote_in_structured_paper",
]
