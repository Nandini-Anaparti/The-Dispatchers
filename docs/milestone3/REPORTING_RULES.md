# Reporting Rules (Milestone 3)

All reports are admin-only (`401` without a token, `403` for customers and restaurant owners) and read-only: they never write to `data/orders.json`. They read the snapshot saved on each order at checkout, never the current menu, so later price changes, renames or deactivations do not change a report.

Shared rules:

- Each order ID is counted at most once, even if the file contains a duplicate record.
- If the order file cannot be read, the report returns `503 Order data unavailable` instead of a server error.
- Empty data returns a valid empty or zero result.

| Endpoint | Which orders count | Result | Ties / ordering |
|---|---|---|---|
| `GET /reports/revenue-by-restaurant` | `delivered` and `completed` only; cancelled never counts | Every restaurant, with `revenue` from the saved order `total` (including delivery fee), rounded half-up to 2 decimals; `0.0` if none | Sorted by `restaurant_id` |
| `GET /reports/most-ordered-items?limit=10` | Every status except `cancelled` (an item ordered is popular even before delivery) | `menu_item_id`, `restaurant_id`, `name`, `total_quantity`, `order_count`; `[]` if none | Highest `total_quantity` first, then most `order_count`, then lowest `menu_item_id`. `limit` is 1 to 100 (default 10). The name shown is from the most recent order containing the item |
| `GET /reports/order-counts-by-status` | All orders, including `completed` and `cancelled` | One row per status, always all 7, in lifecycle order: placed, preparing, ready, out_for_delivery, delivered, completed, cancelled | Fixed lifecycle order |

Design decision: the three reports share one `ReportService` (refactored from the original revenue-only class) so the duplicate-safe order reading lives in one place. `RevenueReportService` is kept as an alias for compatibility.

Known limitation: revenue lists restaurants from the current restaurant data, because orders do not save the restaurant name. Restaurants can only be closed, not deleted (there is no delete endpoint), so no revenue is lost today. If deleting restaurants is ever added, orders should also save the restaurant name.
