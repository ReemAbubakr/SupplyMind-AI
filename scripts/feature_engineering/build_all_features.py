"""
Run every feature-engineering script in dependency order.

    python -m scripts.feature_engineering.build_all_features
"""

from scripts.feature_engineering.build_calendar_features import build_calendar_features
from scripts.feature_engineering.build_customer_features import build_customer_features
from scripts.feature_engineering.build_demand_dataset import build_demand_dataset
from scripts.feature_engineering.build_inventory_dataset import build_inventory_dataset
from scripts.feature_engineering.build_inventory_features import build_inventory_features
from scripts.feature_engineering.build_product_features import build_product_features
from scripts.feature_engineering.build_recommendation_dataset import build_recommendation_dataset
from scripts.feature_engineering.build_sales_features import build_sales_features
from scripts.feature_engineering.build_segmentation_dataset import build_segmentation_dataset
from scripts.feature_engineering.build_territory_features import build_territory_features

STEPS = [
    build_sales_features,          # shared fact table — everything below reads it
    build_calendar_features,
    build_product_features,
    build_inventory_features,
    build_customer_features,
    build_territory_features,
    build_demand_dataset,          # -> forecasting
    build_inventory_dataset,       # -> inventory optimisation
    build_segmentation_dataset,    # -> customer segmentation
    build_recommendation_dataset,  # -> product recommendation
]


def main():
    for step in STEPS:
        print(f"\n--- {step.__name__} ---")
        step()
    print("\nAll feature datasets built.")


if __name__ == "__main__":
    main()
