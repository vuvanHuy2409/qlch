"""Định nghĩa Schema 18 bảng SQLite và dữ liệu khởi tạo mặc định cho Thành Lương Mobile."""

from __future__ import annotations

import hashlib
import sqlite3
import zlib
from datetime import datetime
from pathlib import Path
from typing import List

from app.config import DEFAULT_SHOP_NAME, PathManager
from app.database.connection import get_connection, transaction
from app.utils.error_log import write_log

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS shop_settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    shop_name TEXT NOT NULL DEFAULT 'Thành Lương Mobile',
    slogan TEXT DEFAULT 'Chuyên Điện thoại - Đồ Điện tử - Sửa chữa & Thiết kế Kỹ thuật',
    phone_primary TEXT DEFAULT '',
    phone_secondary TEXT DEFAULT '',
    address TEXT DEFAULT '',
    email TEXT DEFAULT '',
    tax_code TEXT DEFAULT '',
    logo_path TEXT DEFAULT '',
    invoice_footer TEXT DEFAULT 'Cảm ơn Quý khách đã tin tưởng và ủng hộ Thành Lương Mobile!',
    warranty_policy TEXT DEFAULT '1. Bảo hành theo tem và phiếu/IMEI trên hệ thống.\n2. Không bảo hành máy rơi vỡ, vào nước, can thiệp phần cứng bên ngoài.\n3. Quý khách vui lòng kiểm tra kỹ hàng hoá và thông tin trước khi rời quầy.',
    default_paper_size TEXT DEFAULT 'K80',
    default_printer_name TEXT DEFAULT '',
    show_qr_on_invoice INTEGER DEFAULT 1,
    min_margin_warn_pct REAL DEFAULT 10.0,
    auto_backup_on_exit INTEGER DEFAULT 1,
    max_backup_files INTEGER DEFAULT 30,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'OWNER',
    phone TEXT DEFAULT '',
    is_active INTEGER DEFAULT 1,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS bank_accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bank_code TEXT NOT NULL,
    bank_bin TEXT NOT NULL,
    bank_name TEXT NOT NULL,
    account_number TEXT NOT NULL,
    account_holder TEXT NOT NULL,
    branch TEXT DEFAULT '',
    opening_balance REAL DEFAULT 0,
    current_balance REAL DEFAULT 0,
    is_default INTEGER DEFAULT 0,
    is_active INTEGER DEFAULT 1,
    notes TEXT DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    sort_order INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sku TEXT UNIQUE NOT NULL,
    barcode TEXT DEFAULT '',
    name TEXT NOT NULL,
    category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    brand TEXT DEFAULT '',
    unit TEXT DEFAULT 'Chiếc',
    tracking_type TEXT NOT NULL DEFAULT 'QUANTITY',
    cost_price REAL DEFAULT 0,
    retail_price REAL DEFAULT 0,
    wholesale_price REAL DEFAULT 0,
    default_design_fee REAL DEFAULT 0,
    stock_qty REAL DEFAULT 0,
    min_stock_qty REAL DEFAULT 2,
    warranty_months INTEGER DEFAULT 6,
    specifications TEXT DEFAULT '',
    image_path TEXT DEFAULT '',
    is_active INTEGER DEFAULT 1,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT UNIQUE NOT NULL,
    full_name TEXT NOT NULL,
    phone TEXT DEFAULT '',
    id_card_number TEXT DEFAULT '',
    email TEXT DEFAULT '',
    address TEXT DEFAULT '',
    customer_group TEXT DEFAULT 'RETAIL',
    total_spent REAL DEFAULT 0,
    debt_balance REAL DEFAULT 0,
    notes TEXT DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS suppliers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    contact_person TEXT DEFAULT '',
    phone TEXT DEFAULT '',
    address TEXT DEFAULT '',
    bank_bin TEXT DEFAULT '',
    bank_name TEXT DEFAULT '',
    bank_account TEXT DEFAULT '',
    bank_holder TEXT DEFAULT '',
    total_purchased REAL DEFAULT 0,
    debt_balance REAL DEFAULT 0,
    notes TEXT DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS purchase_invoices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_code TEXT UNIQUE NOT NULL,
    import_type TEXT NOT NULL DEFAULT 'SUPPLIER',
    supplier_id INTEGER REFERENCES suppliers(id) ON DELETE SET NULL,
    seller_name TEXT DEFAULT '',
    seller_phone TEXT DEFAULT '',
    seller_id_card TEXT DEFAULT '',
    subtotal REAL DEFAULT 0,
    discount_amount REAL DEFAULT 0,
    shipping_fee REAL DEFAULT 0,
    total_amount REAL DEFAULT 0,
    paid_cash REAL DEFAULT 0,
    paid_bank REAL DEFAULT 0,
    paid_total REAL DEFAULT 0,
    debt_amount REAL DEFAULT 0,
    payment_method TEXT DEFAULT 'CASH',
    bank_account_id INTEGER REFERENCES bank_accounts(id) ON DELETE SET NULL,
    status TEXT DEFAULT 'COMPLETED',
    notes TEXT DEFAULT '',
    invoice_date TEXT NOT NULL,
    created_by TEXT DEFAULT 'Admin',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS purchase_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    purchase_invoice_id INTEGER NOT NULL REFERENCES purchase_invoices(id) ON DELETE CASCADE,
    product_id INTEGER REFERENCES products(id) ON DELETE SET NULL,
    product_sku TEXT DEFAULT '',
    product_name TEXT NOT NULL,
    unit TEXT DEFAULT 'Chiếc',
    tracking_type TEXT DEFAULT 'QUANTITY',
    quantity REAL NOT NULL DEFAULT 1,
    unit_cost REAL NOT NULL DEFAULT 0,
    allocated_ship_unit REAL DEFAULT 0,
    effective_unit_cost REAL NOT NULL DEFAULT 0,
    line_total REAL NOT NULL DEFAULT 0,
    imeis_json TEXT DEFAULT '[]',
    notes TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_code TEXT UNIQUE NOT NULL,
    project_name TEXT NOT NULL,
    customer_id INTEGER REFERENCES customers(id) ON DELETE SET NULL,
    customer_name TEXT DEFAULT '',
    customer_phone TEXT DEFAULT '',
    customer_address TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'DRAFT',
    material_cost_total REAL DEFAULT 0,
    material_sell_total REAL DEFAULT 0,
    design_cost_total REAL DEFAULT 0,
    design_sell_total REAL DEFAULT 0,
    other_expense REAL DEFAULT 0,
    discount_amount REAL DEFAULT 0,
    tax_pct REAL DEFAULT 0,
    tax_amount REAL DEFAULT 0,
    total_input_cost REAL DEFAULT 0,
    total_quote_price REAL DEFAULT 0,
    expected_profit REAL DEFAULT 0,
    profit_margin_pct REAL DEFAULT 0,
    deposit_received REAL DEFAULT 0,
    remaining_amount REAL DEFAULT 0,
    bank_account_id INTEGER REFERENCES bank_accounts(id) ON DELETE SET NULL,
    start_date TEXT DEFAULT '',
    due_date TEXT DEFAULT '',
    converted_invoice_id INTEGER,
    scope_description TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    created_by TEXT DEFAULT 'Admin',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS sales_invoices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_code TEXT UNIQUE NOT NULL,
    invoice_type TEXT NOT NULL DEFAULT 'RETAIL',
    customer_id INTEGER REFERENCES customers(id) ON DELETE SET NULL,
    customer_name TEXT DEFAULT 'Khách lẻ',
    customer_phone TEXT DEFAULT '',
    customer_address TEXT DEFAULT '',
    project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL,
    repair_ticket_id INTEGER,
    goods_subtotal REAL DEFAULT 0,
    design_service_total REAL DEFAULT 0,
    total_cost_amount REAL DEFAULT 0,
    discount_pct REAL DEFAULT 0,
    discount_amount REAL DEFAULT 0,
    tax_pct REAL DEFAULT 0,
    tax_amount REAL DEFAULT 0,
    tradein_deduct REAL DEFAULT 0,
    deposit_deduct REAL DEFAULT 0,
    final_total REAL DEFAULT 0,
    amount_to_collect REAL DEFAULT 0,
    paid_cash REAL DEFAULT 0,
    paid_bank REAL DEFAULT 0,
    paid_total REAL DEFAULT 0,
    change_cash REAL DEFAULT 0,
    debt_amount REAL DEFAULT 0,
    gross_profit REAL DEFAULT 0,
    payment_method TEXT DEFAULT 'CASH',
    bank_account_id INTEGER REFERENCES bank_accounts(id) ON DELETE SET NULL,
    qr_transfer_note TEXT DEFAULT '',
    status TEXT DEFAULT 'COMPLETED',
    notes TEXT DEFAULT '',
    invoice_date TEXT NOT NULL,
    created_by TEXT DEFAULT 'Admin',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS product_imeis (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    imei_1 TEXT UNIQUE NOT NULL,
    imei_2 TEXT DEFAULT '',
    serial_number TEXT DEFAULT '',
    color TEXT DEFAULT '',
    storage TEXT DEFAULT '',
    condition_grade TEXT DEFAULT 'Mới 100%',
    battery_health INTEGER DEFAULT 100,
    cost_price REAL NOT NULL DEFAULT 0,
    sell_price_suggest REAL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'IN_STOCK',
    purchase_invoice_id INTEGER REFERENCES purchase_invoices(id) ON DELETE SET NULL,
    sales_invoice_id INTEGER REFERENCES sales_invoices(id) ON DELETE SET NULL,
    project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL,
    supplier_id INTEGER REFERENCES suppliers(id) ON DELETE SET NULL,
    tradein_seller_info TEXT DEFAULT '',
    warranty_months INTEGER DEFAULT 6,
    notes TEXT DEFAULT '',
    imported_at TEXT DEFAULT CURRENT_TIMESTAMP,
    sold_at TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS project_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    row_type TEXT NOT NULL DEFAULT 'MATERIAL',
    product_id INTEGER REFERENCES products(id) ON DELETE SET NULL,
    imei_id INTEGER REFERENCES product_imeis(id) ON DELETE SET NULL,
    item_name TEXT NOT NULL,
    spec_note TEXT DEFAULT '',
    unit TEXT DEFAULT 'Bộ',
    quantity REAL NOT NULL DEFAULT 1,
    unit_cost REAL NOT NULL DEFAULT 0,
    total_cost REAL NOT NULL DEFAULT 0,
    unit_price REAL NOT NULL DEFAULT 0,
    total_price REAL NOT NULL DEFAULT 0,
    line_profit REAL NOT NULL DEFAULT 0,
    warranty_months INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS sales_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sales_invoice_id INTEGER NOT NULL REFERENCES sales_invoices(id) ON DELETE CASCADE,
    item_type TEXT NOT NULL DEFAULT 'PRODUCT',
    product_id INTEGER REFERENCES products(id) ON DELETE SET NULL,
    imei_id INTEGER REFERENCES product_imeis(id) ON DELETE SET NULL,
    imei_display TEXT DEFAULT '',
    item_name TEXT NOT NULL,
    unit TEXT DEFAULT 'Chiếc',
    quantity REAL NOT NULL DEFAULT 1,
    unit_cost REAL NOT NULL DEFAULT 0,
    unit_price REAL NOT NULL DEFAULT 0,
    discount_line REAL DEFAULT 0,
    line_total REAL NOT NULL DEFAULT 0,
    line_profit REAL NOT NULL DEFAULT 0,
    warranty_months INTEGER DEFAULT 0,
    warranty_expire_date TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS repair_tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_code TEXT UNIQUE NOT NULL,
    ticket_type TEXT NOT NULL DEFAULT 'REPAIR',
    customer_id INTEGER REFERENCES customers(id) ON DELETE SET NULL,
    customer_name TEXT NOT NULL,
    customer_phone TEXT DEFAULT '',
    device_model TEXT NOT NULL,
    imei_serial TEXT DEFAULT '',
    device_passcode TEXT DEFAULT '',
    accessories TEXT DEFAULT '',
    condition_in TEXT DEFAULT '',
    problem_desc TEXT NOT NULL,
    diagnosis_note TEXT DEFAULT '',
    parts_cost_total REAL DEFAULT 0,
    parts_price_total REAL DEFAULT 0,
    labor_fee REAL DEFAULT 0,
    total_charge REAL DEFAULT 0,
    paid_amount REAL DEFAULT 0,
    bank_account_id INTEGER REFERENCES bank_accounts(id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'RECEIVED',
    received_date TEXT NOT NULL,
    promised_date TEXT DEFAULT '',
    delivered_date TEXT DEFAULT '',
    parts_used_json TEXT DEFAULT '[]',
    sales_invoice_id INTEGER REFERENCES sales_invoices(id) ON DELETE SET NULL,
    notes TEXT DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS warranty_devices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_name TEXT DEFAULT '',
    customer_phone TEXT DEFAULT '',
    item_name TEXT NOT NULL,
    imei_serial TEXT DEFAULT '',
    start_date TEXT NOT NULL,
    warranty_months INTEGER NOT NULL DEFAULT 6,
    expire_date TEXT NOT NULL,
    notes TEXT DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS cashbook_transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tx_code TEXT UNIQUE NOT NULL,
    tx_type TEXT NOT NULL,
    category TEXT NOT NULL,
    channel TEXT NOT NULL DEFAULT 'CASH',
    bank_account_id INTEGER REFERENCES bank_accounts(id) ON DELETE SET NULL,
    amount REAL NOT NULL DEFAULT 0,
    reference_type TEXT DEFAULT '',
    reference_id INTEGER,
    reference_code TEXT DEFAULT '',
    counterparty_name TEXT DEFAULT '',
    description TEXT DEFAULT '',
    tx_date TEXT NOT NULL,
    created_by TEXT DEFAULT 'Admin',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS stock_movements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    movement_type TEXT NOT NULL,
    qty_before REAL NOT NULL DEFAULT 0,
    qty_change REAL NOT NULL DEFAULT 0,
    qty_after REAL NOT NULL DEFAULT 0,
    unit_cost REAL DEFAULT 0,
    reference_code TEXT DEFAULT '',
    note TEXT DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    action TEXT NOT NULL,
    entity_type TEXT DEFAULT '',
    entity_code TEXT DEFAULT '',
    detail TEXT DEFAULT '',
    actor TEXT DEFAULT 'Admin',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_products_name ON products(name);
CREATE INDEX IF NOT EXISTS idx_products_barcode ON products(barcode);
CREATE INDEX IF NOT EXISTS idx_imeis_imei1 ON product_imeis(imei_1);
CREATE INDEX IF NOT EXISTS idx_imeis_status ON product_imeis(status);
CREATE INDEX IF NOT EXISTS idx_sales_date ON sales_invoices(invoice_date);
CREATE INDEX IF NOT EXISTS idx_purchase_date ON purchase_invoices(invoice_date);
CREATE INDEX IF NOT EXISTS idx_cashbook_date ON cashbook_transactions(tx_date);
CREATE INDEX IF NOT EXISTS idx_customers_phone ON customers(phone);
"""


def hash_password(raw_password: str) -> str:
    return hashlib.sha256(raw_password.encode("utf-8")).hexdigest()


def _seed_defaults(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        INSERT OR IGNORE INTO shop_settings (id, shop_name)
        VALUES (1, ?)
        """,
        (DEFAULT_SHOP_NAME,),
    )

    # Chỉ tạo tài khoản tạm khi chưa có ai; lần đăng nhập đầu bắt buộc đặt mật khẩu riêng
    if not conn.execute("SELECT 1 FROM users").fetchone():
        conn.execute(
            """
            INSERT INTO users (username, password_hash, full_name, role)
            VALUES ('admin', ?, 'Chủ cửa hàng Thành Lương Mobile', 'OWNER')
            """,
            (hash_password("123456"),),
        )

    default_categories = [
        ("DM-DT", "Điện thoại di động", "iPhone, Samsung, Xiaomi, OPPO, Vivo...", 1),
        ("DM-MTB", "Máy tính bảng & Laptop", "iPad, Tablet Android, MacBook, Laptop...", 2),
        ("DM-DTU", "Đồ điện tử & Thiết bị thông minh", "Loa, Camera, SmartHome, Thiết bị điện tử...", 3),
        ("DM-PK", "Phụ kiện điện thoại & Điện tử", "Củ sạc, Cáp, Ốp lưng, Cường lực, Tai nghe, Pin dự phòng...", 4),
        ("DM-LK", "Linh kiện sửa chữa & Mạch điện", "Màn hình, Pin thay thế, IC, Cảm biến, Bo mạch...", 5),
        ("DM-VT", "Vật tư dự án & Lắp đặt", "Dây dẫn, Nguồn tổ ong, Tủ điện, Jack kết nối, Khung giá...", 6),
        ("DM-DV", "Dịch vụ Thiết kế & Kỹ thuật", "Thiết kế giải pháp/mạch, Công lắp đặt, Cài đặt phần mềm...", 7),
    ]
    if conn.execute("SELECT 1 FROM categories").fetchone():
        default_categories = []
    for code, name, desc, order in default_categories:
        conn.execute(
            """
            INSERT OR IGNORE INTO categories (code, name, description, sort_order)
            VALUES (?, ?, ?, ?)
            """,
            (code, name, desc, order),
        )

    conn.execute(
        """
        INSERT OR IGNORE INTO customers (code, full_name, phone, customer_group, notes)
        VALUES ('KH0000', 'Khách lẻ tại quầy', '', 'RETAIL', 'Khách mua lẻ trực tiếp')
        """
    )


def _missing_columns(conn: sqlite3.Connection, latest: sqlite3.Connection) -> List[tuple]:
    """So từng bảng đang có với cấu trúc mới nhất, trả về (bảng, thông tin cột còn thiếu)."""
    missing: List[tuple] = []
    for (table,) in latest.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"):
        have = {row[1].lower() for row in conn.execute(f"PRAGMA table_info({table})")}
        if not have:
            continue  # bảng chưa tồn tại sẽ được SCHEMA_SQL tạo mới
        missing.extend((table, col) for col in latest.execute(f"PRAGMA table_info({table})") if col[1].lower() not in have)
    return missing


def _add_column(conn: sqlite3.Connection, latest: sqlite3.Connection, table: str, column: tuple) -> None:
    _, name, col_type, not_null, default, _ = column
    sql = f"ALTER TABLE {table} ADD COLUMN {name} {col_type}"
    if default == "CURRENT_TIMESTAMP":
        # SQLite không cho ALTER với mặc định động: điền dòng cũ, dòng mới do trigger lo
        conn.execute(sql)
        conn.execute(f"UPDATE {table} SET {name} = CURRENT_TIMESTAMP")
        conn.execute(
            f"CREATE TRIGGER IF NOT EXISTS trg_{table}_{name} AFTER INSERT ON {table} WHEN NEW.{name} IS NULL "
            f"BEGIN UPDATE {table} SET {name} = CURRENT_TIMESTAMP WHERE rowid = NEW.rowid; END"
        )
        return
    if default is None and not_null:
        default = "''" if col_type.upper() == "TEXT" else "0"
    if not_null:
        sql += " NOT NULL"
    if default is not None:
        sql += f" DEFAULT {default}"
    for fk in latest.execute(f"PRAGMA foreign_key_list({table})"):
        if fk[3] == name and default is None:
            sql += f" REFERENCES {fk[2]}({fk[4]}) ON DELETE {fk[6]}"
    conn.execute(sql)


def _schema_signature() -> int:
    """Đổi mỗi khi phần mềm mới có cấu trúc CSDL khác."""
    return zlib.crc32(SCHEMA_SQL.encode("utf-8")) & 0x7FFFFFFF


def _backup_before_upgrade(conn: sqlite3.Connection) -> None:
    backup_dir = PathManager.load().backup_path
    backup_dir.mkdir(parents=True, exist_ok=True)
    backup = sqlite3.connect(str(backup_dir / f"truoc_dong_bo_{datetime.now():%Y%m%d_%H%M%S}.db"))
    try:
        conn.backup(backup)
    finally:
        backup.close()


def sync_schema(db_path: Path | None = None) -> List[str]:
    """Bổ sung các trường còn thiếu vào CSDL sẵn có của người dùng, giữ nguyên dữ liệu.

    CSDL có dữ liệu mà cấu trúc khác bản đang chạy thì sao lưu trước. Trả về danh sách "bảng.cột" đã thêm.
    """
    latest = sqlite3.connect(":memory:")
    try:
        latest.executescript(SCHEMA_SQL)
        with get_connection(db_path) as conn:
            missing = _missing_columns(conn, latest)
            has_data = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table'").fetchone() is not None
            outdated = conn.execute("PRAGMA user_version").fetchone()[0] != _schema_signature()
            if has_data and (missing or outdated):
                _backup_before_upgrade(conn)
            if not missing:
                return []
        with transaction(db_path) as conn:
            conn.execute("BEGIN")
            for table, column in missing:
                _add_column(conn, latest, table, column)
    finally:
        latest.close()
    added = [f"{table}.{column[1]}" for table, column in missing]
    write_log("Đồng bộ CSDL", "Đã thêm trường: " + ", ".join(added), level="ĐỒNG BỘ")
    return added


def init_db(db_path: Path | None = None) -> None:
    """Đồng bộ CSDL cũ lên cấu trúc mới nhất, tạo bảng còn thiếu và dữ liệu mặc định."""
    # Thêm cột trước, vì chỉ mục trong SCHEMA_SQL cần cột đã tồn tại
    sync_schema(db_path)
    with transaction(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        _seed_defaults(conn)
        conn.execute(f"PRAGMA user_version = {_schema_signature()}")
