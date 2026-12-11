"""DataUpdateCoordinator for eedomus."""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import EedomusApiError, EedomusClient
from .const import DOMAIN
from .mapping import coerce_number
from .values import extract_last_value, has_usable_value, merge_value_fields

_LOGGER = logging.getLogger(__name__)

# Avoid hammering the box when many peripherals are selected.
_CARACT_BATCH = 8

# Metadata kept across polls when periph.list omits them.
_KEEP_KEYS = (
    "name",
    "usage_id",
    "usage_name",
    "room_id",
    "room_name",
    "value_type",
    "parent_periph_id",
    "channel_id",
    "battery",
    "last_value",
    "last_value_text",
    "last_value_change",
    "value",
    "current_value",
    "val",
)


class EedomusCoordinator(DataUpdateCoordinator[dict[str, dict[str, Any]]]):
    """Poll selected eedomus peripherals and accept instant push updates."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: EedomusClient,
        selected_ids: list[str],
        scan_interval: int,
    ) -> None:
        interval = timedelta(seconds=scan_interval) if scan_interval > 0 else None
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=interval,
        )
        self.client = client
        self.selected_ids = {str(i) for i in selected_ids}
        self.peripherals: dict[str, dict[str, Any]] = {}
        self.webhook_id: str | None = None

    def set_selected_ids(self, selected_ids: list[str]) -> None:
        """Update the selection used by the next refresh."""
        self.selected_ids = {str(i) for i in selected_ids}

    def apply_state_update(
        self,
        periph_id: str | int,
        value: Any,
        **extras: Any,
    ) -> bool:
        """Apply an instant state change from webhook / optimistic command.

        Returns False if the peripheral is not in the user selection.
        """
        return self.apply_state_updates(
            [{"periph_id": periph_id, "value": value, **extras}]
        ) > 0

    def apply_state_updates(self, updates: list[dict[str, Any]]) -> int:
        """Apply many push updates in one coordinator write (eedomus bridge).

        Each item: periph_id + value, optional last_value_text / battery / …
        Returns how many selected peripherals were updated.
        """
        if not updates:
            return 0

        merged = dict(self.data or self.peripherals)
        applied = 0
        stamp = dt_util.now().strftime("%Y-%m-%d %H:%M:%S")

        for item in updates:
            pid = str(item.get("periph_id") or item.get("id") or "").strip()
            if not pid or pid not in self.selected_ids:
                continue
            if "value" not in item and "last_value" not in item and "val" not in item:
                continue
            value = item.get("value", item.get("last_value", item.get("val")))
            current = dict(merged.get(pid) or {"periph_id": pid})
            normalized = coerce_number(value)
            current["last_value"] = normalized if normalized is not None else value
            current["last_value_change"] = stamp
            for key in ("last_value_text", "battery", "value_text"):
                extra = item.get(key)
                if extra is not None:
                    current["last_value_text" if key == "value_text" else key] = extra
            merged[pid] = current
            applied += 1

        if applied:
            self.peripherals = merged
            self.async_set_updated_data(merged)
        return applied

    async def async_set_value(
        self,
        periph_id: str | int,
        value: str | int | float,
        *,
        optimistic: bool = True,
    ) -> None:
        """Send a command to eedomus and optionally update HA state immediately."""
        pid = str(periph_id)
        await self.client.async_set_value(pid, value)
        if optimistic:
            self.apply_state_update(pid, value)
        # Verify against the box shortly after (RF / Z-Wave ack latency).
        self.hass.async_create_task(self.async_refresh_periph(pid))

    async def async_refresh_periph(self, periph_id: str | int) -> None:
        """Refresh a single selected peripheral from the eedomus API."""
        pid = str(periph_id)
        if pid not in self.selected_ids:
            return
        try:
            caract = await self.client.async_get_caract(pid)
        except EedomusApiError as err:
            _LOGGER.warning("Could not refresh periph %s: %s", pid, err)
            return

        current = dict(
            (self.data or {}).get(pid)
            or self.peripherals.get(pid)
            or {"periph_id": pid}
        )
        current = merge_value_fields(current, caract)
        current["periph_id"] = pid
        value = extract_last_value(current)
        if value is not None:
            current["last_value"] = coerce_number(value)
        merged = dict(self.data or self.peripherals)
        merged[pid] = current
        self.peripherals = merged
        self.async_set_updated_data(merged)

    async def _async_enrich_caract(
        self, by_id: dict[str, dict[str, Any]], periph_ids: list[str]
    ) -> None:
        """Fetch periph.caract for the given ids and merge into by_id."""
        for offset in range(0, len(periph_ids), _CARACT_BATCH):
            batch = periph_ids[offset : offset + _CARACT_BATCH]
            try:
                caracts = await self.client.async_get_caracts(batch)
            except EedomusApiError as err:
                _LOGGER.warning(
                    "Batch caract failed (%s), falling back per id: %s",
                    ",".join(batch),
                    err,
                )
                caracts = {}
                results = await asyncio.gather(
                    *(self.client.async_get_caract(pid) for pid in batch),
                    return_exceptions=True,
                )
                for pid, result in zip(batch, results):
                    if isinstance(result, Exception):
                        _LOGGER.warning("Could not refresh periph %s: %s", pid, result)
                        continue
                    caracts[pid] = result

            for pid in batch:
                result = caracts.get(pid)
                if result is None:
                    _LOGGER.warning(
                        "No caract payload for periph %s — keeping previous value",
                        pid,
                    )
                    continue
                by_id[pid] = merge_value_fields(by_id.get(pid, {"periph_id": pid}), result)
                value = extract_last_value(by_id[pid])
                if value is not None:
                    by_id[pid]["last_value"] = coerce_number(value)
                _LOGGER.debug(
                    "eedomus caract %s last_value=%r usage=%s",
                    pid,
                    by_id[pid].get("last_value"),
                    by_id[pid].get("usage_name") or by_id[pid].get("usage_id"),
                )

    def _seed_from_previous(self, periph_id: str, list_row: dict[str, Any]) -> dict[str, Any]:
        """Start from previous live fields so a failed caract does not wipe state."""
        previous = (self.data or self.peripherals or {}).get(periph_id) or {}
        seeded: dict[str, Any] = {"periph_id": periph_id}
        for key in _KEEP_KEYS:
            if key in previous and previous[key] not in (None, ""):
                seeded[key] = previous[key]
        return merge_value_fields(seeded, list_row)

    async def _async_update_data(self) -> dict[str, dict[str, Any]]:
        try:
            peripherals = await self.client.async_get_peripherals()
        except EedomusApiError as err:
            raise UpdateFailed(str(err)) from err

        by_id: dict[str, dict[str, Any]] = {}
        for periph in peripherals:
            periph_id = str(periph.get("periph_id") or "")
            if not periph_id or periph_id not in self.selected_ids:
                continue
            by_id[periph_id] = self._seed_from_previous(periph_id, dict(periph))

        # Selected ids absent from list (renamed/hidden) — keep previous seed.
        for pid in self.selected_ids:
            if pid not in by_id:
                by_id[pid] = self._seed_from_previous(pid, {"periph_id": pid})

        # Always refresh live values via periph.caract.
        # periph.list often omits them or can carry a stale last_value — skipping
        # caract breaks numeric automations (ex. fin de cycle sèche-linge).
        to_refresh = list(by_id.keys())
        if to_refresh:
            _LOGGER.debug(
                "eedomus refreshing %s peripheral(s) via periph.caract", len(to_refresh)
            )
            await self._async_enrich_caract(by_id, to_refresh)

        still_empty = [
            pid for pid, data in by_id.items() if not has_usable_value(data)
        ]
        if still_empty:
            _LOGGER.warning(
                "eedomus peripherals still without value after caract: %s",
                ", ".join(still_empty[:20]),
            )

        self.peripherals = by_id
        return by_id
