import reflex as rx

from mpc_asteroid_explorer.components.asteroid_detail import asteroid_detail


def object_detail() -> rx.Component:
    return rx.vstack(rx.heading("Object Detail", size="7"), asteroid_detail(),
                     width="100%", padding="2rem", align="stretch")
