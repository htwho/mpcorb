import reflex as rx

from mpc_asteroid_explorer.components.navbar import navbar
from mpc_asteroid_explorer.pages.dashboard import dashboard
from mpc_asteroid_explorer.pages.data_management import data_management
from mpc_asteroid_explorer.pages.distributions import distributions
from mpc_asteroid_explorer.pages.explorer import explorer
from mpc_asteroid_explorer.pages.object_detail import object_detail
from mpc_asteroid_explorer.state import MPCState


def layout(content: rx.Component) -> rx.Component:
    return rx.box(navbar(), content, min_height="100vh", background="var(--gray-1)")


app = rx.App(theme=rx.theme(appearance="inherit", accent_color="indigo"))
app.add_page(lambda: layout(dashboard()), route="/", title="MPC Asteroid Explorer",
             on_load=MPCState.initialize)
app.add_page(lambda: layout(explorer()), route="/explorer", on_load=MPCState.initialize)
app.add_page(lambda: layout(distributions()), route="/distributions", on_load=MPCState.initialize)
app.add_page(lambda: layout(object_detail()), route="/object-detail")
app.add_page(lambda: layout(data_management()), route="/data-management", on_load=MPCState.initialize)
