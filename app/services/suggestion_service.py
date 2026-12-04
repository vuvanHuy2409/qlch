"""Lấy giá trị đã từng nhập trong CSDL để gợi ý cho ô nhập liệu."""

from __future__ import annotations

from typing import Dict, List, Tuple

from app.database.connection import get_connection

# Mỗi loại gợi ý gồm các (bảng, cột); chỉ dùng hằng số khai báo ở đây để ghép câu SQL
SOURCES: Dict[str, Tuple[Tuple[str, str], ...]] = {
    "device_model": (("repair_tickets", "device_model"), ("products", "name")),
    "accessories": (("repair_tickets", "accessories"),),
    "condition_in": (("repair_tickets", "condition_in"),),
    "problem_desc": (("repair_tickets", "problem_desc"),),
    "diagnosis_note": (("repair_tickets", "diagnosis_note"),),
    "project_name": (("projects", "project_name"),),
    "project_note": (("projects", "notes"),),
    "seller_name": (("purchase_invoices", "seller_name"), ("suppliers", "contact_person")),
    "purchase_note": (("purchase_invoices", "notes"),),
    "tx_partner": (("cashbook_transactions", "counterparty_name"), ("suppliers", "name"), ("customers", "full_name")),
    "tx_desc": (("cashbook_transactions", "description"),),
    "product_name": (("products", "name"),),
    "brand": (("products", "brand"),),
    "unit": (("products", "unit"),),
    "specifications": (("products", "specifications"),),
    "category_name": (("categories", "name"),),
    "search_invoice": (("sales_invoices", "customer_name"), ("sales_invoices", "customer_phone"), ("sales_invoices", "invoice_code")),
    "search_purchase": (("suppliers", "name"), ("suppliers", "phone"), ("purchase_invoices", "seller_name"), ("purchase_invoices", "invoice_code")),
    "search_product": (("products", "name"), ("products", "sku")),
    "search_imei": (("product_imeis", "imei_1"), ("products", "name")),
    "search_repair": (("repair_tickets", "customer_name"), ("repair_tickets", "customer_phone"), ("repair_tickets", "device_model"), ("repair_tickets", "ticket_code")),
    "search_warranty": (("sales_items", "imei_display"), ("warranty_devices", "imei_serial"), ("warranty_devices", "item_name"), ("customers", "phone"), ("customers", "full_name")),
    "search_cashbook": (("cashbook_transactions", "counterparty_name"), ("cashbook_transactions", "tx_code")),
    "search_customer": (("customers", "full_name"), ("customers", "phone")),
    "search_supplier": (("suppliers", "name"), ("suppliers", "contact_person"), ("suppliers", "phone")),
    "search_project": (("projects", "project_name"), ("projects", "customer_name"), ("projects", "project_code")),
    "imei_color": (("product_imeis", "color"),),
    "imei_storage": (("product_imeis", "storage"),),
    "imei_condition": (("product_imeis", "condition_grade"),),
    "imei_note": (("product_imeis", "notes"),),
    "warranty_note": (("warranty_devices", "notes"),),
    "bank_holder": (("bank_accounts", "account_holder"),),
    "bank_branch": (("bank_accounts", "branch"),),
    "bank_note": (("bank_accounts", "notes"),),
    "category_desc": (("categories", "description"),),
    "contact_person": (("suppliers", "contact_person"),),
    "supplier_address": (("suppliers", "address"),),
    "partner_note": (("customers", "notes"), ("suppliers", "notes")),
    "sales_note": (("sales_invoices", "notes"),),
}


def suggestion_values(kind: str, limit: int = 500) -> List[str]:
    """Các giá trị khác nhau, giá trị dùng nhiều đứng trước."""
    parts = []
    for table, column in SOURCES[kind]:
        sql = f"SELECT TRIM({column}) AS value FROM {table}"
        if kind == "tx_desc":
            sql += " WHERE COALESCE(reference_type, '') = ''"  # bỏ diễn giải do hệ thống tự sinh
        elif kind == "sales_note":
            sql += " WHERE notes NOT LIKE '%ĐÃ HUỶ%'"
        parts.append(sql)
    query = (
        f"SELECT value FROM ({' UNION ALL '.join(parts)}) WHERE COALESCE(value, '') != '' "
        "GROUP BY value ORDER BY COUNT(*) DESC, value LIMIT ?"
    )
    with get_connection() as conn:
        return [row["value"] for row in conn.execute(query, (limit,))]
