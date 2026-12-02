# Phần mềm Quản lý Cửa hàng **Thành Lương Mobile**
*(Quản lý Điện thoại, Đồ Điện tử, Hoá đơn Nhập/Xuất, VietQR Ngân hàng & Build Giá Dự án Thiết kế)*

## 1. Tính năng nổi bật
- **Thương hiệu mặc định:** **Thành Lương Mobile** — dễ dàng thêm/sửa **Số điện thoại Hotline, SĐT Kỹ thuật/Zalo, Địa chỉ, Điều khoản bảo hành** ngay trong mục `9. Báo cáo & Cài đặt`.
- **Quản lý Kho kép:** Quản lý đích danh từng **IMEI / Serial** (điện thoại, máy tính bảng, thiết bị lớn) song song với hàng theo **Số lượng & Mã vạch** (linh kiện, phụ kiện, vật tư).
- **Hoá đơn Nhập & Hoá đơn Xuất:**
  - Nhập hàng từ Nhà cung cấp hoặc Thu mua máy cũ từ khách lẻ (lưu CCCD/SĐT).
  - Bán hàng POS có phím tắt **`F9` Ẩn/Hiện nhanh Giá vốn đầu vào** khi khách đứng cạnh.
- **Quản lý Dự án & Build Tiền Thiết kế:** Bóc tách rõ *Giá đầu vào vật tư* + *Chi phí gốc & Giá thu khách của phần Thiết kế / Lắp đặt* + *Lợi nhuận dự kiến & % Biên lãi*; xuất Báo giá gửi khách (ẩn giá vốn) hoặc Bảng tính nội bộ, chuyển 1-click thành Hoá đơn Xuất.
- **Tài khoản Ngân hàng + Mã QR Chuyển khoản (VietQR Offline) + Máy in & Excel:**
  - Tạo mã **VietQR chuẩn Napas247** đúng số tiền hoá đơn/đặt cọc ngay cả khi không có Internet.
  - Xem trước bản in (`Print Preview`) & In trực tiếp khổ **Bill nhiệt K80/K58**, **Phiếu A5**, **Hoá đơn/Báo giá A4** hoặc **Xuất file Excel (`.xlsx`) có nhúng sẵn ảnh QR**.
- **Tối ưu Đóng gói `.EXE` & Tuỳ chọn Thư mục Lưu trữ:**
  - Cho phép chọn thư mục lưu CSDL SQLite (`.db`), thư mục xuất Excel/PDF, thư mục Sao lưu tự động hoặc bật **Chế độ Portable (lưu ngay cạnh file `.exe`)** và tự di chuyển dữ liệu cũ sang thư mục mới an toàn.

---

## 2. Cách chạy trực tiếp từ mã nguồn
```bash
# Kích hoạt môi trường ảo & chạy ứng dụng
.venv/bin/python main.py
```
*(Trên Windows: `.venv_win\Scripts\python.exe main.py`)*

---

## 3. Cách đóng gói ra file `.EXE` (Windows) hoặc `.APP` (macOS)

### Trên Windows (tạo `ThanhLuongMobile.exe`):
- **Cách 1 (1 cú click):** Bấm đúp chạy file `build_windows.bat` $\rightarrow$ Kết quả nằm tại `dist\ThanhLuongMobile\ThanhLuongMobile.exe`.
- **Cách 2 (Gộp thành 1 file `.exe` duy nhất):**
  ```cmd
  python build_exe.py --onefile
  ```

### Trên macOS (tạo `ThanhLuongMobile.app`):
```bash
.venv/bin/python build_exe.py
```

---

## 4. Tài liệu kiến trúc & Thiết kế
- Kế hoạch dự án: [PROJECT_PLAN.md](./PROJECT_PLAN.md)
- Thiết kế chi tiết (18 bảng SQLite, VietQR, Luồng in & Excel): [DETAIL_DESIGN.md](./DETAIL_DESIGN.md)
