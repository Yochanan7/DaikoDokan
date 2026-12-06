from decimal import Decimal
from .analytics import (
    get_sales_summary,
    get_product_ranking,
    get_period_comparison,
    get_period_sales,
)


# Keep monetary values readable without converting
# Decimal values into imprecise floating-point numbers.
def format_money(amount: Decimal) -> str:
    return f"Rs. {amount:,.2f}"


# Give every generated insight a consistent structure
# so the REST API and future dashboard can consume it.
def build_story(code, category, title, message, evidence=None):
    return {
        "code": code,
        "category": category,
        "title": title,
        "message": message,
        "evidence": evidence if evidence is not None else {},
    }


# Transform existing sales analytics into a readable
# business story without duplicating database calculations.
def generate_sales_story(owner, **filters):

    summary = get_sales_summary(owner, **filters)

    revenue = summary["total_revenue"]
    units = summary["total_units"]
    transactions = summary["total_transactions"]

    # Preserve exact monetary values in the story evidence.
    evidence = {
        "total_revenue": format(revenue, ".2f"),
        "total_units": units,
        "total_transactions": transactions,
    }

    # Distinguish missing sales records from actual
    # transactions that generated zero revenue.
    if transactions == 0:
        return build_story(
            code="no_sales",
            category="sales",
            title="No Sales Recorded",
            message=("No sales were recorded during " "the selected period."),
            evidence=evidence,
        )

    # Explain zero revenue without incorrectly
    # suggesting that no products were sold.
    if revenue == 0:
        return build_story(
            code="zero_revenue",
            category="sales",
            title="Zero Revenue",
            message=(
                f"{units} units were sold across "
                f"{transactions} transactions, "
                "but no revenue was generated."
            ),
            evidence=evidence,
        )

    # Present verified sales figures in language
    # that a shopkeeper can easily understand.
    return build_story(
        code="sales_summary",
        category="sales",
        title="Sales Performance",
        message=(
            f"Your recorded sales generated "
            f"{format_money(revenue)} in revenue "
            f"across {transactions} transactions, "
            f"with {units} units sold."
        ),
        evidence=evidence,
    )


# Interpret product rankings without repeating database
# calculations or bypassing existing ownership protection.
def generate_product_stories(owner, **filters):

    ranking = get_product_ranking(owner, **filters)

    # Avoid inventing product rankings when no
    # product sales have been recorded.
    if not ranking:
        return [
            build_story(
                code="no_product_sales",
                category="product",
                title="No Product Sales",
                message="No product sales were recorded.",
            )
        ]

    stories = []

    # Evaluate quantity and revenue separately because
    # sales volume and financial contribution can differ.
    metrics = {
        "quantity": "total_units",
        "revenue": "total_revenue",
    }

    for metric, field in metrics.items():

        highest = max(p[field] for p in ranking)
        lowest = min(p[field] for p in ranking)

        # Preserve tied rankings instead of arbitrarily
        # declaring one product the winner.
        if highest == lowest:
            positions = [("equal", highest)]
        else:
            positions = [
                ("highest", highest),
                ("lowest", lowest),
            ]

        for position, value in positions:

            products = [p for p in ranking if p[field] == value]

            names = ", ".join(p["product__name"] for p in products)

            # Format monetary values without losing
            # Decimal precision.
            display_value = (
                format_money(value) if metric == "revenue" else f"{value} units"
            )

            # Avoid misleading comparisons when only
            # one product exists or all products tie.
            if position == "equal":
                if len(products) == 1:
                    message = (
                        f"{names} was the only product "
                        f"with recorded sales: {display_value} "
                        f"by {metric}."
                    )
                else:
                    message = (
                        f"{names} had equal sales performance "
                        f"by {metric}: {display_value} each."
                    )
            else:
                message = (
                    f"{names} recorded the {position} "
                    f"sales by {metric}, with "
                    f"{display_value} each, among "
                    "products with recorded sales."
                )

            # Retain product identifiers and exact values
            # so every insight has traceable evidence.
            stories.append(
                build_story(
                    code=f"{position}_by_{metric}",
                    category="product",
                    title=f"{position.title()} by {metric.title()}",
                    message=message,
                    evidence={
                        "metric": metric,
                        "value": (format(value, ".2f") if metric == "revenue" else value),
                        "products": [
                            {
                                "id": p["product_id"],
                                "name": p["product__name"],
                            }
                            for p in products
                        ],
                    },
                )
            )

    return stories


# Explain revenue changes between equal-length periods
# using the existing analytics engine.
def generate_comparison_story(owner, **filters):

    # A meaningful comparison requires both dates.
    if not filters.get("start_date") or not filters.get("end_date"):
        return build_story(
            code="comparison_unavailable",
            category="trend",
            title="Comparison Unavailable",
            message="Select a start and end date to compare revenue.",
        )

    comparison = get_period_comparison(owner, **filters)

    current = comparison["current_period"]
    previous = comparison["previous_period"]

    current_revenue = current["total_revenue"]
    previous_revenue = previous["total_revenue"]

    difference = comparison["revenue_difference"]
    growth = comparison["growth_percentage"]

    # Preserve exact financial values and reporting dates
    # for future dashboard display and verification.
    evidence = {
        "current_revenue": format(current_revenue, ".2f"),
        "previous_revenue": format(previous_revenue, ".2f"),
        "revenue_difference": format(difference, ".2f"),
        "growth_percentage": (str(growth) if growth is not None else None),
        "current_start": current["start_date"].isoformat(),
        "current_end": current["end_date"].isoformat(),
        "previous_start": previous["start_date"].isoformat(),
        "previous_end": previous["end_date"].isoformat(),
        "current_transactions": current["total_transactions"],
        "previous_transactions": previous["total_transactions"],
    }

    # Missing transaction records must not be interpreted
    # as evidence of stable business performance.
    if current["total_transactions"] == 0 and previous["total_transactions"] == 0:
        code = "no_comparison_data"
        title = "No Comparison Data"
        message = "No sales were recorded in either period."

    # Avoid misleading percentage growth when the
    # previous revenue is zero.
    elif previous_revenue == 0:
        code = "zero_previous_revenue"
        title = "Zero Previous Revenue"
        message = (
            f"Current recorded revenue is "
            f"{format_money(current_revenue)}. "
            "Percentage growth cannot be calculated "
            "because previous revenue was zero."
        )

    # Report growth using verified numerical evidence.
    elif difference > 0:
        code = "revenue_growth"
        title = "Revenue Increased"
        message = (
            f"Recorded revenue increased by "
            f"{format_money(difference)} ({growth}%) "
            "compared with the previous equal-length period."
        )

    # Report declining revenue without inventing causes.
    elif difference < 0:
        code = "revenue_decline"
        title = "Revenue Decreased"
        message = (
            f"Recorded revenue decreased by "
            f"{format_money(abs(difference))} "
            f"({abs(growth)}%) compared with "
            "the previous equal-length period."
        )

    # Equal revenue does not necessarily mean equal
    # profit, customer demand or business health.
    else:
        code = "revenue_stable"
        title = "Revenue Unchanged"
        message = (
            "Recorded revenue remained unchanged at "
            f"{format_money(current_revenue)}."
        )

    return build_story(
        code=code,
        category="trend",
        title=title,
        message=message,
        evidence=evidence,
    )


# Identify the strongest recorded sales periods
# using existing timezone-aware analytics.
def generate_period_story(owner, period="daily", **filters):

    # Restrict reporting to supported time intervals.
    labels = {
        "daily": "day",
        "weekly": "week",
        "monthly": "month",
    }

    if period not in labels:
        raise ValueError("Invalid storytelling period.")

    label = labels[period]
    rows = get_period_sales(owner, period, **filters)

    # Prevent empty datasets from producing
    # misleading performance claims.
    if not rows:
        return build_story(
            code=f"no_{period}_sales",
            category="period",
            title=f"No {period.title()} Sales",
            message="No sales were recorded in the selected period.",
            evidence={"period": period},
        )

    # Identify the highest revenue while preserving
    # all periods that share the same value.
    highest = max(row["total_revenue"] for row in rows)

    best_periods = [row for row in rows if row["total_revenue"] == highest]

    dates = [row["period"].isoformat() for row in best_periods]

    # Avoid declaring a period superior when
    # only one recorded period is available.
    if len(rows) == 1:
        message = (
            f"Only one {label} has recorded sales "
            f"in the selected range, generating "
            f"{format_money(highest)} in revenue."
        )

    elif len(best_periods) == len(rows):
        message = (
            f"All recorded {label}s generated equal "
            f"revenue of {format_money(highest)} each."
        )

    else:
        message = (
            f"The highest recorded {label} revenue "
            f"was {format_money(highest)}, "
            f"for periods starting on {', '.join(dates)}."
        )

    # Preserve exact values and period identifiers
    # for verification and future dashboard use.
    return build_story(
        code=f"{period}_performance",
        category="period",
        title=f"{period.title()} Performance",
        message=message,
        evidence={
            "period": period,
            "recorded_periods": len(rows),
            "highest_revenue": format(highest, ".2f"),
            "best_periods": dates,
        },
    )


# Convert verified business stories into practical
# recommendations without inventing business conditions.
def generate_recommendations(owner, **filters):

    recommendations = []

    sales_story = generate_sales_story(owner, **filters)

    # Avoid product recommendations when there
    # are no recorded transactions to support them.
    if sales_story["code"] == "no_sales":
        return [
            build_story(
                code="review_sales_records",
                category="recommendation",
                title="Review Sales Records",
                message=(
                    "Check whether all transactions " "have been recorded correctly."
                ),
                evidence=sales_story["evidence"],
            )
        ]

    # Reuse existing product and comparison stories
    # rather than rebuilding analytics calculations.
    stories = generate_product_stories(owner, **filters)

    stories.append(generate_comparison_story(owner, **filters))

    # Map verified observations to cautious,
    # actionable business recommendations.
    rules = {
        "highest_by_quantity": (
            "review_stock",
            "Review Stock Availability",
            "Review stock availability for: ",
        ),
        "lowest_by_quantity": (
            "review_low_sales",
            "Review Product Performance",
            "Review pricing, visibility and availability for: ",
        ),
        "highest_by_revenue": (
            "monitor_revenue_products",
            "Monitor Revenue Contribution",
            "Monitor the revenue contribution of: ",
        ),
        "revenue_growth": (
            "review_growth",
            "Review Revenue Growth",
            "Review recent sales practices and identify "
            "possible contributors to revenue growth.",
        ),
        "revenue_decline": (
            "investigate_decline",
            "Investigate Revenue Decline",
            "Review transaction records, pricing and "
            "product availability for possible causes.",
        ),
        "revenue_stable": (
            "monitor_performance",
            "Monitor Performance",
            "Continue monitoring revenue and sales trends.",
        ),
    }

    # Generate recommendations only when a matching
    # evidence-based business rule exists.
    for story in stories:

        rule = rules.get(story["code"])

        if rule is None:
            continue

        code, title, message = rule
        evidence = story["evidence"]

        # Include all relevant products, including
        # products that share the same ranking.
        if "products" in evidence:
            names = ", ".join(product["name"] for product in evidence["products"])

            message += names + "."

        recommendations.append(
            build_story(
                code=code,
                category="recommendation",
                title=title,
                message=message,
                evidence=evidence,
            )
        )

    return recommendations


# Provide one entry point for the API to retrieve
# all supported business stories and recommendations.
def get_business_stories(owner, **filters):

    return {
        "sales": generate_sales_story(owner, **filters),
        "products": generate_product_stories(owner, **filters),
        "comparison": generate_comparison_story(owner, **filters),
        "periods": {
            period: generate_period_story(owner, period, **filters)
            for period in ["daily", "weekly", "monthly"]
        },
        "recommendations": generate_recommendations(owner, **filters),
    }
