---
name: searching-menu
description: >-
  Searches the restaurant menu for dish names, prices, servings, ingredients,
  allergens, vegetarian options, spice levels, and notes for advice and pre-orders.
allowed-tools: search_menu
---

## When to Use
Customer asks about dishes, prices, servings, ingredients, allergies, vegetarian options, spice levels, or wants to pre-order.

## Workflow
1. Call `search_menu(query, top_k=4)` once with a focused query for a single-intent question (e.g., `lẩu`, `món chay`, `lẩu thái không cay`, `dị ứng đậu phộng`).
2. Read `ingredients` and `options` for each item; mention only dishes present in the tool results.
3. If the customer proactively reports an allergy, exclude dishes with matching `ingredients` and clearly explain why (or mention swap/omit options).
4. Call in parallel only when the customer asks about multiple distinct dishes/categories.
5. Use the **exact dish name** from tool output for `preorders.item_name` in `create_reservation`.

## Examples
- "Lẩu thái không cay" → `search_menu("lẩu thái không cay", top_k=4)` → Lẩu Thái Hải Sản Tom Yum (389.000đ, 3–4 guests, non-spicy option).
- "Món chay" → `search_menu("món chay", top_k=4)` → Lẩu Nấm Thảo Mộc (Chay) (319.000đ, mushrooms, soft tofu, red dates, goji berries, lotus root).
- "Con em dị ứng đậu phộng" → inspect `ingredients` and `options`, exclude peanut dishes or note substitution/omission options.
