class VectorStoreError(Exception):
    """Base exception for response vector store failures."""


class CollectionMismatchError(VectorStoreError):
    """Raised when an existing Qdrant collection does not match the configured vector schema."""


class InvalidVectorError(VectorStoreError):
    """Raised when a vector has the wrong dimensions or non-finite values."""


class InvalidPayloadError(VectorStoreError):
    """Raised when a stored Qdrant payload does not match the `StoredResponse` contract."""
