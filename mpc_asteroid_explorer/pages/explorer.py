import reflex as rx

from mpc_asteroid_explorer.components.asteroid_table import asteroid_table
from mpc_asteroid_explorer.components.filter_panel import filter_panel


def explorer() -> rx.Component:
    return rx.vstack(
        rx.heading("Asteroid Explorer", size="7"),
        rx.grid(filter_panel(), rx.card(asteroid_table()), columns=rx.breakpoints(initial="1", lg="4"),
                gap="4", width="100%"),
        width="100%", padding="2rem", align="stretch",
    )
