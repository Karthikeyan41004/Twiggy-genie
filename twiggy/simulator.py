"""Configurable background order-status simulator."""

from __future__ import annotations

import asyncio
import logging

from twiggy.config import get_settings
from twiggy.core import advance_order_status, parse_iso, utc_now
from twiggy.db import get_connection

logger = logging.getLogger(__name__)


async def run_order_simulator(stop_event: asyncio.Event, db_path: str | None = None) -> None:
    """Periodically advance active orders through PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED."""
    settings = get_settings()
    if not settings.order_sim_auto_advance or settings.order_sim_step_seconds <= 0:
        logger.info("Order simulator auto-advance is disabled.")
        return

    poll_interval = max(1.0, min(5.0, settings.order_sim_step_seconds / 2))
    target_db = db_path or settings.database_path

    while not stop_event.is_set():
        try:
            with get_connection(target_db) as conn:
                rows = conn.execute(
                    "SELECT id, status, updated_at FROM orders WHERE status NOT IN ('DELIVERED', 'CANCELLED')"
                ).fetchall()
            now = utc_now()
            for row in rows:
                elapsed = (now - parse_iso(row["updated_at"])).total_seconds()
                if elapsed >= settings.order_sim_step_seconds:
                    advance_order_status(row["id"], db_path=target_db)
        except Exception as exc:
            logger.warning("Order simulator tick failed: %s", exc)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=poll_interval)
        except asyncio.TimeoutError:
            continue
