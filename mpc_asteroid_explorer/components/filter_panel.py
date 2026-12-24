import reflex as rx

from mpc_asteroid_explorer.state import MPCState


def number_filter(label: str, low, high, set_low, set_high) -> rx.Component:
    return rx.vstack(
        rx.text(label, weight="medium"),
        rx.hstack(rx.input(placeholder="Min", value=low, on_change=set_low, type="number"),
                  rx.input(placeholder="Max", value=high, on_change=set_high, type="number")),
        width="100%",
    )


def filter_panel() -> rx.Component:
    return rx.card(
        rx.vstack(
            rx.heading("Filters", size="4"),
            rx.input(placeholder="Name or designation", value=MPCState.search_query,
                     on_change=MPCState.set_search_query),
            rx.select(["All", "Numbered", "Unnumbered"], value=MPCState.object_scope,
                      on_change=MPCState.set_object_scope),
            rx.select(["All", "Hilda", "Jupiter Trojan", "Other", "Unknown"],
                      value=MPCState.selected_orbit_class, on_change=MPCState.set_selected_orbit_class),
            number_filter("Semimajor axis (a)", MPCState.a_min, MPCState.a_max,
                          MPCState.set_a_min, MPCState.set_a_max),
            number_filter("Eccentricity (e)", MPCState.e_min, MPCState.e_max,
                          MPCState.set_e_min, MPCState.set_e_max),
            number_filter("Inclination (i)", MPCState.i_min, MPCState.i_max,
                          MPCState.set_i_min, MPCState.set_i_max),
            rx.checkbox("Valid orbit only", checked=MPCState.valid_only,
                        on_change=MPCState.set_valid_only),
            rx.checkbox("Named objects only", checked=MPCState.named_only,
                        on_change=MPCState.set_named_only),
            rx.hstack(rx.button("Apply Filters", on_click=MPCState.apply_filters),
                      rx.button("Reset", on_click=MPCState.reset_filters, variant="soft")),
            rx.button("Download Filtered CSV", on_click=MPCState.export_csv, width="100%"),
            align="stretch",
        ), width="100%",
    )
