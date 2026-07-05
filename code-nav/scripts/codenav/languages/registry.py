"""Language provider registry — discovers and manages language plugins."""

from pathlib import Path
from typing import Dict, List, Optional

from codenav.languages.base import LanguageProvider
from codenav.languages.go.provider import GoProvider


class LanguageRegistry:
    """Central registry for language providers."""

    _instance: Optional["LanguageRegistry"] = None
    _providers: Dict[str, LanguageProvider] = {}

    def __init__(self):
        self._providers = {}
        self._register_builtins()

    def _register_builtins(self):
        self.register(GoProvider())

    @classmethod
    def instance(cls) -> "LanguageRegistry":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def register(self, provider: LanguageProvider):
        self._providers[provider.language_id] = provider

    def get(self, language_id: str) -> Optional[LanguageProvider]:
        return self._providers.get(language_id)

    def detect(self, path: Path) -> Optional[LanguageProvider]:
        for provider in self._providers.values():
            if provider.detect(path):
                return provider
        return None

    def all_providers(self) -> List[LanguageProvider]:
        return list(self._providers.values())

    def get_outline_rules(self, language_id: str) -> Optional[str]:
        provider = self.get(language_id)
        return provider.get_outline_rules() if provider else None

    def get_ast_presets(self, language_id: str) -> Dict:
        provider = self.get(language_id)
        return provider.get_ast_presets() if provider else {}
