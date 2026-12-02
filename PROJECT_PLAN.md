# KẾ HOẠCH DỰ ÁN (PROJECT PLAN)
## Phần mềm Desktop Quản lý Cửa hàng Điện thoại, Đồ Điện tử & Dự án Thiết kế

> **Phiên bản tài liệu:** 1.0 (Bản khung chờ duyệt)  
> **Nền tảng:** Desktop Application (macOS & Windows)  
> **Ngôn ngữ & CSDL:** Python 3.12 + SQLite3 (Local Database)  
> **Quy mô áp dụng:** Cá nhân kinh doanh / 1 Hộ kinh doanh (Bán lẻ + Thu mua/Nhập hàng + Sửa chữa/Bảo hành + Làm Dự án/Thiết kế lắp đặt)

---

## 1. Tổng quan & Mục tiêu Dự án

### 1.1. Bối cảnh & Bài toán thực tế
Đối với mô hình **cá nhân hoặc 1 hộ kinh doanh quán điện thoại và đồ điện tử**, hoạt động hàng ngày không chỉ dừng ở việc bán lẻ một món hàng mà kết hợp nhiều nghiệp vụ đặc thù:
1. **Hàng hoá đa dạng cách quản lý:** Vừa có máy móc giá trị cao phải quản lý đích danh từng **IMEI / Serial Number** (điện thoại mới/cũ, máy tính bảng, thiết bị điện tử), vừa có linh kiện/phụ kiện quản lý theo **số lượng & mã vạch** (cáp, sạc, ốp lưng, IC, pin, dây dẫn, vật tư...).
2. **Quản lý Dự án & Build chi phí thiết kế:** Ngoài bán đứt tại quầy, cửa hàng còn nhận **làm dự án / combo thiết bị / thiết kế mạch - lắp đặt hệ thống điện tử**, cần bảng tính tách bạch giữa **Giá đầu vào (giá vốn vật tư/thiết bị)**, **Tiền công thiết kế / lắp đặt / gia công**, và **Giá bán báo khách** để tính chính xác lợi nhuận trước khi chốt đơn.
3. **Thanh toán & Chứng từ linh hoạt:** Cần quản lý **nhiều tài khoản ngân hàng**, tự động gắn thông tin tài khoản + **mã QR chuyển khoản động (VietQR)** đúng số tiền lên hoá đơn; hỗ trợ **xuất ra Excel** chỉnh sửa/lưu trữ hoặc **in trực tiếp ra máy in** (máy in bill nhiệt K80/K58 và máy in văn phòng A5/A4).
4. **Nhẹ, nhanh, không tốn phí duy trì hàng tháng:** Dữ liệu lưu hoàn toàn trên máy cá nhân bằng **SQLite**, chạy mượt khi không có mạng Internet, dễ dàng sao lưu thành 1 file duy nhất.

### 1.2. Mục tiêu cốt lõi của hệ thống
- **Đầy đủ quy trình khép kín:** Nhập hàng (Hoá đơn nhập) $\rightarrow$ Quản lý kho & IMEI $\rightarrow$ Build dự án / Thiết kế hoặc Bán lẻ POS (Hoá đơn xuất) $\rightarrow$ Bảo hành / Sửa chữa $\rightarrow$ Thu chi & Công nợ $\rightarrow$ Báo cáo lãi lỗ thực tế.
- **Kiểm soát chặt dòng tiền & biên lợi nhuận:** Luôn nắm rõ *Tiền đầu vào (Giá vốn)* - *Tiền thiết kế/dịch vụ* - *Giá bán ra* - *Lãi gộp* - *Chi phí vận hành* - *Lãi ròng bỏ túi*. Có chế độ **ẩn nhanh giá vốn (👁️)** trên màn hình khi ngồi làm việc trực tiếp trước mặt khách hàng.
- **Tự động hoá In ấn & Thanh toán QR:** 1 cú nhấp chuột để xem trước bản in (Print Preview), in hoá đơn kèm mã **VietQR tự điền sẵn số tiền + nội dung chuyển khoản**, hoặc xuất ra file **Excel (`.xlsx`)** có định dạng chuẩn kèm ảnh QR.

---

## 2. Đề xuất Công nghệ (Tech Stack) & Kiến trúc Hệ thống

### 2.1. Bảng lựa chọn công nghệ tối ưu

| Thành phần | Công nghệ đề xuất | Lý do lựa chọn cho dự án này |
| :--- | :--- | :--- |
| **Ngôn ngữ lõi** | **Python 3.12** | Phù hợp môi trường máy hiện tại, hệ sinh thái thư viện xử lý Excel/PDF/QR/SQL cực mạnh. |
| **Giao diện Desktop (GUI)** | **PySide6 (Qt6 chính thức)** | Hiển thị bảng dữ liệu lớn mượt mà, giao diện hiện đại trên macOS/Windows, **hỗ trợ gốc hộp thoại Máy in & Xem trước bản in (`QPrinter`, `QPrintPreviewDialog`)** cho cả khổ K80, A5, A4. |
| **Cơ sở dữ liệu Local** | **SQLite 3** (`WAL Mode`) | Nhẹ, không cần cài SQL Server, toàn bộ dữ liệu nằm gọn trong 1 file `.db`, dễ copy/backup, chịu tải thoải mái hàng trăm nghìn hoá đơn cho hộ kinh doanh. |
| **Tầng truy xuất DB** | **SQLAlchemy 2.x** + SQL thuần tối ưu cho báo cáo | Quản lý cấu trúc bảng rõ ràng, an toàn giao dịch (`Transaction` chống lệch kho khi lỗi giữa chừng), dễ nâng cấp tính năng về sau. |
| **Mã QR Ngân hàng** | **`qrcode` + `Pillow` + Chuẩn EMVCo VietQR** | **Tự sinh mã QR chuyển khoản chuẩn Napas247 ngay cả khi mất mạng Internet** (đúng Ngân hàng + Số TK + Số tiền + Nội dung HĐ), quét được bằng mọi App Ngân hàng Việt Nam. |
| **Xuất / Nhập Excel** | **`openpyxl`** | Tạo file `.xlsx` có căn chỉnh khung viền, màu sắc, giữ công thức tính tổng `SUM`, và **chèn trực tiếp ảnh QR ngân hàng vào sheet Excel**. |
| **In ấn & Xuất PDF** | **`QtPrintSupport` + HTML/CSS Template (hoặc `ReportLab`)** | Thiết kế mẫu hoá đơn đẹp, dễ tuỳ biến khổ giấy (Bill nhiệt K58/K80, Phiếu A5 ngang/dọc, Báo giá dự án A4), đọc số tiền bằng chữ Tiếng Việt tự động. |
| **Biểu đồ thống kê** | **`PySide6-QtCharts`** hoặc **`Matplotlib`** | Vẽ biểu đồ doanh thu - chi phí - lợi nhuận trực quan ngay trên Dashboard offline. |
| **Đóng gói ứng dụng** | **`PyInstaller`** | Đóng gói thành ứng dụng độc lập (`.app` trên macOS / `.exe` trên Windows) để bấm đúp mở dùng ngay. |

> [!TIP]
> **Phương án GUI dự phòng:** Nếu bạn muốn giao diện code thuần Python cực gọn nhẹ hơn Qt, có thể đổi `PySide6` sang `CustomTkinter` (khi đó phần in ấn sẽ xuất qua PDF/Excel rồi gọi lệnh in hệ thống của macOS/Windows). Tuy nhiên, **`PySide6` được khuyến nghị số 1** vì có trình quản lý máy in và bảng tính giá chuyên nghiệp hơn hẳn.

### 2.2. Kiến trúc tổng thể hệ thống

```mermaid
flowchart TB
    subgraph UI["Tầng Giao Diện Desktop (PySide6 Views & Dialogs)"]
        UI_Dash["Dashboard Tổng quan"]
        UI_Prod["Sản phẩm, Kho & IMEI"]
        UI_In["Hoá đơn Nhập kho"]
        UI_Out["POS Bán lẻ & Hoá đơn Xuất"]
        UI_Proj["Quản lý Dự án & Build Thiết kế"]
        UI_Repair["Sửa chữa & Bảo hành"]
        UI_Fin["Ngân hàng, Sổ quỹ & Công nợ"]
        UI_Sys["Cấu hình Máy in & Sao lưu"]
    end

    subgraph BLL["Tầng Nghiệp Vụ & Dịch Vụ (Business Logic / Services)"]
        Svc_Inv["Inventory & IMEI Service"]
        Svc_Order["Purchase & Sales Invoice Service"]
        Svc_Cost["Project & Design Costing Engine"]
        Svc_QR["VietQR EMVCo Generator"]
        Svc_Print["Print Preview & Thermal/A4 Printer Engine"]
        Svc_Excel["Excel Import/Export Engine (openpyxl)"]
        Svc_Backup["SQLite Auto-Backup & Restore Service"]
    end

    subgraph DAL["Tầng Lưu Trữ Local (Data Layer)"]
        DB[("SQLite Database\n(shop_management.db - WAL Mode)")]
        Files["Thư mục Local\n(Ảnh SP / Logo / File Xuất Excel & PDF / Bản Backup)"]
    end

    UI --> BLL
    BLL --> DAL
    Svc_Print --> Printer["Máy in Bill K80 / Máy in A4-A5"]
    Svc_Excel --> ExcelFile["File Hoá đơn & Báo cáo (.xlsx)"]
```

---

## 3. Danh sách Chức năng Chi tiết (10 Phân hệ Nghiệp vụ)

Hệ thống được thiết kế đầy đủ từ cơ bản đến nâng cao dành riêng cho **quán điện thoại, đồ điện tử & làm dự án kỹ thuật**:

### Phân hệ 1: Bàn làm việc Tổng quan (Smart Dashboard)
- **Thẻ chỉ số thời gian thực:** Doanh thu hôm nay / tháng này, Giá vốn đầu vào, Tiền công thiết kế & sửa chữa, Lợi nhuận gộp, Chi phí ngoài, **Lợi nhuận ròng thực nhận**.
- **Số dư tức thời:** Tổng tiền mặt tại quầy + Số dư từng Tài khoản Ngân hàng.
- **Biểu đồ trực quan:** Biểu đồ cột/đường so sánh Doanh thu - Giá vốn - Lợi nhuận theo tuần/tháng; Biểu đồ tròn cơ cấu nguồn thu (Bán máy / Phụ kiện / Dự án & Thiết kế / Sửa chữa).
- **Cảnh báo thông minh:** Mặt hàng chạm mức tồn kho tối thiểu, Dự án sắp tới hạn bàn giao, Phiếu sửa máy hẹn trả khách trong ngày, Khoản nợ đến hạn thu/trả.

### Phân hệ 2: Quản lý Sản phẩm, Linh kiện & Kho IMEI/Serial
- **Danh mục đa cấp & Thương hiệu:** Điện thoại (iPhone, Samsung, Xiaomi...), Máy tính bảng, Phụ kiện, Linh kiện sửa chữa, Mạch/Thiết bị điện tử, Vật tư lắp đặt...
- **Hỗ trợ song song 2 cơ chế quản lý hàng hoá:**
  1. **Quản lý theo Serial / IMEI (Đích danh từng máy):** Lưu IMEI 1, IMEI 2, Số Serial, Màu sắc, Dung lượng (RAM/ROM), Tình trạng máy (*Mới 100% / Like New 99% / Máy cũ thu lại / Linh kiện bóc máy*), Tình trạng Pin (%), **Giá nhập đích danh của đúng chiếc máy đó**, Nhà cung cấp, Thời hạn bảo hành mặc định.
  2. **Quản lý theo Số lượng & Mã vạch (Phụ kiện / Vật tư):** Mã SKU/Barcode, Đơn vị tính (Cái, Bộ, Mét, Cuộn...), Tồn kho hiện tại, Tồn tối thiểu, **Giá đầu vào bình quân / Giá nhập gần nhất**, **Giá bán lẻ**, **Giá bán thợ / bán sỉ**.
- **Quản lý hình ảnh & Thông số kỹ thuật** của từng sản phẩm.
- **In tem nhãn sản phẩm:** Tạo tem mã vạch/QR nhỏ chứa Tên SP + Thông số + Giá bán để dán lên máy/kệ trưng bày.
- **Kiểm kho (Stocktake):** Lập phiếu kiểm kê thực tế, tự động cân bằng kho và ghi nhận chênh lệch thừa/thiếu.

### Phân hệ 3: Quản lý Nhập hàng & Hoá đơn Nhập (Purchase / Stock-In)
- **Tạo Hoá đơn Nhập từ Nhà cung cấp:**
  - Chọn Nhà cung cấp (hoặc tạo nhanh NCC mới ngay trên màn hình nhập).
  - Thêm sản phẩm có sẵn hoặc tạo nhanh mặt hàng mới chưa có trong danh mục.
  - Nhập danh sách IMEI hàng loạt (hỗ trợ bắn mã vạch hoặc dán nhiều dòng IMEI cùng lúc).
  - Quản lý chi phí đầu vào: **Đơn giá nhập**, Chiết khấu nhà cung cấp, **Chi phí vận chuyển / phí nhập hàng** (tự động phân bổ vào giá vốn đầu vào của lô hàng nếu chọn).
- **Thu mua máy cũ từ khách lẻ / Thu cũ đổi mới (Trade-in):**
  - Ghi nhận thông tin người bán lại máy (Họ tên, SĐT, Số CCCD, Tình trạng máy lúc thu, Ghi chú nguồn gốc) để đảm bảo an toàn pháp lý cho hộ kinh doanh.
- **Thanh toán Hoá đơn Nhập:** Trả đủ tiền mặt, chuyển khoản (trừ trực tiếp từ TK ngân hàng của quán), hoặc trả 1 phần và ghi vào **Công nợ phải trả NCC**.
- **In Phiếu Nhập Kho (A4/A5) & Xuất Excel Hoá đơn Nhập.**
- **Xuất trả hàng nhập** khi phát hiện hàng lỗi trả lại Nhà cung cấp.

### Phân hệ 4: Bán hàng POS & Hoá đơn Xuất (Sales / Stock-Out)
- **Giao diện lập Hoá đơn Xuất nhanh:**
  - Tìm kiếm tức thời theo Tên sản phẩm, Mã SKU, Quét Barcode, hoặc gõ **4-6 số cuối IMEI** để chọn đúng máy xuất bán.
  - Tự động điền Giá bán lẻ (hoặc chuyển sang Giá thợ/sỉ bằng 1 click).
  - **Chế độ "Mắt thần Chủ quán" (👁️ Bật/Tắt 1 chạm):** Hiển thị hoặc ẩn ngay cột *Giá đầu vào (Giá vốn)* và *Tiền lãi nhẩm tính của đơn hàng* để chủ quán dễ dàng cân đối giảm giá cho khách mà không sợ bán dưới giá vốn, đồng thời không lộ giá nhập khi khách nhìn vào màn hình.
  - Cho phép thêm trực tiếp các dòng **Phí thiết kế / Công lắp đặt / Cài đặt phần mềm / Dán cường lực / Vận chuyển** vào cùng hoá đơn xuất.
  - Hỗ trợ Chiết khấu theo dòng hoặc Chiết khấu tổng đơn (% hoặc VNĐ), Thuế VAT tuỳ chọn (0% / Kê khai khoán / Xuất kèm phụ phí).
  - Ghi nhận **Thời hạn bảo hành** cho từng món trên hoá đơn (VD: Thân máy 6 tháng, Bộ sạc 3 tháng, Ốp lưng không bảo hành).
- **Thanh toán đa phương thức & Sinh QR tự động:**
  - Tiền mặt (tự tính tiền thừa trả khách).
  - Chuyển khoản ngân hàng: Chọn tài khoản nhận tiền $\rightarrow$ **Hiển thị ngay Mã VietQR lớn trên màn hình** chứa sẵn đúng số tiền cần thu + mã hoá đơn để khách quét tại quầy.
  - Thanh toán kết hợp (VD: Khách trả một phần tiền mặt + phần còn lại quét QR chuyển khoản, hoặc trừ tiền Thu máy cũ đổi máy mới).
  - Bán thiếu / Trả góp cửa hàng: Ghi nhận số tiền trả trước, số tiền còn nợ tự động chuyển sang **Sổ công nợ phải thu**.
- **Sửa / Huỷ / Đổi trả Hoá đơn Xuất:** Hoàn kho tự động (khôi phục trạng thái IMEI về kho hoặc kho hàng lỗi) và điều chỉnh lại sổ quỹ minh bạch, có lưu vết lịch sử.

### Phân hệ 5: Quản lý Dự án & Build Tiền Thiết kế / Báo giá (Project & Cost Builder) ⭐
*(Phân hệ chuyên biệt giải quyết bài toán quản lý dự án & tính toán tiền đầu vào - tiền thiết kế - giá bán)*
- **Quản lý Hồ sơ Dự án:** Mã dự án, Tên dự án (VD: *Lắp đặt hệ thống điện tử phòng lab / Build bộ thiết bị livestream / Thiết kế mạch điều khiển tự động*), Khách hàng, Ngày bắt đầu, Hạn bàn giao, Trạng thái (`Khảo sát & Nháp` $\rightarrow$ `Đã gửi báo giá` $\rightarrow$ `Đang thực hiện` $\rightarrow$ `Hoàn thành & Xuất HĐ` $\rightarrow$ `Huỷ`).
- **Bảng Build Cấu hình & Dự toán Chi phí (Costing Builder):**
  - **Nhóm 1 - Thiết bị & Linh kiện đưa vào dự án:**
    - Chọn sản phẩm từ kho (hoặc thêm vật tư đặt mua ngoài dự án).
    - Cột nội bộ: `Số lượng` $\times$ `Đơn giá đầu vào (Giá vốn)` = `Tổng vốn vật tư`.
    - Cột báo khách: `Số lượng` $\times$ `Đơn giá bán đề xuất` = `Thành tiền thiết bị`.
  - **Nhóm 2 - Chi phí Thiết kế, Kỹ thuật & Lắp đặt:**
    - Thêm nhiều hạng mục dịch vụ: *Tiền thiết kế giải pháp/bản vẽ/mạch*, *Công lập trình/cài đặt*, *Công thi công lắp đặt*, *Chi phí đi lại/vận chuyển*, *Chi phí dự phòng bảo hành*.
    - Tách rõ: `Chi phí gốc bỏ ra` (nếu thuê ngoài/vật tư phụ) và `Giá thu khách hàng (Tiền thiết kế báo khách)`.
  - **Nhóm 3 - Bảng Tổng kết Hiệu quả Dự án (Tự động tính realtime):**
    - `Tổng tiền đầu vào (Vốn thiết bị + Chi phí gốc)`
    - `Tổng tiền thiết kế & dịch vụ thu khách`
    - `Tổng giá bán toàn dự án (Sau chiết khấu)`
    - **`Lợi nhuận ròng dự kiến (VNĐ)` & `Tỷ suất lợi nhuận (%)`** — Cảnh báo đổi màu đỏ nếu biên lợi nhuận thấp hơn ngưỡng mong muốn!
- **Quản lý Tạm ứng / Đặt cọc Dự án theo tiến độ:** Đợt 1 đặt cọc 30%, Đợt 2 giao hàng 50%, Đợt 3 nghiệm thu 20% — mỗi đợt đều in được Phiếu thu / Hoá đơn tạm ứng kèm **QR chuyển khoản đúng số tiền đợt đó**.
- **2 Chế độ Xuất file & Chuyển đổi 1-Click:**
  - *Xuất Báo giá gửi khách (PDF / In A4 / Excel):* Tự động **ẩn sạch cột Giá đầu vào & Lợi nhuận**, trình bày chuyên nghiệp kèm thông tin Ngân hàng + QR đặt cọc.
  - *Xuất Bảng tính Nội bộ (Excel):* Giữ đầy đủ Giá đầu vào, Tiền thiết kế, Giá bán, Công thức tính lãi để chủ quán lưu hồ sơ dự án.
  - *Chốt Dự án $\rightarrow$ Chuyển thành Hoá đơn Xuất:* Tự động trừ kho các thiết bị/linh kiện đã dùng và ghi nhận doanh thu chính thức.

### Phân hệ 6: Tiếp nhận Sửa chữa & Quản lý Bảo hành (Warranty & Repair)
- **Tra cứu Bảo hành siêu tốc:** Nhập SĐT khách hoặc quét/nhập IMEI $\rightarrow$ Hiển thị ngay lịch sử mua hàng, ngày hết hạn bảo hành, các lần đã bảo hành trước đó.
- **Phiếu Tiếp nhận Sửa chữa / Bảo hành:**
  - Ghi nhận máy khách mang tới: Tên máy, IMEI, Phụ kiện kèm theo, Tình trạng ngoại hình lúc nhận (trầy xước, nứt kính...), Mật khẩu máy (nếu khách cung cấp để test), Lỗi khách mô tả, Kỹ thuật viên kiểm tra, Báo giá dự kiến, Ngày hẹn trả.
  - Chọn linh kiện xuất từ kho để thay thế (tính vào **Giá đầu vào sửa chữa**) + Nhập **Tiền công sửa chữa / thiết kế lại** $\rightarrow$ Tính tổng tiền thu khách.
  - In **Phiếu Biên Nhận Sửa Chữa** (giao khách giữ) và **Hoá đơn Thanh toán Sửa chữa + QR chuyển khoản** khi khách nhận lại máy.

### Phân hệ 7: Quản lý Tài khoản Ngân hàng & Trung tâm In ấn / Xuất Excel ⭐
- **Quản lý Đa Tài khoản Ngân hàng:**
  - Thêm không giới hạn tài khoản ngân hàng của chủ quán / hộ kinh doanh (Ngân hàng, Mã BIN Napas, Số tài khoản, Chủ tài khoản, Chi nhánh, Ghi chú mục đích sử dụng: *TK nhận tiền bán lẻ*, *TK nhận tiền dự án*...).
  - Đặt 1 tài khoản làm **Mặc định**, đồng thời cho phép đổi sang tài khoản khác ngay tại lúc in hoá đơn.
  - Xem trước (Test) mã **VietQR** ngay trong màn hình cấu hình để kiểm tra bằng điện thoại thật.
- **Trung tâm Cấu hình Máy in & Mẫu Hoá đơn:**
  - Chọn máy in kết nối trực tiếp với máy tính (USB / LAN / Wifi / Bluetooth).
  - Hỗ trợ sẵn các mẫu chuẩn:
    1. **Mẫu Bill Nhiệt K80 (80mm) & K58 (58mm):** Dành cho máy in hoá đơn mini tại quầy (Hiển thị Logo quán, Chi tiết hàng, Tiền thiết kế, Tổng tiền, Thông tin Ngân hàng + Mã QR sắc nét cuối bill).
    2. **Mẫu Hoá đơn Xuất kiêm Phiếu Bảo Hành A5 / A4:** Dành cho bán điện thoại, đồ điện tử giá trị cao (Có cột IMEI, Thời hạn bảo hành, Điều khoản bảo hành của quán, Đọc số tiền bằng chữ, Chữ ký 2 bên + Khung VietQR).
    3. **Mẫu Báo giá Dự án & Thiết kế A4:** Bố cục sang trọng chia tách phần Thiết bị và phần Chi phí Thiết kế/Thi công.
    4. **Mẫu Hoá đơn Nhập kho A4 / A5.**
  - **Xem trước khi in (Print Preview)** + Xuất thẳng ra **PDF** hoặc **Excel (`.xlsx`)** chỉ với 1 nút bấm.

### Phân hệ 8: Khách hàng, Nhà cung cấp & Sổ Công nợ
- **Danh bạ Khách hàng:** Phân nhóm (Khách lẻ, Khách dự án, Thợ/Đại lý), lưu lịch sử toàn bộ đơn mua, dự án đã làm, máy đã sửa, tổng doanh số đóng góp.
- **Danh bạ Nhà cung cấp:** Lưu thông tin liên hệ, TK ngân hàng của NCC (hỗ trợ tạo luôn QR để chủ quán quét trả tiền hàng cho NCC nhanh không sợ gõ nhầm số TK!).
- **Quản lý Công nợ 2 chiều:**
  - *Công nợ Phải thu (Khách nợ quán)* & *Công nợ Phải trả (Quán nợ NCC)*.
  - Thu nợ / Trả nợ từng đợt, tự động cập nhật số dư nợ còn lại và in Biên nhận thanh toán công nợ kèm QR.

### Phân hệ 9: Sổ Quỹ Tiền mặt - Ngân hàng & Quản lý Thu Chi
- Tự động đồng bộ mọi giao dịch thu/chi từ Hoá đơn Xuất, Hoá đơn Nhập, Đặt cọc Dự án, Sửa chữa, Thu/Trả nợ vào đúng **Quỹ tiền mặt** hoặc **Từng Tài khoản Ngân hàng** tương ứng.
- Cho phép tạo **Phiếu Thu / Phiếu Chi vận hành** (Tiền thuê mặt bằng, tiền điện, internet, mua túi nilon/hộp đóng gói, phí ship hàng, ăn uống tiếp khách...) để hạch toán chính xác **Lãi ròng thực tế cuối tháng**.
- Chuyển quỹ nội bộ (Rút tiền ngân hàng nhập quỹ tiền mặt hoặc nộp tiền mặt vào ngân hàng).

### Phân hệ 10: Báo cáo Thống kê, Thuế Hộ Kinh Doanh & An toàn Dữ liệu
- **Hệ thống Báo cáo đa chiều (Lọc theo Ngày / Tuần / Tháng / Quý / Năm / Tuỳ chọn):**
  - Báo cáo Kết quả kinh doanh (Doanh thu bán hàng + Doanh thu thiết kế/sửa chữa - Giá vốn hàng bán - Chi phí vận hành = Lợi nhuận ròng).
  - Báo cáo Lợi nhuận chi tiết theo từng Hoá đơn & từng Dự án.
  - Báo cáo Xuất - Nhập - Tồn kho & Tổng giá trị vốn đang nằm trong kho.
  - Xuất **Sổ chi tiết doanh thu bán hàng hoá, dịch vụ** ra Excel (hỗ trợ hộ kinh doanh lưu trữ sổ sách kế toán đơn giản).
- **Bảo mật & Sao lưu SQLite:**
  - Chế độ phân quyền gọn nhẹ: **Chủ hộ kinh doanh** (toàn quyền) & **Nhân viên phụ quán** (chỉ lập đơn bán/sửa chữa, không xem được báo cáo lãi lỗ & giá đầu vào, không tự ý xoá hoá đơn đã thanh toán).
  - **Auto-Backup:** Tự động sao lưu cơ sở dữ liệu SQLite mỗi ngày ra thư mục an toàn (có thể trỏ vào thư mục iCloud Drive / Google Drive trên Mac để tự đồng bộ lên mây miễn phí!) + Nút Khôi phục dữ liệu (Restore) nhanh chóng.

---

## 4. Khung Dữ liệu SQLite Sơ bộ (High-Level Entities)

*(Chi tiết từng cột, kiểu dữ liệu, khoá ngoại, ràng buộc và Index sẽ được đặc tả đầy đủ trong tài liệu `DETAIL_DESIGN.md` ở bước tiếp theo)*

```mermaid
erDiagram
    CATEGORIES ||--o{ PRODUCTS : phan_loai
    PRODUCTS ||--o{ PRODUCT_IMEIS : quan_ly_imei
    SUPPLIERS ||--o{ PURCHASE_INVOICES : cung_cap
    PURCHASE_INVOICES ||--|{ PURCHASE_ITEMS : chi_tiet_nhap
    CUSTOMERS ||--o{ PROJECTS : dat_du_an
    PROJECTS ||--|{ PROJECT_COST_ITEMS : build_gia_va_thiet_ke
    CUSTOMERS ||--o{ SALES_INVOICES : mua_hang
    PROJECTS ||--o{ SALES_INVOICES : chuyen_thanh_hd_xuat
    BANK_ACCOUNTS ||--o{ SALES_INVOICES : nhan_chuyen_khoan_qr
    SALES_INVOICES ||--|{ SALES_ITEMS : chi_tiet_xuat
    CUSTOMERS ||--o{ REPAIR_TICKETS : sua_chua_bao_hanh
    BANK_ACCOUNTS ||--o{ CASHBOOK_TRANSACTIONS : ghi_so_quy
```

Hệ thống dự kiến gồm **16 bảng SQLite chuẩn hoá**, chia làm 5 nhóm:
1. **Nhóm Hệ thống & Ngân hàng:** `shop_settings` (Thông tin quán & cấu hình máy in), `users` (Tài khoản Chủ/Nhân viên), `bank_accounts` (Tài khoản ngân hàng & cấu hình VietQR), `audit_logs` (Nhật ký thao tác).
2. **Nhóm Danh mục & Kho:** `categories` (Danh mục), `products` (Sản phẩm & định mức giá đầu vào/giá bán), `product_imeis` (Kho theo dõi vòng đời từng IMEI/Serial), `stock_movements` (Thẻ kho truy vết mọi biến động).
3. **Nhóm Hoá đơn Nhập & Xuất:** `purchase_invoices` (Hoá đơn nhập), `purchase_items` (Chi tiết dòng nhập), `sales_invoices` (Hoá đơn xuất - gắn mã ngân hàng QR, phí thiết kế, chiết khấu), `sales_items` (Chi tiết dòng xuất & hạn bảo hành).
4. **Nhóm Dự án & Sửa chữa:** `projects` (Hồ sơ dự án), `project_items` (Bảng build vật tư + tiền thiết kế + giá đầu vào + giá bán), `repair_tickets` (Phiếu sửa chữa & bảo hành).
5. **Nhóm Đối tác & Tài chính:** `customers` (Khách hàng & dư nợ), `suppliers` (Nhà cung cấp & dư nợ), `cashbook_transactions` (Sổ quỹ thu chi tiền mặt & ngân hàng).

---

## 5. Khung Bố cục Giao diện (UI Skeleton) & Luồng In ấn

### 5.1. Bố cục màn hình chính Desktop (1366x768 trở lên, tối ưu Retina macOS)
```text
+-----------------------------------------------------------------------------------+
| [Logo Quán] QUẢN LÝ ĐIỆN THOẠI & ĐỒ ĐIỆN TỬ    [Tìm nhanh IMEI/SP/HĐ...] [👁️ Giá vốn] [Admin] |
+--------------------+--------------------------------------------------------------+
| MENU ĐIỀU HƯỚNG    | VÙNG LÀM VIỆC CHÍNH (MAIN WORKSPACE)                         |
|                    |                                                              |
| 1. Tổng quan       |  +--------------------------------------------------------+  |
| 2. Bán hàng (POS)  |  | Thanh công cụ: [+ Thêm mới] [Nhập Excel] [Xuất Excel]  |  |
| 3. Dự án & Thiết kế|  |                [Xem trước & In] [Lọc dữ liệu...]       |  |
| 4. Hoá đơn Xuất    |  +--------------------------------------------------------+  |
| 5. Nhập hàng       |  |                                                        |  |
| 6. Sản phẩm & IMEI |  |   Bảng dữ liệu / Form lập Hoá đơn / Bảng Build Dự án   |  |
| 7. Sửa chữa & BH   |  |                                                        |  |
| 8. Khách & NCC     |  |                                                        |  |
| 9. Ngân hàng & Quỹ |  +--------------------------------------------------------+  |
| 10. Báo cáo        |  | Thanh tổng kết chân trang: Tổng vốn | Thiết kế | Tổng thu |  |
| 11. Cài đặt & In   |  +--------------------------------------------------------+  |
+--------------------+--------------------------------------------------------------+
| Trạng thái: DB SQLite Online | Máy in mặc định: Sẵn sàng | Sao lưu gần nhất: Hôm nay |
+-----------------------------------------------------------------------------------+
```

### 5.2. Luồng Xuất Hoá đơn + Mã QR + In / Xuất Excel
```mermaid
sequenceDiagram
    actor Owner as Chủ quán
    participant App as App Python (POS / Dự án)
    participant DB as SQLite Local
    participant QR as Bộ tạo VietQR (EMVCo)
    participant Out as Máy in / File Excel

    Owner->>App: Chọn SP/IMEI + Nhập Tiền thiết kế + Chọn TK Ngân hàng
    App->>App: Tự động tính: Tổng vốn đầu vào, Tổng giá bán, Lợi nhuận
    Owner->>App: Bấm "Lưu & Xuất Hoá đơn"
    App->>DB: Lưu Hoá đơn + Trừ tồn kho/Cập nhật IMEI + Ghi sổ quỹ/Công nợ
    App->>QR: Truyền (Mã BIN NH + Số TK + Số tiền cần thu + Nội dung Mã HĐ)
    QR-->>App: Trả về ảnh Mã QR chuẩn Napas sắc nét (Offline 100%)
    alt Chọn In Máy In (K80 / A5 / A4)
        App->>Out: Mở Print Preview -> Gửi lệnh in kèm Logo & Mã QR ra máy in
    else Chọn Xuất Excel (.xlsx)
        App->>Out: Tạo file Excel định dạng chuẩn + Nhúng ảnh Mã QR vào cuối bảng
    end
```

---

## 6. Cấu trúc Thư mục Dự án Dự kiến

```text
quanlidienthoai/
├── docs/
│   ├── PROJECT_PLAN.md          # Kế hoạch tổng thể dự án
│   └── DETAIL_DESIGN.md         # Thiết kế chi tiết (Database, UI, Luồng xử lý)
├── app/
│   ├── main.py                  # Điểm khởi chạy ứng dụng Desktop
│   ├── config.py                # Cấu hình đường dẫn, hằng số hệ thống
│   ├── database/
│   │   ├── connection.py        # Kết nối SQLite (WAL mode, Foreign Keys)
│   │   ├── models.py            # Định nghĩa 16 bảng dữ liệu
│   │   ├── migrations.py        # Khởi tạo & nâng cấp DB tự động
│   │   └── seed_data.py         # Dữ liệu mẫu ban đầu (Danh sách Ngân hàng VN, Danh mục cơ bản)
│   ├── services/
│   │   ├── product_service.py   # Nghiệp vụ Sản phẩm, Kho & IMEI
│   │   ├── purchase_service.py  # Nghiệp vụ Hoá đơn Nhập & Thu máy cũ
│   │   ├── sales_service.py     # Nghiệp vụ Bán hàng POS & Hoá đơn Xuất
│   │   ├── project_service.py   # Nghiệp vụ Dự án & Build giá thiết kế / đầu vào
│   │   ├── repair_service.py    # Nghiệp vụ Sửa chữa & Bảo hành
│   │   ├── finance_service.py   # Tài khoản Ngân hàng, Sổ quỹ & Công nợ
│   │   ├── report_service.py    # Tổng hợp thống kê & Báo cáo lãi lỗ
│   │   └── backup_service.py    # Sao lưu & Khôi phục SQLite
│   ├── utils/
│   │   ├── vietqr.py            # Thuật toán tạo mã VietQR EMVCo CRC16 offline
│   │   ├── printer_engine.py    # Render HTML/PDF & In K80/A5/A4 qua QPrinter
│   │   ├── excel_engine.py      # Xuất/Nhập hoá đơn & báo cáo Excel có chèn QR
│   │   └── vn_money.py          # Định dạng VNĐ & Đọc số tiền bằng chữ Tiếng Việt
│   └── ui/
│       ├── main_window.py       # Cửa sổ chính, Sidebar, Phím tắt, Nút ẩn giá vốn
│       ├── styles/              # Giao diện QSS hiện đại (Sáng/Tối rõ nét)
│       ├── views/               # Màn hình của 10 phân hệ
│       └── dialogs/             # Hộp thoại thêm nhanh SP, chọn IMEI, Xem trước bản in
├── data/                        # Nơi chứa file shop_management.db & ảnh sản phẩm/logo
├── exports/                     # Nơi xuất mặc định Hoá đơn Excel / PDF
├── backups/                     # Nơi chứa các bản sao lưu tự động hàng ngày
├── tests/                       # Kiểm thử tự động (Tính tiền, Kho IMEI, Mã VietQR, Excel)
└── requirements.txt             # Danh sách thư viện Python cần cài đặt
```

---

## 7. Lộ trình Triển khai (Implementation Roadmap)

Quy trình phát triển được chia làm **6 giai đoạn rõ ràng**, kiểm soát chất lượng từng bước:

| Giai đoạn | Hạng mục công việc | Đầu ra nghiệm thu (Deliverables) |
| :--- | :--- | :--- |
| **Bước 1 (Hiện tại)** | **Lập Kế hoạch Dự án (`PROJECT_PLAN.md`)** | Duyệt phạm vi 10 phân hệ, công nghệ `PySide6 + SQLite`, luồng in & QR. |
| **Bước 2 (Tiếp theo)** | **Thiết kế Chi tiết (`DETAIL_DESIGN.md`)** | Đặc tả chi tiết 16 bảng SQLite (từng cột/kiểu), Wireframe chi tiết từng màn hình, Mẫu hoá đơn in & Excel, Công thức tính giá Dự án/Thiết kế, Thuật toán VietQR. |
| **Bước 3 (Phase 1 Code)** | **Nền tảng Cốt lõi, Ngân hàng & Danh mục Kho/IMEI** | Khởi tạo SQLite, Cài đặt cửa hàng, Quản lý Tài khoản Ngân hàng + Sinh thử VietQR, Quản lý Danh mục - Sản phẩm - Kho IMEI/Số lượng, Sao lưu DB. |
| **Bước 4 (Phase 2 Code)** | **Hoá đơn Nhập, POS Hoá đơn Xuất & Build Dự án Thiết kế** | Hoàn thiện luồng Nhập kho, Bán hàng POS (ẩn/hiện giá vốn), Module Quản lý Dự án & Bóc tách tiền đầu vào / tiền thiết kế / giá bán. |
| **Bước 5 (Phase 3 Code)** | **Trung tâm Máy in, Xuất Excel nhúng QR, Sửa chữa & Sổ quỹ** | In trực tiếp K80/A5/A4 có Print Preview + QR động, Xuất Excel chuyên nghiệp, Phiếu Sửa chữa/Bảo hành, Quản lý Công nợ & Sổ quỹ Thu - Chi. |
| **Bước 6 (Phase 4 Code)** | **Dashboard Báo cáo, Kiểm thử toàn diện & Đóng gói** | Biểu đồ Dashboard, Báo cáo lãi lỗ/thuế hộ kinh doanh, chạy bộ Test kiểm tra số liệu kế toán, hướng dẫn sử dụng & đóng gói ứng dụng. |

---

## 8. Các Điểm Chờ Bạn Duyệt Trước Khi Sang Bước `DETAIL_DESIGN.md`

Để bản **Thiết kế Chi tiết (`DETAIL_DESIGN.md`)** ở bước tiếp theo bám sát 100% ý bạn, bạn xem qua khung kế hoạch trên và xác nhận giúp các điểm sau nhé:

1. **Giao diện (GUI):** Bạn đồng ý dùng **`PySide6`** (giao diện chuyên nghiệp, hỗ trợ Xem trước bản in & chọn Máy in trực tiếp cực tốt trên Mac/Windows) chứ?
2. **Khổ giấy in thực tế tại quán:** Bạn dự định in chủ yếu trên **máy in văn phòng (A4 / A5)**, **máy in hoá đơn nhiệt (K80 / K58)**, hay muốn **hỗ trợ đủ cả hai** để tuỳ chọn lúc in?
3. **Phần "Quản lý Dự án & Build tiền thiết kế":** Cách tách **Giá đầu vào (vốn thiết bị)** + **Tiền thiết kế / công lắp đặt (chi phí gốc & giá thu khách)** + **Giá bán thiết bị** $\rightarrow$ **Tự tính Lãi ròng dự kiến & Xuất báo giá ẩn giá vốn** như Phân hệ 5 đã đúng ý bạn chưa, có cần thêm trường thông tin đặc thù nào khác không?
4. **Phạm vi 10 phân hệ:** Có chức năng nào bạn muốn **thêm mới**, **nhấn mạnh sâu hơn**, hoặc **lược bớt cho gọn** không?
