from __future__ import annotations

import asyncio
import logging
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import reflex as rx

from mpc_asteroid_explorer.config import (
    GZIP_PATH, LOG_PATH, METADATA_PATH, MPCORB_URL, PARQUET_PATH, RAW_PATH,
)
from mpc_asteroid_explorer.services.analysis import Query, filter_asteroids, page, summary
from mpc_asteroid_explorer.services.cache import read_metadata, write_metadata, write_parquet_atomic
from mpc_asteroid_explorer.services.downloader import decompress_gzip, download_file, remote_info
from mpc_asteroid_explorer.services.parser import parse_mpcorb
from mpc_asteroid_explorer.services.store import get_frame, replace_frame, update_lock

logging.basicConfig(filename=LOG_PATH, level=logging.INFO)
TABLE_COLUMNS = ["name", "designation", "a", "e", "i", "q", "Q", "H", "nobs", "nopp",
                 "last_observation", "orbit_class", "flag"]


class MPCState(rx.State):
    download_status: str = "Idle"
    progress_percent: int = 0
    status_message: str = "Load local data or download the latest MPCORB dataset."
    error_message: str = ""
    metadata: dict[str, Any] = {}
    total_objects: int = 0
    filtered_objects: int = 0
    numbered_objects: int = 0
    unnumbered_objects: int = 0
    valid_objects: int = 0
    hilda_count: int = 0
    trojan_count: int = 0
    current_page: int = 1
    page_size: int = 25
    total_pages: int = 1
    sort_by: str = "designation"
    sort_ascending: bool = True
    search_query: str = ""
    object_scope: str = "All"
    selected_orbit_class: str = "All"
    valid_only: bool = False
    named_only: bool = False
    a_min: str = ""
    a_max: str = ""
    e_min: str = ""
    e_max: str = ""
    i_min: str = ""
    i_max: str = ""
    rows: list[dict[str, str]] = []
    selected_object: dict[str, str] = {}
    plot_x: str = "a"
    plot_y: str = "e"
    plot_limit: int = 20000
    plot_mode: str = "Scatter"

    @rx.event
    def set_search_query(self, value: str): self.search_query = value
    @rx.event
    def set_object_scope(self, value: str): self.object_scope = value
    @rx.event
    def set_selected_orbit_class(self, value: str): self.selected_orbit_class = value
    @rx.event
    def set_valid_only(self, value: bool): self.valid_only = value
    @rx.event
    def set_named_only(self, value: bool): self.named_only = value
    @rx.event
    def set_a_min(self, value: str): self.a_min = value
    @rx.event
    def set_a_max(self, value: str): self.a_max = value
    @rx.event
    def set_e_min(self, value: str): self.e_min = value
    @rx.event
    def set_e_max(self, value: str): self.e_max = value
    @rx.event
    def set_i_min(self, value: str): self.i_min = value
    @rx.event
    def set_i_max(self, value: str): self.i_max = value
    @rx.event
    def set_page_size(self, value: str):
        self.page_size, self.current_page = int(value), 1
        self.apply_filters()
    @rx.event
    def set_plot_x(self, value: str): self.plot_x = value
    @rx.event
    def set_plot_y(self, value: str): self.plot_y = value
    @rx.event
    def set_plot_mode(self, value: str): self.plot_mode = value

    def _number(self, value: str) -> float | None:
        return float(value) if value.strip() else None

    def _query(self) -> Query:
        return Query(self.search_query, self.object_scope, self.selected_orbit_class,
                     self.valid_only, self.named_only, self._number(self.a_min),
                     self._number(self.a_max), self._number(self.e_min),
                     self._number(self.e_max), self._number(self.i_min), self._number(self.i_max))

    def _refresh_summary(self, frame: pd.DataFrame) -> None:
        stats = summary(frame)
        self.total_objects, self.numbered_objects = stats["total"], stats["numbered"]
        self.unnumbered_objects, self.valid_objects = stats["unnumbered"], stats["valid"]
        self.hilda_count, self.trojan_count = stats["hilda"], stats["trojan"]

    def _format_rows(self, frame: pd.DataFrame) -> list[dict[str, str]]:
        result: list[dict[str, str]] = []
        for _, row in frame[TABLE_COLUMNS + ["object_id"]].iterrows():
            item: dict[str, str] = {}
            for key in TABLE_COLUMNS + ["object_id"]:
                value = row[key]
                if pd.isna(value):
                    item[key] = "—"
                elif key in {"a", "e", "q", "Q"}:
                    item[key] = f"{float(value):.6f}"
                elif key == "i":
                    item[key] = f"{float(value):.4f}"
                elif key == "H":
                    item[key] = f"{float(value):.2f}"
                else:
                    item[key] = str(value)
            result.append(item)
        return result

    @rx.event
    def initialize(self):
        self.metadata = read_metadata(METADATA_PATH)
        if PARQUET_PATH.exists():
            try:
                frame = get_frame()
                self._refresh_summary(frame)
                self.download_status = "Ready"
                self.status_message = "Parquet cache loaded."
                self.apply_filters()
            except Exception as exc:
                self.error_message = f"The local cache could not be loaded: {exc}"
                self.download_status = "Failed"
        elif RAW_PATH.exists():
            self.status_message = "Local MPCORB.DAT found. Select Rebuild Cache."

    @rx.event
    def apply_filters(self):
        try:
            query = self._query()
            for column in ("a", "e", "i"):
                low, high = getattr(query, f"{column}_min"), getattr(query, f"{column}_max")
                if low is not None and high is not None and low > high:
                    raise ValueError(f"{column} minimum cannot exceed maximum")
            filtered = filter_asteroids(get_frame(), query)
            current, count = page(filtered, self.current_page, self.page_size,
                                  self.sort_by, self.sort_ascending)
            self.filtered_objects = count
            self.total_pages = max(1, math.ceil(count / self.page_size))
            if self.current_page > self.total_pages:
                self.current_page = self.total_pages
                current, _ = page(filtered, self.current_page, self.page_size,
                                  self.sort_by, self.sort_ascending)
            self.rows = self._format_rows(current)
            self.error_message = ""
        except Exception as exc:
            self.error_message = str(exc)

    @rx.event
    def reset_filters(self):
        self.search_query = self.a_min = self.a_max = self.e_min = self.e_max = self.i_min = self.i_max = ""
        self.object_scope = self.selected_orbit_class = "All"
        self.valid_only = self.named_only = False
        self.current_page = 1
        self.apply_filters()

    @rx.event
    def next_page(self):
        if self.current_page < self.total_pages:
            self.current_page += 1
            self.apply_filters()

    @rx.event
    def previous_page(self):
        if self.current_page > 1:
            self.current_page -= 1
            self.apply_filters()

    @rx.event
    def choose_object(self, object_id: str):
        matches = get_frame().loc[get_frame()["object_id"].eq(object_id)]
        if not matches.empty:
            row = matches.iloc[0]
            self.selected_object = {
                key: ("—" if pd.isna(value) else str(value)) for key, value in row.items()
            }

    @rx.event(background=True)
    async def rebuild_cache(self):
        if not update_lock().acquire(blocking=False):
            async with self:
                self.error_message = "A data update is already running."
            return
        try:
            async with self:
                self.download_status, self.status_message = "Parsing", "Parsing local MPCORB data…"
                self.progress_percent, self.error_message = 10, ""
            frame, report = await asyncio.to_thread(parse_mpcorb, RAW_PATH)
            async with self:
                self.download_status, self.status_message = "Building cache", "Writing Parquet cache…"
                self.progress_percent = 75
            await asyncio.to_thread(write_parquet_atomic, frame, PARQUET_PATH)
            replace_frame(frame)
            meta = {"source": MPCORB_URL, "updated_at": datetime.now(timezone.utc).isoformat(),
                    "raw_file_size": RAW_PATH.stat().st_size, "parquet_file_size": PARQUET_PATH.stat().st_size,
                    **report.to_dict()}
            await asyncio.to_thread(write_metadata, meta, METADATA_PATH)
            async with self:
                self.metadata = meta
                self._refresh_summary(frame)
                self.download_status, self.status_message = "Ready", "Cache built successfully."
                self.progress_percent = 100
                self.apply_filters()
        except Exception as exc:
            logging.exception("Cache rebuild failed")
            async with self:
                self.download_status, self.error_message = "Failed", f"Cache rebuild failed: {exc}"
        finally:
            update_lock().release()

    @rx.event(background=True)
    async def download_latest(self):
        if not update_lock().acquire(blocking=False):
            async with self:
                self.error_message = "A data update is already running."
            return
        try:
            async with self:
                self.download_status, self.status_message = "Downloading", "Downloading MPCORB.DAT.gz…"
                self.progress_percent, self.error_message = 1, ""
            report = await asyncio.to_thread(download_file, MPCORB_URL, GZIP_PATH)
            async with self:
                self.download_status, self.status_message = "Decompressing", "Validating and decompressing gzip…"
                self.progress_percent = 45
            raw_size = await asyncio.to_thread(decompress_gzip, GZIP_PATH, RAW_PATH)
            async with self:
                self.download_status, self.status_message = "Parsing", "Parsing MPCORB records…"
                self.progress_percent = 55
            frame, parsed = await asyncio.to_thread(parse_mpcorb, RAW_PATH)
            async with self:
                self.download_status, self.status_message = "Building cache", "Building new Parquet cache…"
                self.progress_percent = 82
            await asyncio.to_thread(write_parquet_atomic, frame, PARQUET_PATH)
            replace_frame(frame)
            meta = {"source": MPCORB_URL, **report.__dict__, "decompressed_bytes": raw_size,
                    "parquet_file_size": PARQUET_PATH.stat().st_size, **parsed.to_dict()}
            await asyncio.to_thread(write_metadata, meta, METADATA_PATH)
            async with self:
                self.metadata = meta
                self._refresh_summary(frame)
                self.download_status, self.status_message = "Ready", "Latest MPC data is ready."
                self.progress_percent = 100
                self.apply_filters()
        except Exception as exc:
            logging.exception("Data update failed")
            async with self:
                self.download_status, self.error_message = "Failed", f"Data update failed: {exc}"
        finally:
            update_lock().release()

    @rx.event
    def check_update(self):
        try:
            info = remote_info(MPCORB_URL)
            self.status_message = f"Remote file: {info}"
        except Exception as exc:
            self.error_message = f"Could not check remote data: {exc}"

    @rx.event
    def export_csv(self):
        frame = filter_asteroids(get_frame(), self._query())
        path = Path("assets/exports/mpcorb_filtered.csv")
        frame.to_csv(path, index=False)
        return rx.download(url="/exports/mpcorb_filtered.csv", filename="mpcorb_filtered.csv")

    @rx.var(cache=False)
    def distribution_figure(self) -> go.Figure:
        try:
            frame = filter_asteroids(get_frame(), self._query())
            sampled = frame.sample(min(len(frame), self.plot_limit), random_state=42) if len(frame) else frame
            if self.plot_mode == "Density":
                return px.density_heatmap(sampled, x=self.plot_x, y=self.plot_y,
                                          title=f"{self.plot_x} vs {self.plot_y} density")
            return px.scatter(sampled, x=self.plot_x, y=self.plot_y, color="orbit_class",
                              hover_name="name", custom_data=["object_id"],
                              title=f"{self.plot_x} vs {self.plot_y} ({len(sampled):,} points)")
        except Exception:
            return px.scatter(title="Build or load the dataset to view distributions")
