# Hướng dẫn trình diễn trực tiếp NOVA LAB

## Chuẩn bị

Mở [NOVA LAB](https://nova-business-lab.streamlit.app/) từ mạng phòng học. Tải **NOVA_Retail_Raw_Data.xlsx** và **NOVA_Retail_Sample_Data.xlsx** từ Dataset Library hoặc bộ ZIP. Giữ cả hai tệp trên máy. Để có phương án offline, chạy `start_local.bat -Prepare` khi còn mạng và mở thử bằng `start_local.bat`.

## Trình bày từ Excel đến Dashboard

1. Mở website. Trong thanh bên chọn **Presentation Mode**, sau đó kiểm tra **Start From Raw Data**. Dashboard hiển thị **Awaiting Dataset**. Bấm **Reset Presentation Workspace** nếu cần bắt đầu lại.
2. Mở **NOVA_Retail_Raw_Data.xlsx**. Dùng **Dataset Overview** để giới thiệu **50.280 dòng × 13 cột**. Mở **Transactions** và dùng **Data Preview** làm mục lục của các ví dụ lỗi.
3. Trong **Transactions**, đưa con trỏ tới **F2** (giá thiếu), **B4** (ngày theo DD/MM/YYYY), **B5** (31/02/2025), **F6** (giá kèm ₫), **E9** (−3), **L10** (125%), **D12** (danh mục viết hoa có khoảng trắng) và **F15** (25.000.000 ₫). Nhập `A50002` vào Name Box để xem bản trùng **NV-29432**, hoặc tìm mã này để thấy dòng gốc.
4. Quay lại **Data Import Studio**. Kéo tệp Excel vào vùng tải hoặc chọn **Browse files**. Chọn **Transactions** → **Kiểm tra tệp** → **Import dữ liệu**. Chỉ cho lớp xem thời gian đọc, trạng thái schema, số lỗi và **Active Dataset**. Để tìm các giao dịch vừa giới thiệu, tìm theo mã đơn hoặc bật **Chỉ xem dòng cần kiểm tra**.
5. Chọn **Mở Data Cleaning Lab**. Chạy **Run Step**, rồi dùng **Run Next Step** để đi hết các bước. Ở mỗi bước mở **Dữ liệu trước**, **Dữ liệu sau** và **Mã Python**. Bộ đầy đủ còn **49.684 dòng** sau khi loại 280 bản trùng, 83 dòng thiếu trường thiết yếu và 233 dòng vi phạm quy tắc. Tải CSV hoặc chuẩn bị bản Excel đã làm sạch nếu cần.
6. Mở **Business Dashboard**. Bỏ bộ lọc để thấy doanh thu thuần **51.483.218.150 ₫** và lợi nhuận gộp **23.306.855.150 ₫**. Chọn thử một vùng hoặc một năm và giải thích sự thay đổi KPI.

## Mô phỏng và thảo luận

1. Vào **What-if Analysis**. Kịch bản cơ sở của bộ đầy đủ có giá hiệu dụng **274.550 ₫**. Tính và **Lưu để so sánh**. Chọn **Giá bán +10%** để thử **302.005 ₫**, hoặc nhập giá này rồi tính lại. Quan sát lợi nhuận hoạt động, số đơn vị gửi và chênh lệch so với cơ sở. Mô hình dùng lịch sử ba tháng gần nhất và giả định về độ co giãn, giá đối thủ, công suất. Marketing và chi phí vận hành bắt đầu ở 0.
2. Vào **Monte Carlo** và bật **Dùng tham số What-if gần nhất**. Dùng seed **42**. Chạy **5.000 lượt** để minh họa nhanh hoặc **50.000 lượt** khi trình chiếu. Giữ cùng seed nếu muốn so sánh bằng cùng chuỗi nhiễu. Chỉ vào P05, P95, tỷ lệ lượt lỗ và hình dạng phân phối. Nêu rõ đây là kết quả giả lập theo giả định đã chọn.
3. Mở **Decide · Ghi nhận quyết định** để lưu quyết định trong phiên. Khi cần chứng minh cách ly, mở phiên trình duyệt khác và nạp bản mẫu. Dashboard của phiên đó có **785 dòng sạch** và tham số cơ sở khác.

Nếu Excel đọc quá lâu, dùng bản CSV tương ứng hoặc bộ mẫu 800 dòng. Khi website đang ngủ, đánh thức từ trang Streamlit. Nếu đường truyền gián đoạn, dùng bản offline đã chuẩn bị.
