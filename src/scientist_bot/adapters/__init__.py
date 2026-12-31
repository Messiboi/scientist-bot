"""Model-independent adapter interfaces and safe local/stub backends."""

from .execution_backend import (
    AxonOSNvidiaBackendStub,
    ExecutionBackend,
    LocalControlledBackend,
)
from .literature import LiteratureHit, LiteratureRetriever, NullLiteratureRetriever
from .model_provider import CompletionRequest, CompletionResponse, ModelProvider, NullModelProvider
from .paper_parser import LocalTextPaperParser, PaperParser, ParsedDocument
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
    "NullLiteratureRetriever",
    "NullModelProvider",
    "PaperParser",
    "ParsedDocument",
    "RepoInspectionSummary",
    "RepoInspector",
    "StaticSafeRepoInspector",
]
