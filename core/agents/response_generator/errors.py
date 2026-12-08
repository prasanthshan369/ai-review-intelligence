class VectorStoreError(Exception):
    """Base exception for response vector store failures."""


class CollectionMismatchError(VectorStoreError):
    """Raised when an existing Qdrant collection does not match the configured vector schema."""


class InvalidVectorError(VectorStoreError):
    """Raised when a vector has the wrong dimensions or non-finite values."""


class InvalidPayloadError(VectorStoreError):
    """Raised when a stored Qdrant payload does not match the `StoredResponse` contract."""


class ResponseNotStoredError(VectorStoreError):
    """Raised when a response expected in Qdrant (by response_id) is missing."""


class ApprovalTransitionError(Exception):
    """Raised when an approval, rejection, edit or publish is not allowed in the current state."""


class ContextUnavailableError(Exception):
    """Raised when a reply context cannot be built, e.g. the Agent 3 analysis failed (M6)."""
