import reflex as rx

from mpc_asteroid_explorer.components.status_card import status_card
from mpc_asteroid_explorer.config import MPCORB_URL, PARQUET_PATH, RAW_PATH
from mpc_asteroid_explorer.state import MPCState


def data_management() -> rx.Component:
    return rx.vstack(
        rx.heading("Data Management", size="7"), status_card(),
        rx.card(
            rx.data_list.root(
                rx.data_list.item(rx.data_list.label("Source"), rx.data_list.value(MPCORB_URL)),
                rx.data_list.item(rx.data_list.label("Raw file"), rx.data_list.value(str(RAW_PATH))),
                rx.data_list.item(rx.data_list.label("Parquet cache"), rx.data_list.value(str(PARQUET_PATH))),
                rx.data_list.item(rx.data_list.label("Parsed rows"),
                                  rx.data_list.value(MPCState.metadata["parsed_rows"].to_string())),
                rx.data_list.item(rx.data_list.label("Failed rows"),
                                  rx.data_list.value(MPCState.metadata["failed_rows"].to_string())),
                rx.data_list.item(rx.data_list.label("Invalid orbits"),
                                  rx.data_list.value(MPCState.metadata["invalid_orbits"].to_string())),
            ), width="100%",
        ),
        rx.hstack(rx.button("Check for Update", on_click=MPCState.check_update),
                  rx.button("Download Latest Data", on_click=MPCState.download_latest),
                  rx.button("Reparse Local File", on_click=MPCState.rebuild_cache)),
        rx.callout("Cache deletion is intentionally not exposed without a confirmation dialog. Rebuilds are atomic."),
        width="100%", padding="2rem", align="stretch",
    )
