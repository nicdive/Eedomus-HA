# eedomus pour Home Assistant

Intégration custom qui remonte **uniquement les capteurs et actionneurs que vous sélectionnez** depuis votre box eedomus — idéale pour garder eedomus comme **passerelle Z-Wave / RFX** tout en pilotant la maison depuis Home Assistant.

## Fonctionnalités

- Config Flow UI (pas de YAML obligatoire)
- Connexion cloud (`api.eedomus.com`) **ou** locale (`IP_DE_LA_BOX`)
- **Multi-sélection** des périphériques à l’installation
- Re-sélection à tout moment via **Configurer** (options)
- Mapping automatique vers :
  - `sensor` (température, humidité, lux, puissance, énergie…)
  - `binary_sensor` (mouvement, fumée, inondation, ouverture…)
  - `switch` / `light` / `cover`
- **Pont push léger** : un script eedomus unique → webhook HA (sans règle par appareil)
- Polling de secours configurable (`0` = push seul, sinon 5 s → 15 min)
- Commandes actionneurs avec **mise à jour optimiste** (l’UI HA réagit tout de suite)

## Installation

### Manuelle

1. Copiez le dossier `custom_components/eedomus` dans la config Home Assistant :
   ```
   /config/custom_components/eedomus/
   ```
2. Redémarrez Home Assistant
3. **Réglages → Appareils et services → Ajouter une intégration → eedomus**

### HACS

1. Ajoutez ce dépôt en dépôt personnalisé (catégorie *Integration*)
2. Installez **eedomus**
3. Redémarrez, puis ajoutez l’intégration

## Configuration

1. **Hôte API**
   - Local recommandé : `192.168.x.x` (IP de la box)
   - Cloud : `api.eedomus.com`
2. **Identifiant / mot de passe API**  
   Dans eedomus : *Configuration → Mon compte → API utilisateur*
3. Choisissez les périphériques à importer dans la liste
4. **Polling** : `5` s par défaut (API **locale** recommandée). C’est le meilleur rapport réactivité / simplicité sans règles eedomus.

Pour modifier la sélection / voir l’URL webhook : ouvrir l’intégration → **Configurer**.

## Réactivité (eedomus → HA)

eedomus **n’a pas** de flux d’événements global. Sans règle par appareil, on ne peut pas faire du vrai temps réel : on poll.

| Méthode | Latence typique | Réglage |
| --- | --- | --- |
| **Poll HA local 2–5 s** (recommandé) | 2–5 s | Hôte = IP box, polling = `2` à `5` |
| Pont script + HTTP eedomus | ≥ **1 min** | Le polling HTTP eedomus est en **minutes** |
| Règle « valeur change » → webhook | quasi instantané | 1 règle / périphique (plus lourd) |
| Commande **depuis HA** | immédiat | déjà géré (optimiste) |

### Réglage recommandé (passerelle Z-Wave)

1. Hôte API = **IP locale** de la box (pas le cloud)
2. Polling = **2** ou **5** secondes
3. Pas besoin de script ni de règles pour un rendu quasi temps réel

### Pont script (optionnel)

Fichier [`eedomus_scripts/ha_push_bridge.php`](eedomus_scripts/ha_push_bridge.php) : utile si vous voulez pousser des deltas vers le webhook, mais l’horloge HTTP eedomus ne descend en pratique qu’à la **minute**. Pour la réactivité, le poll HA local reste meilleur.

Webhook (Configurer dans HA) :

```text
http://IP_HOME_ASSISTANT:8123/api/webhook/xxxxxxxx
```

Réservé au **réseau local** (`local_only`).

## Identifiants API

Ne partagez jamais votre `api_secret`. Préférez l’API locale. Ne publiez pas l’ID du webhook.

## Limites

- Pas encore de climate / fil pilote / scènes dédiés (les usages non mappés tombent en `sensor`)
- RGBW avancé non géré (lampe dimmable 0–100 %)
- La réactivité eedomus→HA repose sur le pont script (ou un poll court)

Si vous avez besoin d’un usage_id précis non reconnu, ouvrez une issue avec un extrait anonymisé de `periph.list`.

## Licence

MIT
