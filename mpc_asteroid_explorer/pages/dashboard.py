import reflex as rx

from mpc_asteroid_explorer.components.distribution_plot import distribution_plot
from mpc_asteroid_explorer.components.metric_card import metric_card
from mpc_asteroid_explorer.components.status_card import status_card
from mpc_asteroid_explorer.state import MPCState


def dashboard() -> rx.Component:
    return rx.vstack(
        rx.heading("Dashboard", size="7"), status_card(),
        rx.flex(metric_card("Total objects", MPCState.total_objects),
                metric_card("Numbered", MPCState.numbered_objects),
                metric_card("Unnumbered", MPCState.unnumbered_objects),
                metric_card("Valid orbits", MPCState.valid_objects),
                metric_card("Hilda", MPCState.hilda_count),
                metric_card("Jupiter Trojans", MPCState.trojan_count),
                gap="3", wrap="wrap", width="100%"),
        distribution_plot(), width="100%", padding="2rem", align="stretch",
    )
