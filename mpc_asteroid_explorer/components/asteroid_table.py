import reflex as rx

from mpc_asteroid_explorer.state import MPCState, TABLE_COLUMNS


def asteroid_table() -> rx.Component:
    return rx.vstack(
        rx.text("Filtered objects: ", MPCState.filtered_objects),
        rx.scroll_area(
            rx.table.root(
                rx.table.header(rx.table.row(*[rx.table.column_header_cell(c) for c in TABLE_COLUMNS])),
                rx.table.body(
                    rx.foreach(
                        MPCState.rows,
                        lambda row: rx.table.row(
                            *[rx.table.cell(row[column]) for column in TABLE_COLUMNS],
                            on_click=lambda: MPCState.choose_object(row["object_id"]),
                            cursor="pointer",
                        ),
                    )
                ), variant="surface",
            ), type="always", scrollbars="horizontal", width="100%",
        ),
        rx.hstack(
            rx.button("Previous", on_click=MPCState.previous_page),
            rx.text("Page ", MPCState.current_page, " / ", MPCState.total_pages),
            rx.button("Next", on_click=MPCState.next_page),
            rx.select(["25", "50", "100"], value=MPCState.page_size.to_string(),
                      on_change=MPCState.set_page_size),
        ), justify="center",
        width="100%", align="stretch",
    )
