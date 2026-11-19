from typing import Literal, Protocol


ProviderKind = Literal["local", "cloud"]


class TextGenerationProvider(Protocol):
    """Shared contract for future local or cloud text providers.

    Implementations belong in separate provider modules; the MVP does not
    instantiate a provider or make model/API calls.
    """

    provider_kind: ProviderKind

    def generate_text(self, prompt: str, max_tokens: int = 1024) -> str:
        """Generate text from a prompt using the implementation's configured model."""


class ImageGenerationProvider(Protocol):
    """Contract for replaceable thumbnail and visual generation services."""

    def generate_image(self, prompt: str) -> bytes:
        """Generate an image and return encoded image bytes."""
