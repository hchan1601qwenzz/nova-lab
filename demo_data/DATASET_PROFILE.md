# Hồ sơ dữ liệu NOVA Retail

## Nguồn và mối quan hệ

Mỗi dòng là một giao dịch giả lập, nhận diện bằng `order_id`. Trình sinh hiện có tạo 12.000 dòng nền bằng seed 417 và mở rộng thêm 38.000 dòng bằng seed 418. Bộ đầy đủ có 8 chi nhánh, 4 vùng, 4 danh mục, 3 kênh và 3 phân khúc từ 01/2024 đến 12/2025. Bản mẫu là tập con 800 dòng có chủ đích nên phù hợp để trình diễn quy trình.

`date` dùng để gom tháng. Chi nhánh thuộc vùng. Mỗi dòng mang danh mục, phân khúc và kênh. `returned` nằm trong khoảng từ 0 tới `units`. Doanh thu thuần bằng số đơn vị giữ lại nhân giá sau chiết khấu. Lợi nhuận gộp trừ giá vốn trên số đơn vị giữ lại. Logistics tính trên số đơn vị gửi và được đưa vào mô hình hoạt động.

## Kiểm kê

| Tệp | Trạng thái | Dòng × cột |
|---|---|---:|
| `data/orders.csv` | Demo thô có sẵn · 729.520 byte | 12.072 × 8 |
| `data/sample_orders.csv` | Demo mẫu có sẵn · 16.620 byte | 276 × 8 |
| `demo_data/NOVA_Retail_Raw_Data.csv/.xlsx` | Thô đầy đủ · CSV 5.225.707 byte, XLSX 3.013.731 byte | 50.280 × 13 |
| `demo_data/NOVA_Retail_Sample_Data.csv/.xlsx` | Mẫu · CSV 83.225 byte, XLSX 54.947 byte | 800 × 13 |
| `demo_data/DATA_DICTIONARY.xlsx` | Từ điển trường · 5.413 byte | 13 × 4 |

Bộ cũ có ngày và trường phân loại kiểu chuỗi, số lượng và hàng trả kiểu nguyên, giá và giá vốn kiểu số thực vì có giá trị thiếu. Bộ cũ cài danh mục viết hoa/thừa khoảng trắng, ô giá thiếu, ngày sai, số lượng âm và mã trùng. Dashboard Visitor dùng kết quả đã làm sạch từ bộ cũ trong RAM, gồm 11.957 dòng. Luồng mẫu cũ sau làm sạch có 264 dòng. Notebook hiện có minh họa quy trình trên schema tám cột và có thể sinh lại cùng bộ cũ.

Bộ trình chiếu mở rộng thêm `branch`, `segment`, `channel`, `discount` và `logistics_cost`. CSV lưu mọi ô dưới dạng văn bản. Trong XLSX, các ô số thực tế giữ kiểu số, còn những chuỗi ngày, ký hiệu tiền, phần trăm và chuỗi lỗi giữ nguyên văn bản. Hai định dạng đã đối chiếu đến từng dòng sau làm sạch. Bộ đã xử lý được tạo trong phiên và có thể xuất từ Data Cleaning Lab.

## Lỗi thực tế trong bộ đầy đủ

| Lỗi cài | Trường | Số dòng | Dòng Excel minh họa |
|---|---|---:|---:|
| Thiếu giá bán | price | 180 | 2 |
| Thiếu giá vốn | unit_cost | 150 | 3 |
| Ngày DD/MM/YYYY | date | 180 | 4 |
| Ngày không tồn tại | date | 38 | 5 |
| Ký hiệu ₫ và dấu phân nhóm | price | 140 | 6 |
| Logistics có dấu phân nhóm | logistics_cost | 100 | 7 |
| Số lượng dạng chữ | units | 45 | 8 |
| Số lượng âm | units | 55 | 9 |
| Chiết khấu ngoài miền | discount | 56 | 10 |
| Chiết khấu dạng phần trăm | discount | 100 | 11 |
| Danh mục hoa và thừa khoảng trắng | category | 140 | 12 |
| Vùng viết thường | region | 80 | 13 |
| Chi nhánh thừa khoảng trắng | branch | 80 | 14 |
| Giá ngoại lệ | price | 36 | 15 |
| Lượng trả lớn hơn lượng gửi | returned | 48 | 16 |
| Danh mục ngoài schema | category | 38 | 17 |
| Bản ghi trùng | order_id | 280 | 50.002 |

Có **1.746 dòng gặp vấn đề**. Chỉ số định dạng, sai kiểu và vi phạm quy tắc trong Studio có thể chồng nhau, ví dụ chuỗi `125%` vừa cần chuẩn hóa vừa vượt miền.

| Kiểm soát | Đầy đủ | Mẫu |
|---|---:|---:|
| Số dòng thô | 50.280 | 800 |
| Dòng có vấn đề trước xử lý | 1.746 | 24 |
| Dòng loại vì trùng mã | 280 | 8 |
| Dòng loại vì còn thiếu trường bắt buộc | 83 | 2 |
| Dòng loại vì sai quy tắc | 233 | 5 |
| Dòng sạch | 49.684 | 785 |
| Lỗi còn lại theo quy tắc pipeline | 0 | 0 |
| Doanh thu thuần | 51.483.218.150 ₫ | 797.883.700 ₫ |
| Lợi nhuận gộp | 23.306.855.150 ₫ | 361.560.700 ₫ |

Giá thiếu được bù bằng trung vị hợp lệ cùng danh mục. Dòng không thể xử lý bị loại theo quy tắc. Pipeline chỉ nhìn dữ liệu vừa nạp. Danh sách lỗi từ trình sinh chỉ phục vụ đối chiếu và trình diễn.
