"""The research material: a fictional company deciding whether to change couriers.

Each specialist's tools reach only its own part of the material.
"""

from aiprep import tool

RATES = {
    "northpost": {"base_per_parcel": 6.20, "fuel_surcharge_pct": 4, "volume_discount_pct": 0},
    "swiftship": {"base_per_parcel": 5.10, "fuel_surcharge_pct": 18, "volume_discount_pct": 5},
}
MONTHLY_PARCELS = 12_000
DELIVERIES = {
    "northpost": {"on_time_pct": 97.1, "lost_per_10k": 2, "sample": 36_000},
    "swiftship": {"on_time_pct": 91.4, "lost_per_10k": 9, "sample": 1_200},
}
CONTRACTS = {
    "northpost": "Term ends 31 March. Leaving earlier costs $18,000. 60 days' notice required.",
    "swiftship": "24-month minimum. Prices may rise once a year by up to 12 percent.",
}


def _find(table: dict, courier: str):
    if courier.lower() not in table:
        raise ValueError(f"unknown courier {courier!r}: use one of {', '.join(table)}")
    return table[courier.lower()]


@tool
def monthly_cost(courier: str) -> dict:
    """All-in monthly shipping cost in dollars at the current volume."""
    r = _find(RATES, courier)
    per_parcel = r["base_per_parcel"] * (1 + r["fuel_surcharge_pct"] / 100)
    per_parcel *= 1 - r["volume_discount_pct"] / 100
    return {"per_parcel": round(per_parcel, 3), "monthly": round(per_parcel * MONTHLY_PARCELS)}


@tool
def delivery_record(courier: str) -> dict:
    """On-time percentage, parcels lost per 10,000, and how many deliveries were measured."""
    return _find(DELIVERIES, courier)


@tool
def contract_terms(courier: str) -> str:
    """The terms that matter when joining or leaving a courier."""
    return _find(CONTRACTS, courier)
