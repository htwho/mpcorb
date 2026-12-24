import reflex as rx

from mpc_asteroid_explorer.state import MPCState


def status_card() -> rx.Component:
    return rx.card(
        rx.vstack(
            rx.hstack(rx.badge(MPCState.download_status), rx.text(MPCState.status_message)),
            rx.progress(value=MPCState.progress_percent, width="100%"),
            rx.cond(MPCState.error_message != "", rx.callout(MPCState.error_message, color_scheme="red")),
            align="stretch",
        ), width="100%",
    )
