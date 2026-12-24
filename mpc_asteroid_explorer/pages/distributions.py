import reflex as rx

from mpc_asteroid_explorer.components.distribution_plot import distribution_plot


def distributions() -> rx.Component:
    return rx.vstack(rx.heading("Distribution Analysis", size="7"), distribution_plot(),
                     width="100%", padding="2rem", align="stretch")
