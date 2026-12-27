"""The 8 MCP tools. The user ID comes only from the bearer token."""
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.server.auth import AccessToken, TokenVerifier
from fastmcp.server.dependencies import get_access_token
from typing_extensions import TypedDict

from app import auth, services


class Dish(TypedDict):
    dish_id: str
    name: str
    price: int
    veg_type: str
    spice_level: int
    allergens: list[str]
    eta_minutes: int
    restaurant_id: str
    restaurant: str


class Menu(TypedDict):
    restaurant_id: str
    restaurant: str
    is_open: bool
    dishes: list[Dish]


class Item(TypedDict):
    dish_id: str
    name: str
    price: int
    qty: int
    restaurant_id: str
    restaurant: str


class Cart(TypedDict):
    items: list[Item]
    total: int
    over_budget: bool


class Preview(Cart):
    confirmation_id: str
    needs_high_value_confirmation: bool


class Order(TypedDict):
    order_id: int
    status: str
    total: int
    items: list[Item]


class DbTokens(TokenVerifier):
    async def verify_token(self, token: str) -> AccessToken | None:
        uid = auth.user_for(token)
        return AccessToken(token=token, client_id=str(uid), scopes=[]) if uid else None


mcp = FastMCP("Twiggy", auth=DbTokens())


def run(fn, *args):
    try:
        return fn(int(get_access_token().client_id), *args)
    except services.Rejected as e:
        raise ToolError(str(e)) from e


@mcp.tool
async def search_restaurants(query: str = "", cuisine: str = "", restaurant: str = "",
                             veg_only: bool = False, max_price: int = 0, min_rating: float = 0,
                             max_eta: int = 0, min_spice: int = 0,
                             exclude_allergens: list[str] = []) -> list[Dish]:
    """Find dishes from open restaurants that are safe for this user. query matches dish names.
    min_spice is 0-5 (use 4 for spicy). 0 or empty means no filter."""
    return run(services.search, query, cuisine, restaurant, veg_only, max_price, min_rating,
               max_eta, min_spice, exclude_allergens)


@mcp.tool
async def get_menu(restaurant_id: str) -> Menu:
    """Menu of one restaurant, limited to dishes safe for this user."""
    return run(services.menu, restaurant_id)


@mcp.tool
async def add_to_cart(dish_id: str, qty: int = 1, replace_cart: bool = False,
                      exclude_allergens: list[str] = []) -> Cart:
    """Add qty of a dish (negative qty removes)."""
    return run(services.add_to_cart, dish_id, qty, replace_cart, exclude_allergens)


@mcp.tool
async def view_cart() -> Cart:
    """Show the cart."""
    return run(services.cart)


@mcp.tool
async def preview_order() -> Preview:
    """Price the cart and get a confirmation id (valid 5 minutes). Show it and wait for a yes."""
    return run(services.preview)


@mcp.tool
async def place_order(confirmation_id: str, confirm_high_value: bool = False) -> Order:
    """Place the previewed order, only after the user says yes."""
    return run(services.place, confirmation_id, confirm_high_value)


@mcp.tool
async def track_order(order_id: int = 0) -> Order:
    """Order status. 0 means the latest order."""
    return run(services.track, order_id)


@mcp.tool
async def cancel_order(order_id: int) -> Order:
    """Cancel an order that is not yet being prepared."""
    return run(services.cancel, order_id)
