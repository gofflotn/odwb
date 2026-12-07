"""Constantes pour l'intégration ODWB."""

from __future__ import annotations

DOMAIN = "odwb"

# API OpenDataWallonieBruxelles (opendatasoft)
API_ENDPOINT = "https://www.odwb.be/api/records/1.0/search/"
DATASET = "shop-and-drive-kiss-and-ride-real-time"

# Clés de configuration de l'entrée de config
CONF_GROUPS = "groups"
CONF_SCAN_INTERVAL = "scan_interval"

# Groupes de parking connus : valeur "refine" de l'API -> libellé affiché
KNOWN_GROUPS: dict[str, str] = {
    "Chasseurs Ardennais sans PMR": "Chasseurs Ardennais",
    "Busch": "Henry Busch",
    "Schalbert": "Schalbert",
    "Grand Place sans PMR": "Grand Place",
}

# Valeurs possibles de jsondatas_status_value
STATUS_FREE = "Libre"
STATUS_OCCUPIED = "Occupé"

# Intervalle de rafraîchissement par défaut (secondes)
DEFAULT_SCAN_INTERVAL = 60
SCAN_INTERVAL_OPTIONS = [30, 60, 300, 600]
