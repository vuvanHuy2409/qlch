"""Danh mục hằng số hệ thống và danh sách Ngân hàng Việt Nam chuẩn BIN Napas247."""

from __future__ import annotations

from typing import Dict, List

# Danh sách Ngân hàng phổ biến tại Việt Nam kèm mã BIN 6 số chuẩn VietQR Napas247
VIETNAM_BANKS: List[Dict[str, str]] = [
    {"code": "VCB", "bin": "970436", "name": "Vietcombank - Ngân hàng TMCP Ngoại thương VN"},
    {"code": "MB", "bin": "970422", "name": "MBBank - Ngân hàng TMCP Quân đội"},
    {"code": "TCB", "bin": "970407", "name": "Techcombank - Ngân hàng TMCP Kỹ thương VN"},
    {"code": "ICB", "bin": "970415", "name": "VietinBank - Ngân hàng TMCP Công thương VN"},
    {"code": "BIDV", "bin": "970418", "name": "BIDV - Ngân hàng TMCP Đầu tư và Phát triển VN"},
    {"code": "VBA", "bin": "970405", "name": "Agribank - Ngân hàng NN & PTNT Việt Nam"},
    {"code": "ACB", "bin": "970416", "name": "ACB - Ngân hàng TMCP Á Châu"},
    {"code": "VPB", "bin": "970432", "name": "VPBank - Ngân hàng TMCP Việt Nam Thịnh Vượng"},
    {"code": "TPB", "bin": "970423", "name": "TPBank - Ngân hàng TMCP Tiên Phong"},
    {"code": "STB", "bin": "970403", "name": "Sacombank - Ngân hàng TMCP Sài Gòn Thương Tín"},
    {"code": "HDB", "bin": "970437", "name": "HDBank - Ngân hàng TMCP Phát triển TP.HCM"},
    {"code": "VIB", "bin": "970441", "name": "VIB - Ngân hàng TMCP Quốc tế Việt Nam"},
    {"code": "SHB", "bin": "970443", "name": "SHB - Ngân hàng TMCP Sài Gòn - Hà Nội"},
    {"code": "EIB", "bin": "970431", "name": "Eximbank - Ngân hàng TMCP Xuất Nhập khẩu VN"},
    {"code": "MSB", "bin": "970426", "name": "MSB - Ngân hàng TMCP Hàng Hải Việt Nam"},
    {"code": "OCB", "bin": "970448", "name": "OCB - Ngân hàng TMCP Phương Đông"},
    {"code": "SEAB", "bin": "970440", "name": "SeABank - Ngân hàng TMCP Đông Nam Á"},
    {"code": "LPB", "bin": "970449", "name": "LPBank - Ngân hàng TMCP Lộc Phát Việt Nam"},
    {"code": "SCB", "bin": "970429", "name": "SCB - Ngân hàng TMCP Sài Gòn"},
    {"code": "ABB", "bin": "970425", "name": "ABBank - Ngân hàng TMCP An Bình"},
    {"code": "BAB", "bin": "970409", "name": "Bac A Bank - Ngân hàng TMCP Bắc Á"},
    {"code": "NAB", "bin": "970428", "name": "Nam A Bank - Ngân hàng TMCP Nam Á"},
    {"code": "PVB", "bin": "970412", "name": "PVcomBank - Ngân hàng TMCP Đại Chúng VN"},
    {"code": "BVB", "bin": "970438", "name": "BaoViet Bank - Ngân hàng TMCP Bảo Việt"},
    {"code": "VCCB", "bin": "970454", "name": "BVBank - Ngân hàng TMCP Bản Việt"},
    {"code": "KLB", "bin": "970452", "name": "KienlongBank - Ngân hàng TMCP Kiên Long"},
    {"code": "CAKE", "bin": "546034", "name": "CAKE by VPBank - Ngân hàng số"},
    {"code": "TIMO", "bin": "963388", "name": "Timo by Ban Viet Bank"},
]

TRACKING_TYPES = {
    "QUANTITY": "Theo số lượng / Mã vạch",
    "IMEI": "Theo IMEI / Serial đích danh",
    "SERVICE": "Dịch vụ / Thiết kế / Lắp đặt",
}

IMEI_STATUS_LABELS = {
    "IN_STOCK": "Trong kho",
    "RESERVED_PROJECT": "Giữ cho dự án",
    "SOLD": "Đã bán",
    "RETURNED_SUPPLIER": "Đã trả NCC",
}

PROJECT_STATUS_LABELS = {
    "DRAFT": "Khảo sát / Bản nháp",
    "QUOTED": "Đã gửi báo giá",
    "IN_PROGRESS": "Đang thiết kế / Thi công",
    "COMPLETED": "Hoàn thành / Đã xuất HĐ",
    "CANCELLED": "Đã huỷ",
}

REPAIR_STATUS_LABELS = {
    "RECEIVED": "Mới tiếp nhận",
    "REPAIRING": "Đang sửa chữa / Kiểm tra",
    "DONE": "Đã xong - Chờ khách lấy",
    "DELIVERED": "Đã bàn giao & Thu tiền",
    "CANCELLED": "Khách huỷ / Không sửa",
}

PAYMENT_METHODS = {
    "CASH": "Tiền mặt",
    "BANK_QR": "Chuyển khoản Ngân hàng (QR)",
    "MIXED": "Kết hợp (Tiền mặt + Chuyển khoản)",
    "DEBT": "Ghi công nợ",
}

PAPER_SIZES = ["A5", "A4", "K80", "K58"]

CUSTOMER_GROUP_LABELS = {
    "RETAIL": "Khách lẻ",
    "VIP": "Khách thân thiết VIP",
    "DEALER": "Thợ / Đại lý",
    "PROJECT": "Khách Dự án",
}
