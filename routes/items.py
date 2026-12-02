from flask import Blueprint, request, jsonify
from auth_helpers import admin_required
from extensions import db
from models import Item, BillItem
from sqlalchemy import func, and_
import pandas as pd

items_bp = Blueprint("items", __name__)


# --------------------------------
# SEARCH ITEMS (Billing search)
# --------------------------------
@items_bp.route("/api/items/search")
@admin_required
def search_items():

    q = request.args.get("q", "").strip()

    if not q:
        return jsonify([])

    keywords = q.lower().split()

    conditions = [Item.name.ilike(f"%{kw}%") for kw in keywords]

    items = (
        Item.query
        .filter(and_(*conditions))
        .order_by(Item.name)
        .limit(10)
        .all()
    )

    results = []

    for i in items:
        # Selling price: final_price → default_price, capped at max_price
        price = i.max_price if i.max_price else i.default_price
        if i.max_price and price > i.max_price:
            price = i.max_price

        results.append({
            "id": i.id,
            "name": i.name,
            "category": i.category,
            "price": price,               # selling price shown in billing
            "default_price": i.default_price,
            "max_price": i.max_price,
            "final_price": i.final_price,
            "cost_price": float(i.cost_price) if i.cost_price is not None else None
        })

    return jsonify(results)


# --------------------------------
# GET ALL ITEMS
# --------------------------------
@items_bp.route("/api/items", methods=["GET"])
@admin_required
def get_items():

    items = Item.query.order_by(Item.name).all()

    return jsonify([
        {
            "id": i.id,
            "name": i.name,
            "category": i.category,
            "default_price": i.default_price,
            "max_price": i.max_price,
            "final_price": i.final_price,
            "cost_price": float(i.cost_price) if i.cost_price is not None else None,
            "updated_at": i.updated_at.isoformat() if i.updated_at else None
        }
        for i in items
    ])


# --------------------------------
# ADD ITEM
# --------------------------------
@items_bp.route("/api/items", methods=["POST"])
@admin_required
def add_item():

    data = request.get_json()

    name          = data.get("name", "").strip()
    category      = data.get("category")
    default_price = data.get("default_price")
    max_price     = data.get("max_price")
    final_price   = data.get("final_price")
    cost_price    = data.get("cost_price")

    if not name or not isinstance(default_price, (int, float)):
        return jsonify({"error": "name and default_price are required"}), 400

    if max_price is not None and default_price > max_price:
        return jsonify({"error": "default_price cannot exceed max_price"}), 400

    if final_price is not None and max_price is not None and final_price > max_price:
        return jsonify({"error": "final_price cannot exceed max_price"}), 400

    existing = Item.query.filter(func.lower(Item.name) == name.lower()).first()
    if existing:
        return jsonify({"error": "Item already exists"}), 400

    item = Item(
        name=name,
        category=category,
        default_price=default_price,
        max_price=max_price,
        final_price=final_price,
        cost_price=cost_price
    )

    db.session.add(item)

    db.session.add(item)
    db.session.commit()

    return jsonify({"id": item.id}), 201


# --------------------------------
# UPDATE ITEM (full)
# --------------------------------
@items_bp.route("/api/items/<int:item_id>", methods=["PUT"])
@admin_required
def update_item(item_id):

    item = Item.query.get_or_404(item_id)
    data = request.get_json()
    old_name = item.name

    name          = data.get("name", "").strip()
    category      = data.get("category")
    default_price = data.get("default_price")
    max_price     = data.get("max_price")
    final_price   = data.get("final_price")
    cost_price    = data.get("cost_price")

    if not name or not isinstance(default_price, (int, float)):
        return jsonify({"error": "name and default_price are required"}), 400

    duplicate = Item.query.filter(
        func.lower(Item.name) == name.lower(),
        Item.id != item_id
    ).first()
    if duplicate:
        return jsonify({"error": "Item name already exists"}), 400

    if max_price is not None and default_price > max_price:
        return jsonify({"error": "default_price cannot exceed max_price"}), 400

    if final_price is not None and max_price is not None and final_price > max_price:
        return jsonify({"error": "final_price cannot exceed max_price"}), 400

    item.name          = name
    item.category      = category
    item.default_price = default_price
    item.max_price     = max_price
    item.final_price   = final_price
    item.cost_price    = cost_price

    updated_bill_items = 0
    if old_name != name:
        updated_bill_items = (
            BillItem.query
            .filter(BillItem.item_name == old_name)
            .update({BillItem.item_name: name}, synchronize_session=False)
        )

    db.session.commit()

    return jsonify({
        "success": True,
        "updated_bill_items": updated_bill_items
    })


# --------------------------------
# PATCH ITEM PRICE (dashboard quick-edit)
# --------------------------------
@items_bp.route("/api/items/<int:item_id>/price", methods=["PATCH"])
@admin_required
def patch_item_price(item_id):
    """Lightweight endpoint — only updates prices, not name/category."""

    item = Item.query.get_or_404(item_id)
    data = request.get_json(force=True)

    default_price = data.get("default_price", item.default_price)
    max_price     = data.get("max_price", item.max_price)
    final_price   = data.get("final_price", item.final_price)
    cost_price    = data.get("cost_price", item.cost_price)

    if not isinstance(default_price, (int, float)) or default_price < 0:
        return jsonify({"error": "default_price must be a non-negative number"}), 400
    if max_price is not None and (not isinstance(max_price, (int, float)) or max_price < 0):
        return jsonify({"error": "max_price must be a non-negative number or blank"}), 400
    if final_price is not None and (not isinstance(final_price, (int, float)) or final_price < 0):
        return jsonify({"error": "final_price must be a non-negative number or blank"}), 400
    if cost_price is not None and (not isinstance(cost_price, (int, float)) or cost_price < 0):
        return jsonify({"error": "cost_price must be a non-negative number or blank"}), 400
    if max_price is not None and default_price > max_price:
        return jsonify({"error": "default_price cannot exceed max_price"}), 400

    if final_price is not None and max_price is not None and final_price > max_price:
        return jsonify({"error": "final_price cannot exceed max_price"}), 400

    item.default_price = default_price
    item.max_price     = max_price
    item.final_price   = final_price
    item.cost_price    = cost_price

    db.session.commit()

    return jsonify({
        "success": True,
        "default_price": item.default_price,
        "max_price": item.max_price,
        "final_price": item.final_price,
        "cost_price": float(item.cost_price) if item.cost_price is not None else None
    })


# --------------------------------
# PATCH ITEM COSTS (catalog batch-edit)
# --------------------------------
@items_bp.route("/api/items/costs", methods=["PATCH"])
@admin_required
def patch_item_costs():

    data = request.get_json(force=True)
    updates = data.get("items") if isinstance(data, dict) else None

    if not isinstance(updates, list) or not updates:
        return jsonify({"error": "items are required"}), 400

    item_ids = []
    normalized_updates = []

    for entry in updates:
        if not isinstance(entry, dict):
            return jsonify({"error": "Each item update must be an object"}), 400

        item_id = entry.get("id")
        cost_price = entry.get("cost_price")

        if not isinstance(item_id, int):
            return jsonify({"error": "Each update requires a valid item id"}), 400

        if cost_price is not None:
            if not isinstance(cost_price, (int, float)) or cost_price < 0:
                return jsonify({"error": "Cost price must be a non-negative number or blank"}), 400
            cost_price = round(float(cost_price), 2)

        item_ids.append(item_id)
        normalized_updates.append((item_id, cost_price))

    items = Item.query.filter(Item.id.in_(item_ids)).all()
    items_by_id = {item.id: item for item in items}
    missing_ids = [item_id for item_id in item_ids if item_id not in items_by_id]

    if missing_ids:
        return jsonify({"error": f"Unknown item id: {missing_ids[0]}"}), 404

    for item_id, cost_price in normalized_updates:
        items_by_id[item_id].cost_price = cost_price

    db.session.commit()

    return jsonify({
        "success": True,
        "updated": len(normalized_updates)
    })


# --------------------------------
# DELETE ITEM
# --------------------------------
@items_bp.route("/api/items/<int:item_id>", methods=["DELETE"])
@admin_required
def delete_item(item_id):

    item = Item.query.get_or_404(item_id)
    db.session.delete(item)
    db.session.commit()

    return jsonify({"success": True})


# --------------------------------
# IMPORT ITEMS FROM EXCEL
# Excel columns: name | category | default_price | max_price | final_price
# --------------------------------
@items_bp.route("/api/items/import", methods=["POST"])
@admin_required
def import_items():

    file = request.files.get("file")
    if not file:
        return jsonify({"error": "No file uploaded"}), 400

    df = pd.read_excel(file)

    added = updated = skipped = 0

    for _, row in df.iterrows():
        name     = str(row.get("name", "")).strip()
        category = row.get("category") if pd.notna(row.get("category")) else None

        try:
            default_price = float(row["default_price"])
            max_price     = float(row["max_price"])   if pd.notna(row.get("max_price"))   else None
            final_price   = float(row["final_price"]) if pd.notna(row.get("final_price")) else None
            cost_price    = float(row["cost_price"])  if pd.notna(row.get("cost_price"))  else None
        except Exception:
            skipped += 1
            continue

        if not name:
            skipped += 1
            continue

        if max_price is not None and default_price > max_price:
            skipped += 1
            continue

        if final_price is not None and max_price is not None and final_price > max_price:
            skipped += 1
            continue

        item = Item.query.filter(func.lower(Item.name) == name.lower()).first()

        if item:
            item.category      = category
            item.default_price = default_price
            item.max_price     = max_price
            item.final_price   = final_price
            item.cost_price    = cost_price
            updated += 1
        else:
            db.session.add(Item(
                name=name,
                category=category,
                default_price=default_price,
                max_price=max_price,
                final_price=final_price,
                cost_price=cost_price
            ))
            added += 1

    db.session.commit()

    return jsonify({"added": added, "updated": updated, "skipped": skipped})
