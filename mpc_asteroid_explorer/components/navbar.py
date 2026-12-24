import reflex as rx


def navbar() -> rx.Component:
    links = [("Dashboard", "/"), ("Explorer", "/explorer"), ("Distributions", "/distributions"),
             ("Object Detail", "/object-detail"), ("Data", "/data-management")]
    return rx.hstack(
        rx.heading("MPC Asteroid Explorer", size="5"),
        rx.spacer(),
        *[rx.link(label, href=href) for label, href in links],
        position="sticky", top="0", z_index="10", width="100%", padding="1rem 2rem",
        background="var(--gray-2)", border_bottom="1px solid var(--gray-5)",
    )
