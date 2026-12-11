<?php
/**
 * ha_push_bridge.php — pont leger eedomus -> Home Assistant (eedomus-HA)
 *
 * Un seul script, zero regle par peripherique.
 * Detecte les changements de valeur et POST un batch JSON au webhook HA.
 *
 * Installation:
 *   1. Box eedomus -> http://IP_BOX/script/ -> telecharger ce fichier
 *   2. Creer un Actionneur HTTP dont la "Requete de mise a jour" appelle:
 *      http://localhost/script/?exec=ha_push_bridge.php&ha=HTTP://IP_HA:8123/api/webhook/VOTRE_ID&ids=111,222,333
 *      Frequence: 5 a 10 secondes (capteur HTTP integre a l'actionneur)
 *   3. Dans HA: poll eedomus a 0 ou 60s (secours). Les ids = ceux selectionnes dans l'integration.
 *
 * Args:
 *   ha   (obligatoire) URL complete du webhook HA
 *   ids  (optionnel)  codes API separes par des virgules ; mémorisé si fourni
 *   force (optionnel) 1 = renvoyer toutes les valeurs meme sans changement
 */

$ha = trim(getArg('ha', true));
$ids_arg = trim(getArg('ids', false, ''));
$force = trim(getArg('force', false, '0'));

if ($ids_arg !== '' && $ids_arg !== ' ') {
  saveVariable('ha_ids', $ids_arg);
} else {
  $stored = loadVariable('ha_ids');
  if ($stored) {
    $ids_arg = $stored;
  }
}

$ids = array();
if ($ids_arg !== '' && $ids_arg !== ' ') {
  $parts = explode(',', $ids_arg);
  foreach ($parts as $p) {
    $p = trim($p);
    if ($p !== '') {
      $ids[] = $p;
    }
  }
} else {
  $list = getPeriphList();
  if (is_array($list)) {
    foreach ($list as $row) {
      if (isset($row['periph_id'])) {
        $ids[] = strval($row['periph_id']);
      }
    }
  }
}

$cache_raw = loadVariable('ha_cache');
$cache = array();
if ($cache_raw) {
  $chunks = explode(';', $cache_raw);
  foreach ($chunks as $chunk) {
    if ($chunk === '') {
      continue;
    }
    $kv = explode('=', $chunk, 2);
    if (count($kv) < 2) {
      continue;
    }
    $vc = explode('|', $kv[1], 2);
    $cache[$kv[0]] = array(
      'v' => $vc[0],
      'c' => isset($vc[1]) ? $vc[1] : '',
    );
  }
}

$states = array();
foreach ($ids as $id) {
  $info = getValue($id, true);
  if (!$info || !isset($info['value'])) {
    continue;
  }
  $val = strval($info['value']);
  $change = isset($info['change']) ? strval($info['change']) : '';
  $old = isset($cache[$id]) ? $cache[$id] : null;
  $changed = ($force === '1')
    || ($old === null)
    || (strval($old['v']) !== $val)
    || (strval($old['c']) !== $change);

  if ($changed) {
    $item = '{"periph_id":"' . $id . '","value":"' . sdk_json_escape($val) . '"';
    if (isset($info['value_text']) && strval($info['value_text']) !== '') {
      $item .= ',"last_value_text":"' . sdk_json_escape(strval($info['value_text'])) . '"';
    }
    $item .= '}';
    $states[] = $item;
  }
  $cache[$id] = array('v' => $val, 'c' => $change);
}

$cache_parts = array();
foreach ($cache as $cid => $row) {
  $safe_v = str_replace(array(';', '|', '='), '', strval($row['v']));
  $safe_c = str_replace(array(';', '|', '='), '', strval($row['c']));
  $cache_parts[] = $cid . '=' . $safe_v . '|' . $safe_c;
}
saveVariable('ha_cache', implode(';', $cache_parts));

$sent = 0;
if (count($states) > 0) {
  $body = '{"action":"states","states":[' . implode(',', $states) . ']}';
  $headers = array('Content-Type: application/json');
  httpQuery($ha, 'POST', $body, null, $headers, false, true);
  $sent = count($states);
}

sdk_header('text/xml');
echo '<response><changed>' . $sent . '</changed><watched>' . count($ids) . '</watched></response>';

function sdk_json_escape($text) {
  $text = str_replace('\\', '\\\\', $text);
  $text = str_replace('"', '\\"', $text);
  $text = str_replace("\r", '\\r', $text);
  $text = str_replace("\n", '\\n', $text);
  $text = str_replace("\t", '\\t', $text);
  return $text;
}
