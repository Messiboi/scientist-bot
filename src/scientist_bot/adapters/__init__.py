"""Model-independent adapter interfaces and safe local/stub backends."""

from .config_parsers import (
    ConfigParseError,
    FileParseOutput,
    OptionalDependencyError,
    parse_ini_config,
    parse_json_config,
    parse_notebook_inert,
    parse_python_ast,
    parse_repository_file,
    parse_toml_config,
    parse_yaml_config,
)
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
from .repo_acquisition import (
    GitHubRepoAcquirer,
    RepoAcquisitionLimits,
    RepositoryAcquisitionError,
    is_lfs_pointer,
    validate_commit_sha,
    validate_git_ref,
    validate_github_repo_url,
)
from .repo_inspector import RepoInspectionSummary, RepoInspector, StaticSafeRepoInspector

__all__ = [
    "AxonOSNvidiaBackendStub",
    "CompletionRequest",
    "CompletionResponse",
    "ConfigParseError",
    "ExecutionBackend",
    "FileParseOutput",
    "GitHubRepoAcquirer",
    "LiteratureHit",
    "LiteratureRetriever",
    "LocalControlledBackend",
    "LocalTextPaperParser",
    "ModelProvider",
    "ModelProviderDescriptor",
    "NullLiteratureRetriever",
    "NullModelProvider",
    "OpenDataLoaderPaperParser",
    "OptionalDependencyError",
    "PaperParser",
    "PaperParsingError",
    "ParsedDocument",
    "RepoAcquisitionLimits",
    "RepoInspectionSummary",
    "RepoInspector",
    "RepositoryAcquisitionError",
    "RuntimeDependencyError",
    "StaticSafeRepoInspector",
    "is_lfs_pointer",
    "parse_ini_config",
    "parse_java_major_version",
    "parse_json_config",
    "parse_notebook_inert",
    "parse_python_ast",
    "parse_repository_file",
    "parse_toml_config",
    "parse_yaml_config",
    "validate_commit_sha",
    "validate_git_ref",
    "validate_github_repo_url",
    "verify_quote_in_structured_paper",
]
