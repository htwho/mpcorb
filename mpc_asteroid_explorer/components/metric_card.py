import reflex as rx


def metric_card(label: str, value) -> rx.Component:
    return rx.card(rx.text(label, color="gray"), rx.heading(value, size="6"), min_width="10rem", flex="1")
