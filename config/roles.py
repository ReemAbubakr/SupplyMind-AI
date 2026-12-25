"""The roles the dashboard and the API can tailor results to. A role selects content; it is not a permission."""

ROLES = {
    "planner": "Inventory Planner",
    "finance": "Procurement & Finance",
    "growth": "Account & Growth Manager",
    "mlops": "MLOps / Data Lead",
}
DEFAULT_ROLE = "planner"

# Names used by earlier dashboard links (?view=buyer)
ROLE_ALIASES = {"operations": "planner", "warehouse": "planner", "buyer": "finance", "sales": "growth"}


def resolve_role(name: str | None) -> str:
    """A valid role for any input: aliases are translated, anything unknown becomes the default."""
    name = ROLE_ALIASES.get(str(name).lower(), str(name).lower())
    return name if name in ROLES else DEFAULT_ROLE
