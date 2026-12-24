import reflex as rx

from mpc_asteroid_explorer.state import MPCState

DETAIL_FIELDS = ["name", "designation", "H", "G", "epoch", "a", "e", "i", "node", "peri", "M", "n",
                 "q", "Q", "orbital_period_year", "nobs", "nopp", "uncertainty", "reference",
                 "flag", "orbit_class", "last_observation"]


def asteroid_detail() -> rx.Component:
    return rx.cond(
        MPCState.selected_object.length() > 0,
        rx.card(
            rx.heading("Selected object", size="5"),
            rx.grid(
                *[rx.vstack(rx.text(field, color="gray"), rx.text(MPCState.selected_object[field]),
                            align="start") for field in DETAIL_FIELDS],
                columns=rx.breakpoints(initial="1", sm="2", lg="4"), gap="4",
            ), width="100%",
        ),
        rx.callout("Select an object in the Explorer table to view its orbital record."),
    )
