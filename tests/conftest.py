"""Chargement de l'intégration pour les tests.

Deux points d'entrée selon l'environnement :

1. ``odwb.api`` / ``odwb.const`` (tests sans Home Assistant) : on fabrique
   manuellement un paquet « odwb » pointant vers ``custom_components/odwb``
   pour éviter d'exécuter le ``__init__.py`` qui importe Home Assistant.

2. ``custom_components.odwb`` (tests d'intégration avec
   pytest-homeassistant-custom-component) : ce paquet est souvent déjà importé
   par phacc, qui le fait pointer vers son propre ``testing_config``. On ajoute
   alors le chemin de ce dépôt à sa ``__path__`` pour que le loader de Home
   Assistant découvre bien notre intégration.
"""

from __future__ import annotations

import sys
import types
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PKG_DIR = REPO_ROOT / "custom_components" / "odwb"

# 1. Paquet « odwb » autonome (sans Home Assistant)
if "odwb" not in sys.modules:
    package = types.ModuleType("odwb")
    package.__path__ = [str(PKG_DIR)]
    package.__package__ = "odwb"
    sys.modules["odwb"] = package

# 2. custom_components : garantir que le chemin du dépôt est découvert
try:
    import custom_components

    paths: list[str] = list(getattr(custom_components, "__path__", []))
    repo_cc = str(REPO_ROOT / "custom_components")
    if repo_cc not in paths:
        custom_components.__path__.insert(0, repo_cc)  # type: ignore[attr-defined]
except ImportError:  # pragma: no cover - chemin absente (env minimal)
    pass
