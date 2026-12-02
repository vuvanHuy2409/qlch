# THIẾT KẾ CHI TIẾT HỆ THỐNG (DETAIL DESIGN SPECIFICATION)
## Phần mềm Quản lý Cửa hàng Điện thoại, Đồ Điện tử & Dự án Thiết kế — **Thành Lương Mobile**

> **Phiên bản:** 1.0  
> **Tên thương hiệu mặc định:** **Thành Lương Mobile** *(Cho phép tuỳ biến Tên, SĐT Hotline, SĐT Kỹ thuật/Zalo, Địa chỉ, Logo ngay trong Cài đặt)*  
> **Mục tiêu triển khai:** Ứng dụng Desktop Python (`PySide6` + `SQLite3`) tối ưu đóng gói **`.exe` (Windows)** & **`.app` (macOS)** có cấu hình chọn thư mục lưu trữ linh hoạt.

---

## 1. Kiến trúc Lưu trữ & Tương thích Đóng gói `.EXE` (Path & Packaging Architecture)

### 1.1. Giải bài toán đường dẫn khi đóng gói `.exe` bằng PyInstaller
Khi đóng gói thành file thực thi `.exe` (chế độ `--onedir` hoặc `--onefile`), các tài nguyên tĩnh bên trong gói bundle nằm tại `sys._MEIPASS` (chỉ đọc hoặc tự xoá khi tắt máy). Do đó, hệ thống tách biệt hoàn toàn **2 nhóm đường dẫn**:

1. **Tài nguyên tĩnh đóng gói kèm `.exe` (`resource_path`):** Icon, giao diện QSS, dữ liệu danh mục Ngân hàng Napas mặc định.
2. **Dữ liệu người dùng cấu hình động (`User Configurable Storage Paths`):**
   - Tệp cấu hình khởi động `bootstrap_config.json` được lưu cố định tại thư mục dữ liệu người dùng của hệ điều hành:
     - **Windows:** `%APPDATA%\ThanhLuongMobile\bootstrap_config.json` (hoặc `portable_config.json` nằm cạnh file `ThanhLuongMobile.exe` khi bật *Chế độ Portable USB/Ổ D*).
     - **macOS:** `~/Library/Application Support/ThanhLuongMobile/bootstrap_config.json`.
   - Nội dung `bootstrap_config.json` quản lý 3 thư mục do chủ quán chọn trong phần **Cài đặt Hệ thống**:

| Khóa cấu hình | Ý nghĩa | Đường dẫn mặc định ban đầu | Tính năng trên giao diện Cài đặt |
| :--- | :--- | :--- | :--- |
| `data_dir` | Chứa CSDL `thanh_luong_mobile.db` và thư mục `uploads/` (ảnh SP, logo) | `<Thư mục người dùng>/ThanhLuongMobile/Data` | Chọn thư mục bất kỳ (VD: `D:\ThanhLuongMobile\Data`), tự động **copy/chuyển dữ liệu cũ sang thư mục mới** an toàn. |
| `export_dir` | Chứa các file xuất Hoá đơn Nhập/Xuất Excel, Báo giá Dự án, PDF | `<Thư mục người dùng>/ThanhLuongMobile/Exports` | Chọn thư mục xuất mặc định + Nút mở nhanh thư mục. |
| `backup_dir` | Chứa các bản sao lưu tự động `backup_YYYYMMDD_HHMMSS.db` | `<Thư mục người dùng>/ThanhLuongMobile/Backups` | Chọn thư mục (khuyên trỏ vào Google Drive / OneDrive / ổ cứng phụ), tự xoá bản cũ vượt giới hạn. |
| `portable_mode` | Chế độ di động cạnh file `.exe` | `false` | Khi bật `true`, tạo thư mục `ThanhLuongMobile_Data/` ngay cùng cấp với `ThanhLuongMobile.exe`. |

---

## 2. Thiết kế Chi tiết Cơ sở Dữ liệu SQLite (18 Bảng Chuẩn hoá)

Toàn bộ kết nối SQLite đều bật:
```sql
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
```

### 2.1. Sơ đồ Quan hệ Thực thể (ERD Chi tiết)

```mermaid
erDiagram
    SHOP_SETTINGS {
        int id PK
        text shop_name "Mặc định: Thành Lương Mobile"
        text phone_primary "SĐT Hotline cài đặt"
        text phone_secondary "SĐT Kỹ thuật / Zalo"
        text address
        text default_paper_size "K80 | A5 | A4"
    }
    BANK_ACCOUNTS {
        int id PK
        text bank_code "VCB, MB, TCB..."
        text bank_bin "970436..."
        text account_number
        text account_holder
        int is_default
        real current_balance
    }
    CATEGORIES ||--o{ PRODUCTS : phan_loai
    PRODUCTS ||--o{ PRODUCT_IMEIS : chi_tiet_serial
    PRODUCTS ||--o{ STOCK_MOVEMENTS : the_kho
    SUPPLIERS ||--o{ PURCHASE_INVOICES : nhap_tu_ncc
    BANK_ACCOUNTS ||--o{ PURCHASE_INVOICES : chi_tu_tk
    PURCHASE_INVOICES ||--|{ PURCHASE_ITEMS : dong_nhap
    CUSTOMERS ||--o{ PROJECTS : khach_du_an
    BANK_ACCOUNTS ||--o{ PROJECTS : tk_nhan_coc
    PROJECTS ||--|{ PROJECT_ITEMS : bang_build_gia
    CUSTOMERS ||--o{ SALES_INVOICES : khach_mua
    PROJECTS ||--o{ SALES_INVOICES : xuat_tu_du_an
    BANK_ACCOUNTS ||--o{ SALES_INVOICES : tk_in_qr
    SALES_INVOICES ||--|{ SALES_ITEMS : dong_xuat
    CUSTOMERS ||--o{ REPAIR_TICKETS : phieu_sua_bh
    BANK_ACCOUNTS ||--o{ CASHBOOK_TRANSACTIONS : so_quy_ngan_hang
```

### 2.2. Đặc tả chi tiết từng bảng (Schema Specification)

#### Bảng 1: `shop_settings` (Cấu hình Cửa hàng & Máy in)
| Cột | Kiểu SQLite | Ràng buộc / Mặc định | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | `INTEGER` | `PRIMARY KEY CHECK (id = 1)` | Luôn giữ 1 bản ghi cấu hình duy nhất |
| `shop_name` | `TEXT` | `NOT NULL DEFAULT 'Thành Lương Mobile'` | Tên cửa hàng in trên mọi hoá đơn & tiêu đề |
| `slogan` | `TEXT` | `DEFAULT 'Chuyên Điện thoại - Đồ Điện tử - Giải pháp Thiết kế Kỹ thuật'` | Khẩu hiệu dưới tên quán |
| `phone_primary` | `TEXT` | `DEFAULT ''` | Số điện thoại chính (nhập/sửa trong Cài đặt) |
| `phone_secondary` | `TEXT` | `DEFAULT ''` | SĐT phụ / Kỹ thuật / Bảo hành / Zalo |
| `address` | `TEXT` | `DEFAULT ''` | Địa chỉ cửa hàng |
| `email` | `TEXT` | `DEFAULT ''` | Email / Fanpage / Website |
| `tax_code` | `TEXT` | `DEFAULT ''` | Mã số thuế hộ kinh doanh (nếu có) |
| `logo_path` | `TEXT` | `DEFAULT ''` | Đường dẫn ảnh logo cửa hàng |
| `invoice_footer` | `TEXT` | `DEFAULT 'Cảm ơn Quý khách đã tin tưởng Thành Lương Mobile!'` | Lời cảm ơn cuối hoá đơn |
| `warranty_policy` | `TEXT` | Chính sách mặc định | Điều khoản bảo hành in trên phiếu A5/A4/K80 |
| `default_paper_size` | `TEXT` | `DEFAULT 'A5'` | Khổ in mặc định: `K80`, `K58`, `A5`, `A4` |
| `default_printer_name`| `TEXT` | `DEFAULT ''` | Tên máy in hệ thống mặc định |
| `show_qr_on_invoice` | `INTEGER` | `DEFAULT 1` | `1`: Tự động in kèm mã QR chuyển khoản |
| `min_margin_warn_pct` | `REAL` | `DEFAULT 10.0` | Cảnh báo khi biên lãi dự án thấp hơn % này |
| `auto_backup_on_exit` | `INTEGER` | `DEFAULT 1` | Tự sao lưu SQLite khi đóng phần mềm |
| `max_backup_files` | `INTEGER` | `DEFAULT 30` | Số file sao lưu tối đa giữ lại |
| `updated_at` | `TEXT` | `DEFAULT CURRENT_TIMESTAMP` | Thời điểm cập nhật |

#### Bảng 2: `users` (Tài khoản Chủ quán & Nhân viên)
- `id` (`INTEGER PK`), `username` (`TEXT UNIQUE NOT NULL`), `password_hash` (`TEXT NOT NULL`), `full_name` (`TEXT`), `role` (`TEXT`: `'OWNER'` | `'STAFF'`), `phone` (`TEXT`), `is_active` (`INTEGER DEFAULT 1`), `created_at` (`TEXT`).

#### Bảng 3: `bank_accounts` (Tài khoản Ngân hàng nhận/chi tiền & In QR)
- `id` (`INTEGER PK AUTOINCREMENT`)
- `bank_code` (`TEXT NOT NULL` — VD: `'MB'`, `'VCB'`, `'TCB'`)
- `bank_bin` (`TEXT NOT NULL` — Mã BIN 6 số chuẩn Napas247, VD: `'970422'`)
- `bank_name` (`TEXT NOT NULL` — Tên ngân hàng đầy đủ)
- `account_number` (`TEXT NOT NULL` — Số tài khoản)
- `account_holder` (`TEXT NOT NULL` — Chủ tài khoản viết hoa không dấu)
- `branch` (`TEXT DEFAULT ''`)
- `opening_balance` (`REAL DEFAULT 0`)
- `current_balance` (`REAL DEFAULT 0` — Tự động cộng/trừ theo Sổ quỹ)
- `is_default` (`INTEGER DEFAULT 0` — TK mặc định khi tạo hoá đơn)
- `is_active` (`INTEGER DEFAULT 1`)
- `notes` (`TEXT DEFAULT ''`)
- `created_at` (`TEXT DEFAULT CURRENT_TIMESTAMP`)

#### Bảng 4: `categories` (Danh mục Hàng hoá / Dịch vụ)
- `id` (`INTEGER PK`), `code` (`TEXT UNIQUE`), `name` (`TEXT NOT NULL`), `description` (`TEXT`), `sort_order` (`INTEGER DEFAULT 0`).

#### Bảng 5: `products` (Sản phẩm, Linh kiện, Phụ kiện & Dịch vụ)
- `id` (`INTEGER PK AUTOINCREMENT`)
- `sku` (`TEXT UNIQUE NOT NULL` — Mã SP tự sinh hoặc tự nhập, VD: `DT-IP15PM-256`)
- `barcode` (`TEXT DEFAULT ''` — Mã vạch nhà sản xuất)
- `name` (`TEXT NOT NULL`)
- `category_id` (`INTEGER FK -> categories.id`)
- `brand` (`TEXT DEFAULT ''`)
- `unit` (`TEXT DEFAULT 'Chiếc'`)
- `tracking_type` (`TEXT NOT NULL DEFAULT 'QUANTITY'` — `'IMEI'` | `'QUANTITY'` | `'SERVICE'`)
- `cost_price` (`REAL DEFAULT 0` — Giá đầu vào / giá vốn chuẩn)
- `retail_price` (`REAL DEFAULT 0` — Giá bán lẻ)
- `wholesale_price` (`REAL DEFAULT 0` — Giá bán sỉ / giá thợ)
- `default_design_fee` (`REAL DEFAULT 0` — Tiền công thiết kế/lắp đặt gợi ý nếu có)
- `stock_qty` (`REAL DEFAULT 0` — Với hàng `IMEI`, luôn bằng số lượng IMEI có `status = 'IN_STOCK'`)
- `min_stock_qty` (`REAL DEFAULT 2` — Mức cảnh báo sắp hết hàng)
- `warranty_months` (`INTEGER DEFAULT 6`)
- `specifications` (`TEXT DEFAULT ''` — Cấu hình RAM/ROM, thông số điện tử...)
- `image_path` (`TEXT DEFAULT ''`)
- `is_active` (`INTEGER DEFAULT 1`)
- `created_at`, `updated_at` (`TEXT`)
- **Indexes:** `idx_products_name`, `idx_products_barcode`, `idx_products_category`.

#### Bảng 6: `product_imeis` (Quản lý Đích danh IMEI / Serial Number)
- `id` (`INTEGER PK AUTOINCREMENT`)
- `product_id` (`INTEGER NOT NULL FK -> products.id`)
- `imei_1` (`TEXT UNIQUE NOT NULL` — IMEI chính hoặc Serial Number)
- `imei_2` (`TEXT DEFAULT ''`)
- `serial_number` (`TEXT DEFAULT ''`)
- `color` (`TEXT DEFAULT ''`)
- `storage` (`TEXT DEFAULT ''` — VD: `256GB`)
- `condition_grade` (`TEXT DEFAULT 'Mới 100%'` — `Mới 100%`, `Like New 99%`, `Máy cũ 95%`, `Xác/Linh kiện`)
- `battery_health` (`INTEGER DEFAULT 100`)
- `cost_price` (`REAL NOT NULL DEFAULT 0` — Giá nhập đích danh của riêng máy này)
- `sell_price_suggest` (`REAL DEFAULT 0` — Giá bán riêng cho máy này nếu khác giá chung)
- `status` (`TEXT NOT NULL DEFAULT 'IN_STOCK'` — `'IN_STOCK'`, `'RESERVED_PROJECT'`, `'SOLD'`, `'RETURNED_SUPPLIER'`)
- `purchase_invoice_id` (`INTEGER FK -> purchase_invoices.id`)
- `sales_invoice_id` (`INTEGER FK -> sales_invoices.id`)
- `project_id` (`INTEGER FK -> projects.id`)
- `supplier_id` (`INTEGER FK -> suppliers.id`)
- `tradein_seller_info` (`TEXT DEFAULT ''` — Họ tên + SĐT + CCCD nếu thu mua lại từ khách lẻ)
- `warranty_months` (`INTEGER DEFAULT 6`)
- `notes` (`TEXT DEFAULT ''`)
- `imported_at` (`TEXT DEFAULT CURRENT_TIMESTAMP`), `sold_at` (`TEXT`)
- **Indexes:** `idx_imeis_imei1`, `idx_imeis_status`, `idx_imeis_product`.

#### Bảng 7 & 8: `customers` (Khách hàng) & `suppliers` (Nhà cung cấp)
- **`customers`:** `id`, `code`, `full_name`, `phone`, `id_card_number` (CCCD), `email`, `address`, `customer_group` (`'RETAIL'`, `'VIP'`, `'DEALER'`, `'PROJECT'`), `total_spent`, `debt_balance` (Công nợ khách còn nợ quán), `notes`, `created_at`.
- **`suppliers`:** `id`, `code`, `name`, `contact_person`, `phone`, `address`, `bank_bin`, `bank_name`, `bank_account`, `bank_holder`, `total_purchased`, `debt_balance` (Công nợ quán còn nợ NCC), `notes`, `created_at`.

#### Bảng 9 & 10: `purchase_invoices` & `purchase_items` (Hoá đơn Nhập hàng & Thu máy cũ)
- **`purchase_invoices`:**
  - `id` (`INTEGER PK`), `invoice_code` (`TEXT UNIQUE` — VD: `HDN-20261201-001`)
  - `import_type` (`TEXT` — `'SUPPLIER'` nhập từ NCC | `'TRADE_IN'` thu mua máy cũ khách lẻ)
  - `supplier_id` (`INTEGER FK`), `seller_name` (`TEXT`), `seller_phone` (`TEXT`), `seller_id_card` (`TEXT`)
  - `subtotal` (`REAL`), `discount_amount` (`REAL`), `shipping_fee` (`REAL` — Chi phí vận chuyển đầu vào), `total_amount` (`REAL`)
  - `paid_cash` (`REAL`), `paid_bank` (`REAL`), `paid_total` (`REAL`), `debt_amount` (`REAL`)
  - `payment_method` (`TEXT`), `bank_account_id` (`INTEGER FK -> bank_accounts.id`)
  - `status` (`TEXT DEFAULT 'COMPLETED'` — `'COMPLETED'` | `'CANCELLED'`)
  - `notes` (`TEXT`), `invoice_date` (`TEXT`), `created_by` (`TEXT`), `created_at` (`TEXT`).
- **`purchase_items`:**
  - `id`, `purchase_invoice_id` (`FK`), `product_id` (`FK`), `product_sku`, `product_name`, `unit`, `tracking_type`, `quantity`, `unit_cost`, `allocated_ship_unit`, `effective_unit_cost`, `line_total`, `imeis_json` (`TEXT` — Mảng JSON các IMEI nhập ở dòng này), `notes`.

#### Bảng 11 & 12: `projects` & `project_items` (Quản lý Dự án & Build Tiền Thiết kế / Đầu vào / Giá bán)
- **`projects`:**
  - `id` (`INTEGER PK`), `project_code` (`TEXT UNIQUE` — VD: `DA-20261201-001`), `project_name` (`TEXT NOT NULL`)
  - `customer_id` (`INTEGER FK`), `customer_name` (`TEXT`), `customer_phone` (`TEXT`), `customer_address` (`TEXT`)
  - `status` (`TEXT` — `'DRAFT'` Nháp | `'QUOTED'` Đã báo giá | `'IN_PROGRESS'` Đang thi công | `'COMPLETED'` Đã xuất HĐ | `'CANCELLED'` Huỷ)
  - `material_cost_total` (`REAL` — Tổng tiền đầu vào thiết bị/vật tư)
  - `material_sell_total` (`REAL` — Tổng giá bán thiết bị/vật tư)
  - `design_cost_total` (`REAL` — Chi phí gốc bỏ ra cho phần thiết kế/thi công/thuê phụ)
  - `design_sell_total` (`REAL` — Tổng tiền thiết kế/lắp đặt thu của khách)
  - `other_expense` (`REAL` — Chi phí phát sinh khác của dự án)
  - `discount_amount` (`REAL`), `tax_pct` (`REAL`), `tax_amount` (`REAL`)
  - `total_input_cost` (`REAL` = `material_cost_total + design_cost_total + other_expense`)
  - `total_quote_price` (`REAL` = `material_sell_total + design_sell_total - discount_amount + tax_amount`)
  - `expected_profit` (`REAL` = `total_quote_price - total_input_cost`)
  - `profit_margin_pct` (`REAL` = `(expected_profit / total_quote_price) * 100`)
  - `deposit_received` (`REAL DEFAULT 0` — Tiền khách đã đặt cọc/tạm ứng)
  - `remaining_amount` (`REAL` — Số tiền còn phải thu)
  - `bank_account_id` (`INTEGER FK` — TK ngân hàng in lên báo giá dự án)
  - `start_date` (`TEXT`), `due_date` (`TEXT`), `converted_invoice_id` (`INTEGER`)
  - `scope_description` (`TEXT` — Mô tả yêu cầu thiết kế/kỹ thuật), `notes` (`TEXT`), `created_at`, `updated_at`.
- **`project_items`:**
  - `id`, `project_id` (`FK`), `row_type` (`TEXT` — `'MATERIAL'` Thiết bị/Linh kiện kho | `'EXTERNAL'` Vật tư mua ngoài | `'DESIGN'` Tiền thiết kế/Giải pháp | `'LABOR'` Công lắp đặt/Cài đặt | `'OTHER'` Phụ phí)
  - `product_id` (`INTEGER FK NULL`), `imei_id` (`INTEGER FK NULL`), `item_name` (`TEXT NOT NULL`), `spec_note` (`TEXT`), `unit` (`TEXT`)
  - `quantity` (`REAL DEFAULT 1`)
  - `unit_cost` (`REAL DEFAULT 0` — Đơn giá đầu vào), `total_cost` (`REAL`)
  - `unit_price` (`REAL DEFAULT 0` — Đơn giá báo khách), `total_price` (`REAL`)
  - `line_profit` (`REAL`), `warranty_months` (`INTEGER DEFAULT 0`).

#### Bảng 13 & 14: `sales_invoices` & `sales_items` (Hoá đơn Xuất / Bán hàng)
- **`sales_invoices`:**
  - `id` (`INTEGER PK`), `invoice_code` (`TEXT UNIQUE` — VD: `HDX-20261201-001`)
  - `invoice_type` (`TEXT` — `'RETAIL'` Bán lẻ | `'WHOLESALE'` Bán thợ | `'PROJECT'` Xuất từ Dự án | `'REPAIR'` Thanh toán sửa chữa)
  - `customer_id` (`INTEGER FK`), `customer_name` (`TEXT`), `customer_phone` (`TEXT`), `customer_address` (`TEXT`)
  - `project_id` (`INTEGER FK NULL`), `repair_ticket_id` (`INTEGER FK NULL`)
  - `goods_subtotal` (`REAL` — Tiền hàng hoá)
  - `design_service_total` (`REAL` — Tiền thiết kế / lắp đặt / dịch vụ trên hoá đơn)
  - `total_cost_amount` (`REAL` — Tổng giá vốn đầu vào của đơn để tính lãi)
  - `discount_pct` (`REAL`), `discount_amount` (`REAL`), `tax_pct` (`REAL`), `tax_amount` (`REAL`)
  - `tradein_deduct` (`REAL DEFAULT 0` — Trừ tiền thu máy cũ nếu đổi máy)
  - `deposit_deduct` (`REAL DEFAULT 0` — Trừ tiền khách đã đặt cọc trước ở Dự án)
  - `final_total` (`REAL` — Tổng giá trị hoá đơn sau giảm giá & thuế)
  - `amount_to_collect` (`REAL` — Số tiền thực cần thanh toán đợt này = `final_total - tradein_deduct - deposit_deduct`)
  - `paid_cash` (`REAL`), `paid_bank` (`REAL`), `paid_total` (`REAL`), `change_cash` (`REAL`), `debt_amount` (`REAL`)
  - `gross_profit` (`REAL` = `final_total - total_cost_amount`)
  - `payment_method` (`TEXT` — `'CASH'`, `'BANK_QR'`, `'MIXED'`, `'DEBT'`)
  - `bank_account_id` (`INTEGER FK -> bank_accounts.id` — TK ngân hàng gắn mã QR trên hoá đơn)
  - `qr_transfer_note` (`TEXT` — Nội dung chuyển khoản tự động, VD: `TLM HDX261201001`)
  - `status` (`TEXT DEFAULT 'COMPLETED'` — `'COMPLETED'` | `'CANCELLED'`)
  - `notes` (`TEXT`), `invoice_date` (`TEXT`), `created_by` (`TEXT`), `created_at` (`TEXT`).
- **`sales_items`:**
  - `id`, `sales_invoice_id` (`FK`), `item_type` (`'PRODUCT'` | `'DESIGN_SERVICE'`), `product_id` (`FK NULL`), `imei_id` (`FK NULL`), `imei_display` (`TEXT`), `item_name` (`TEXT`), `unit` (`TEXT`), `quantity` (`REAL`), `unit_cost` (`REAL`), `unit_price` (`REAL`), `discount_line` (`REAL`), `line_total` (`REAL`), `line_profit` (`REAL`), `warranty_months` (`INTEGER`), `warranty_expire_date` (`TEXT`).

#### Bảng 15: `repair_tickets` (Phiếu Tiếp nhận Sửa chữa & Bảo hành)
- `id`, `ticket_code` (`SC-20261201-001`), `ticket_type` (`'REPAIR'` | `'WARRANTY'`), `customer_id`, `customer_name`, `customer_phone`, `device_model`, `imei_serial`, `device_passcode`, `accessories`, `condition_in`, `problem_desc`, `diagnosis_note`, `parts_cost_total` (vốn linh kiện), `parts_price_total` (giá bán linh kiện), `labor_fee` (công sửa/thiết kế), `total_charge`, `paid_amount`, `bank_account_id`, `status` (`'RECEIVED'`, `'REPAIRING'`, `'DONE'`, `'DELIVERED'`, `'CANCELLED'`), `received_date`, `promised_date`, `delivered_date`, `parts_used_json`, `sales_invoice_id`, `notes`.

#### Bảng 16, 17, 18: `cashbook_transactions`, `stock_movements`, `audit_logs`
- **`cashbook_transactions`:** Ghi nhận đầy đủ mọi dòng tiền Vào (`INCOME`) / Ra (`EXPENSE`) trên Két tiền mặt (`CASH`) hoặc từng Tài khoản Ngân hàng (`BANK`), liên kết trực tiếp mã chứng từ (`HDX`, `HDN`, `DA`, `SC`, `PT`, `PC`).
- **`stock_movements`:** Thẻ kho lưu số lượng trước giao dịch, số lượng thay đổi (`+/-`), số lượng tồn sau giao dịch, mã chứng từ tham chiếu.
- **`audit_logs`:** Ghi nhận lịch sử thao tác quan trọng (tạo/huỷ hoá đơn, đổi giá, đổi thư mục lưu trữ, khôi phục DB).

---

## 3. Đặc tả Thuật toán Sinh Mã VietQR Chuyển Khoản (Chuẩn Napas247 EMVCo Offline)

Hệ thống tự tạo mã QR chuyển khoản động **không cần Internet**, tương thích 100% ứng dụng Mobile Banking tại Việt Nam:

1. **Chuẩn hoá dữ liệu đầu vào:**
   - `bank_bin`: Chuỗi 6 chữ số ngân hàng (VD: Vietcombank `970436`, MB Bank `970422`, Techcombank `970407`,ACB `970416`, BIDV `970418`, VietinBank `970415`, Agribank `970405`, VPBank `970432`, TPBank `970423`, Sacombank `970403`...).
   - `account_number`: Số tài khoản thụ hưởng.
   - `amount`: Số nguyên dương VNĐ cần thanh toán (VD: `amount_to_collect` còn lại của Hoá đơn Xuất hoặc số tiền đặt cọc Dự án).
   - `add_info`: Nội dung chuyển khoản không dấu, tối đa 50 ký tự (VD: `TLM HDX20261201001`).

2. **Cấu trúc chuỗi TLV EMVCo:**
   - `ID 00` = `"01"` (Phiên bản EMVCo)
   - `ID 01` = `"12"` nếu có số tiền (`amount > 0`), `"11"` nếu QR tĩnh (`amount == 0`)
   - `ID 38` (VietQR Napas):
     - `00` = `"A000000727"`
     - `01` = `TLV("00", bank_bin) + TLV("01", account_number)`
     - `02` = `"QRIBFTTA"`
   - `ID 53` = `"704"` (VNĐ)
   - `ID 54` = `str(int(round(amount)))` (chỉ thêm khi `amount > 0`)
   - `ID 58` = `"VN"`
   - `ID 62` = `TLV("08", ascii_clean(add_info))` (chỉ thêm khi có nội dung)
   - `ID 63` = `"6304"` + **CRC16-CCITT** (`poly=0x1021, init=0xFFFF`) tính trên toàn bộ chuỗi đứng trước và bao gồm `"6304"`.

---

## 4. Thiết kế Mẫu In Máy In & Mẫu Xuất Excel (Thương hiệu **Thành Lương Mobile**)

### 4.1. Mẫu Hoá đơn In trực tiếp & PDF (`K80`, `A5`, `A4`)
Tất cả mẫu in đều tự động lấy từ bảng `shop_settings`:
- **Header:** Logo (nếu có) + **THÀNH LƯƠNG MOBILE** + Khẩu hiệu + Địa chỉ + **Hotline / Zalo** *(tự động hiển thị các số điện thoại đã nhập trong Cài đặt)*.
- **Body:**
  - Thông tin khách hàng (Tên, SĐT, Địa chỉ) + Mã chứng từ + Ngày giờ lập.
  - Bảng danh mục hàng hoá & dịch vụ: `STT | Tên SP / Quy cách (IMEI) | ĐVT | SL | Đơn giá | Bảo hành | Thành tiền`.
  - Khu vực tổng hợp: `Tiền hàng` | `Tiền thiết kế / Lắp đặt` | `Chiết khấu` | `Đã cọc / Thu cũ` | **`TỔNG CẦN THANH TOÁN`** + *Bằng chữ Tiếng Việt*.
- **Khung Thanh toán Chuyển khoản (Cuối hoá đơn):**
  - Cột trái: Điều khoản bảo hành cửa hàng + Chữ ký Người mua / Đại diện **Thành Lương Mobile**.
  - Cột phải: **Ảnh Mã QR VietQR sắc nét** + Tên Ngân hàng + Số tài khoản + Chủ tài khoản + Nội dung chuyển khoản.

### 4.2. Xuất Excel Chuyên nghiệp (`openpyxl`)
- Định dạng sẵn khổ giấy in Excel (`fitToWidth = 1`), viền bảng mảnh đẹp, tiêu đề màu xanh đậm thương hiệu **Thành Lương Mobile**, số tiền định dạng `#,##0 "₫"`, giữ công thức Excel động (`=E12*F12`, `=SUM(...)`) và **nhúng ảnh PNG Mã QR chuyển khoản trực tiếp vào vùng chân bảng Excel**.
- Riêng với **Dự án & Thiết kế**:
  - **Xuất Excel Báo giá Khách hàng:** Ẩn toàn bộ cột *Giá đầu vào* và *Lợi nhuận*.
  - **Xuất Excel Hồ sơ Nội bộ Chủ quán:** Đầy đủ cột *Giá đầu vào*, *Chi phí thiết kế gốc*, *Giá bán*, *Lãi từng dòng*, *Tổng biên lợi nhuận (%)*.

---

## 5. Thiết kế Giao diện Chi tiết (10 Màn hình trong `MainWindow`)

1. **Thanh Header Trên cùng (Global Topbar):**
   - Hiển thị thương hiệu **THÀNH LƯƠNG MOBILE** + SĐT cửa hàng đang cấu hình.
   - Ô **Tìm kiếm toàn cục**: Nhập nhanh IMEI / Tên SP / SĐT khách $\rightarrow$ Mở tra cứu thông tin & bảo hành tức thì.
   - Nút chuyển đổi **`[👁️ Hiện Giá Vốn]` / `[🙈 Đang Ẩn Giá Vốn]`**: Áp dụng tức thời trên màn hình Bán hàng, Sản phẩm và Dự án khi có khách đứng xem cùng.
2. **Màn hình 1 - Tổng quan (Dashboard):** 6 thẻ KPI tài chính + Biểu đồ Doanh thu/Giá vốn/Lợi nhuận + Bảng cảnh báo tồn kho thấp & dự án sắp đến hạn + Số dư Tiền mặt & từng Ngân hàng.
3. **Màn hình 2 - Bán hàng POS & Xuất Hoá đơn:** Chia 2 cột (Cột trái: Tìm chọn SP/IMEI nhanh + Thêm dòng Tiền thiết kế/lắp đặt + Giỏ hàng; Cột phải: Chọn khách, Giảm giá, Chọn TK Ngân hàng hiện **VietQR trực tiếp**, Thanh toán, Nút `[In Hoá Đơn]` & `[Xuất Excel]`).
4. **Màn hình 3 - Quản lý Dự án & Build Tiền Thiết kế:** Danh sách dự án + Trình soạn thảo Bảng Build Dự án chuyên sâu (bóc tách Thiết bị kho / Vật tư ngoài / Tiền thiết kế / Công lắp đặt; tính tự động Tổng đầu vào vs Tổng báo giá vs Lãi ròng; Thu đặt cọc QR; Xuất Báo giá Khách / Xuất Nội bộ / Chuyển thành Hoá đơn Xuất).
5. **Màn hình 4 - Lịch sử Hoá đơn Xuất & Đổi trả:** Tra cứu, lọc ngày, xem lại chi tiết, in lại hoá đơn (chọn khổ K80/A5/A4), xuất lại Excel, hoặc Huỷ/Hoàn kho.
6. **Màn hình 5 - Nhập hàng & Hoá đơn Nhập (NCC + Thu mua máy cũ):** Lập phiếu nhập mới, nhập danh sách IMEI từng máy, phân bổ phí vận chuyển đầu vào, lưu CCCD người bán máy cũ, in phiếu nhập & xuất Excel.
7. **Màn hình 6 - Sản phẩm, Kho & Tra cứu IMEI:** Tab Danh sách sản phẩm/linh kiện + Tab Kho IMEI chi tiết từng máy + Tab Danh mục + Nhập/Xuất danh sách SP bằng Excel + Cân bằng kho.
8. **Màn hình 7 - Sửa chữa & Bảo hành:** Tra cứu hạn bảo hành theo IMEI/SĐT + Quản lý phiếu nhận máy sửa + In biên nhận & thanh toán sửa chữa.
9. **Màn hình 8 - Khách hàng, Nhà cung cấp & Công nợ:** Quản lý hồ sơ đối tác + Lập phiếu Thu nợ khách / Trả nợ NCC (có sinh QR thanh toán công nợ).
10. **Màn hình 9 - Tài khoản Ngân hàng & Sổ Quỹ Thu Chi:** Thêm/sửa/xoá Tài khoản ngân hàng (chọn từ danh mục 40+ ngân hàng VN chuẩn BIN Napas, xem trước mã QR test), quản lý Sổ quỹ Tiền mặt & Ngân hàng, lập Phiếu Thu/Chi chi phí cửa hàng (mặt bằng, điện nước...).
11. **Màn hình 10 - Báo cáo Lãi lỗ & Cài đặt Hệ thống (Đường dẫn, SĐT, Máy in, Backup):**
    - Tab **Báo cáo Kinh doanh:** Tổng hợp Doanh thu - Giá vốn đầu vào - Tiền thiết kế - Chi phí vận hành - Lợi nhuận ròng, xuất Sổ doanh thu Hộ kinh doanh ra Excel.
    - Tab **Cài đặt Cửa hàng & Máy in:** Sửa tên cửa hàng (**Thành Lương Mobile**), **thêm/sửa Số điện thoại chính & SĐT phụ/Zalo**, Địa chỉ, Logo, Chính sách bảo hành, Chọn Máy in & Khổ giấy mặc định.
    - Tab **Cài đặt Thư mục Lưu trữ & Sao lưu (Hỗ trợ EXE):** Tuỳ chỉnh `Thư mục Dữ liệu SQLite`, `Thư mục Xuất Excel/PDF`, `Thư mục Sao lưu`, bật/tắt *Chế độ Portable*, Sao lưu & Khôi phục 1-click.

---

## 6. Thiết kế Quy trình Đóng gói `.EXE` (`PyInstaller`)

Dự án cung cấp sẵn kịch bản đóng gói tự động `build_exe.py` và cấu hình `ThanhLuongMobile.spec`:
- Hỗ trợ đóng gói **trên Windows ra `dist/ThanhLuongMobile/ThanhLuongMobile.exe`** (hoặc bản 1 file `ThanhLuongMobile_Single.exe`) không hiện cửa sổ đen console (`--windowed`).
- Hỗ trợ đóng gói **trên macOS ra `dist/ThanhLuongMobile.app`**.
- Tự động gom đủ hidden-imports cho `PySide6`, `openpyxl`, `qrcode`, `PIL`, `sqlite3` và thư mục assets.
