import reflex as rx

from mpc_asteroid_explorer.state import MPCState


def distribution_plot() -> rx.Component:
    variables = ["a", "e", "i", "q", "Q", "H"]
    return rx.card(
        rx.vstack(
            rx.hstack(
                rx.text("X"), rx.select(variables, value=MPCState.plot_x, on_change=MPCState.set_plot_x),
                rx.text("Y"), rx.select(variables, value=MPCState.plot_y, on_change=MPCState.set_plot_y),
                rx.select(["Scatter", "Density"], value=MPCState.plot_mode, on_change=MPCState.set_plot_mode),
            ),
            rx.plotly(data=MPCState.distribution_figure, width="100%", height="620px"),
            rx.text("Scatter plots use reproducible sampling with a maximum of 20,000 points.", color="gray"),
            align="stretch",
        ), width="100%",
    )
