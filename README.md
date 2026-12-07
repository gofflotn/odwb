# ODWB Parkings (Arlon)

Intégration [Home Assistant](https://www.home-assistant.io/) qui remonte en
temps réel le nombre de **places de parking disponibles à Arlon**, issues de
l'open data wallonne-bruxelloise ([odwb.be](https://www.odwb.be)).

Le module interroge le jeu de données
[`shop-and-drive-kiss-and-ride-real-time`](https://www.odwb.be/explore/dataset/shop-and-drive-kiss-and-ride-real-time/)
(une seule requête HTTP par groupe et par intervalle) et crée un capteur par
groupe de parking suivi.

## Groupes suivis

| Groupe affiché       | Valeur API (`refine`)             | Exemple d'entité                              |
| -------------------- | --------------------------------- | --------------------------------------------- |
| Chasseurs Ardennais  | `Chasseurs Ardennais sans PMR`    | `sensor.parking_chasseurs_ardennais_places_disponibles` |
| Henry Busch          | `Busch`                           | `sensor.parking_henry_busch_places_disponibles` |
| Schalbert            | `Schalbert`                       | `sensor.parking_schalbert_places_disponibles`  |
| Grand Place          | `Grand Place sans PMR`            | `sensor.parking_grand_place_places_disponibles` |

> Les `entity_id` exacts dépendent de la langue de votre instance et sont
> visibles dans **Réglages → États**.

## Installation

### Via HACS (repo personnalisé)

1. HACS → en haut à droite ⋮ → **Intégrations personnalisés** → **Ajouter un
   repo** → `gofflotn/odwb`.
2. Chercher **ODWB Parkings** → **Installer**.
3. Redémarrer Home Assistant.

### Manuelle

Copier le dossier `custom_components/odwb` dans
`<config>/custom_components/odwb` puis redémarrer Home Assistant.

## Configuration

**Réglags → Intégrations → Ajouter une intégration → ODWB Parkings (Arlon)**

- **Groupes de parking** : cocher les parkings à suivre (les quatre par défaut).
- **Intervalle de mise à jour** : 30 s, 1 min, 5 min ou 10 min (60 s par
  défaut).

Pour modifier par la suite : intégration → **Options**. L'intégration ne
supporte qu'une seule entrée (instance unique) ; tous les groupes vivent dans
la même entrée.

## Capteurs

Un capteur `sensor` par groupe, avec :

| Propriété        | Signification                                              |
| ---------------- | ---------------------------------------------------------- |
| État             | Nombre de **places libres** (`12 places`)                   |
| `total`          | Total des places du groupe                                  |
| `occupied`       | Places occupées                                             |
| `occupancy_rate` | Taux d'occupation en % (0-100)                              |
| `data_timestamp` | Horodatage du dernier relevé de l'opérateur (UTC)           |
| `last_fetch`     | Moment où Home Assistant a interrogé l'API                  |

Chaque groupe est présenté comme un appareil (« Parking … ») avec un lien
direct vers la visualisation ODWB.

## Exemple de carte Lovelace

```yaml
type: entities
title: Parkings Arlon
entities:
  - entity: sensor.parking_chasseurs_ardennais_places_disponibles
  - entity: sensor.parking_henry_busch_places_disponibles
  - entity: sensor.parking_schalbert_places_disponibles
  - entity: sensor.parking_grand_place_places_disponibles
```

Jauge d'occupation :

```yaml
type: gauge
entity: sensor.parking_henry_busch_places_disponibles
max: 59
severity:
  green: 20
  yellow: 8
```

## Fonctionnement de l'API

```
GET https://www.odwb.be/api/records/1.0/search/
  ?dataset=shop-and-drive-kiss-and-ride-real-time
  &refine.jsondatas_refparkinggroup_value=<groupe>
  &rows=1
  &sort=-jsondatas_status_metadata_timestamp_value
  &facet=jsondatas_status_value
  &timezone=Europe/Brussels
  &lang=fr
```

- `nhits` → total des places du groupe ;
- `facet_groups[jsondatas_status_value]` → décompte `Libre` / `Occupé` ;
- premier record trié → horodatage du dernier relevé.

Aucune authentification n'est nécessaire (API ouverte ODS).

## Développement

```bash
python -m venv .venv && . .venv/bin/activate
pip install pytest ruff aiohttp
ruff check .
pytest                 # tests du client API (sans Home Assistant)
ODWB_LIVE=1 pytest      # inclut un test en conditions réelles
```

Le module `custom_components/odwb/api.py` est indépendant de Home Assistant :
il est testé isolément via le chargement de paquet décrit dans
`tests/conftest.py`.

## Licence

[MIT](LICENSE)
