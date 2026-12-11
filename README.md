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
4. **Polling de secours** : `60` s par défaut. Avec le **pont script** ci-dessous, vous pouvez passer à `0`.

Pour modifier la sélection / voir l’URL webhook : ouvrir l’intégration → **Configurer**.

## Réactivité sans règle par appareil (recommandé)

eedomus ne pousse pas les états tout seul. Le plus simple : **un script + un actionneur HTTP** qui surveillent tous vos périphériques HA et n’envoient que les changements.

### 1. URL webhook

HA → eedomus → **Configurer** → copier l’URL :

```text
http://IP_HOME_ASSISTANT:8123/api/webhook/xxxxxxxx
```

### 2. Script sur la box

1. Ouvrir `http://IP_EEDOMUS/script/`
2. Téléverser [`eedomus_scripts/ha_push_bridge.php`](eedomus_scripts/ha_push_bridge.php)
3. Tester :
   ```text
   http://IP_EEDOMUS/script/?exec=ha_push_bridge.php&ha=http://IP_HA:8123/api/webhook/VOTRE_ID&ids=111,222,333
   ```
   `ids` = codes API des périphériques sélectionnés dans HA (virgules). Mémorisés ensuite.

### 3. Actionneur HTTP (horloge)

Créer un **Actionneur HTTP** dont la *requête de mise à jour* (capteur HTTP intégré) appelle le script toutes les **5–10 s** :

```text
http://localhost/script/?exec=ha_push_bridge.php&ha=http://IP_HA:8123/api/webhook/VOTRE_ID&ids=111,222,333
```

XPath exemple : `//changed` — le script renvoie du XML (`changed` / `watched`).

Dans HA, poll de secours à `0` ou `60`. Latence typique ≈ période du script.

### Variante ultra-simple (sans script)

Un actionneur HTTP qui GET périodiquement :

```text
http://IP_HA:8123/api/webhook/VOTRE_ID?action=refresh
```

HA relit alors toute la sélection via l’API locale. Un peu plus lourd, zéro PHP.

### Commandes depuis HA

Interrupteurs / lumières / volets : ordre envoyé à eedomus + état HA **immédiat** (optimiste).

Le webhook n’accepte que le **réseau local** (`local_only`).

## Identifiants API

Ne partagez jamais votre `api_secret`. Préférez l’API locale. Ne publiez pas l’ID du webhook.

## Limites

- Pas encore de climate / fil pilote / scènes dédiés (les usages non mappés tombent en `sensor`)
- RGBW avancé non géré (lampe dimmable 0–100 %)
- La réactivité eedomus→HA repose sur le pont script (ou un poll court)

Si vous avez besoin d’un usage_id précis non reconnu, ouvrez une issue avec un extrait anonymisé de `periph.list`.

## Licence

MIT
