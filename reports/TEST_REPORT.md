# Báo cáo kiểm thử NOVA LAB

**30/11/2026 · Bản cục bộ trên Windows · Python 3.12.14 · RAM 15,93 GiB · 12 luồng logic**

## Kiểm thử chức năng

| Phạm vi | Kết quả quan sát |
|---|---|
| Tự động hóa | 20 bài pytest đạt. `pip check`, `pip-audit` và Ruff đạt. Kiểm tra độ đồng bộ của dữ liệu và notebook với mã tạo dữ liệu đạt. |
| Dữ liệu | 12.072 dòng đầu vào. Sau bốn bước còn 11.957 dòng và 0 lỗi theo bộ quy tắc. Bản dữ liệu thô giữ nguyên trong bài kiểm thử. |
| Công thức | Kiểm tra tay và tự động cho doanh thu, hàng trả, logistics, công suất và lợi nhuận. Bộ kiểm thử xác minh tính tái lập bằng seed và kiểm tra các giới hạn dữ liệu. |
| Chrome | Đã chạy bốn bước làm sạch, tính và lưu kịch bản What-if, chạy Monte Carlo, tải CSV, mở chú giải theo dòng và tải notebook. Đã chạy mô phỏng 100.000 lượt trong Presentation Mode. |
| Cách ly | Hai tab mở Data Cleaning Lab độc lập. Sau khi một tab chạy hết bốn bước, tab còn lại bắt đầu ở 0/4. Kiểm thử tự động tạo thêm phiên độc lập và kiểm tra mã phiên riêng. |
| Hiển thị | Đã kiểm tra trang chủ và hai biểu đồ Dashboard trên Chrome ở 1920 × 1080, 1366 × 768, 768 × 1024 và 390 × 844. Nội dung trang không cuộn ngang sau khi ổn định bố cục; ở 390 px hai biểu đồ xếp dọc và rộng 350 px mỗi biểu đồ. |
| Trình chiếu | Mặc định 50.000 lượt, nút chữ lớn, ẩn phần phụ và đặt lại phiên hoạt động. Trong Chrome điều khiển tự động, nút toàn màn hình gọi phương án dự phòng và hướng dẫn mở từ menu trình duyệt. |
| Bản offline | `start_local.bat -Prepare` cài được phụ thuộc vào môi trường riêng. `start_local.bat -NoBrowser` khởi động được mà không cần cài lại. Với proxy HTTP/HTTPS tiến trình trỏ tới địa chỉ loopback không phản hồi, Chrome mở được app cục bộ và chạy 50.000 lượt. Notebook thực thi đủ 14 ô và bốn snapshot đều có kích thước 1920 × 1080. |

Safari, Microsoft Edge, thiết bị vật lý iPhone/iPad/Android và môi trường Docker vẫn cần kiểm tra trên các môi trường đích. Kết quả hiển thị trên Chrome điện thoại trong bảng là kết quả mô phỏng kích thước viewport.

## Tải qua WebSocket

`scripts/load_test.py` tạo một kết nối WebSocket và một Streamlit session cho mỗi người dùng ảo. Lượt dashboard gửi `rerun_script` và đợi ứng dụng render. Lượt Monte Carlo mở form, đợi các phiên sẵn sàng, rồi cùng gửi nút `Run Simulation` và đợi kết quả. Mỗi mức gồm ba đợt cho mỗi chức năng, sau một lượt làm nóng dashboard. Monte Carlo dùng 5.000 lượt và seed 42. Có **696** mẫu được ghi nhận, **0** lỗi ở lần đo cuối.

Thời gian dashboard tính từ khi mở WebSocket. Thời gian phản hồi Monte Carlo tính từ lúc gửi yêu cầu chạy đến lúc kết thúc lượt render và gồm cả thời gian chờ. Cột **Tính MC** đo riêng P95 của đoạn Python tính phân phối và thống kê, loại thời gian chờ. CPU và RSS được lấy mẫu trên tiến trình Streamlit cục bộ. 100% CPU tương ứng một lõi logic. Các con số bên dưới được làm tròn theo từng cột.

| Người đồng thời | Chức năng | TB (ms) | P50 (ms) | P95 (ms) | CPU đỉnh (%) | RSS đỉnh (MiB) | Lỗi (%) | Tính MC P95 (ms) |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | Dashboard | 72 | 69 | 78 | 100,2 | 141,7 | 0 | — |
| 1 | Monte Carlo | 59 | 58 | 65 | 116,4 | 142,2 | 0 | 1,8 |
| 5 | Dashboard | 370 | 358 | 431 | 137,5 | 145,7 | 0 | — |
| 5 | Monte Carlo | 322 | 314 | 372 | 116,4 | 146,2 | 0 | 50,1 |
| 10 | Dashboard | 609 | 623 | 636 | 114,7 | 151,7 | 0 | — |
| 10 | Monte Carlo | 617 | 579 | 708 | 134,4 | 152,0 | 0 | 155,7 |
| 20 | Dashboard | 1.437 | 1.541 | 1.589 | 172,0 | 159,2 | 0 | — |
| 20 | Monte Carlo | 1.152 | 1.146 | 1.207 | 129,0 | 159,9 | 0 | 159,9 |
| 30 | Dashboard | 1.796 | 1.801 | 1.839 | 129,0 | 164,0 | 0 | — |
| 30 | Monte Carlo | 1.855 | 1.746 | 2.211 | 133,0 | 163,4 | 0 | 159,7 |
| 50 | Dashboard | 3.355 | 3.394 | 3.518 | 116,4 | 171,1 | 0 | — |
| 50 | Monte Carlo | 3.171 | 3.153 | 3.368 | 134,4 | 171,3 | 0 | 162,1 |

Lần đo đầu có 2/150 lượt Monte Carlo bị từ chối ở mức 50 và đỉnh dashboard 554,4 MiB. Bản cuối giữ bản tóm tắt dashboard đã cache, tải CSV theo yêu cầu và tăng sức chứa hàng đợi. RSS khi kết thúc lần đo cuối và sau 36 giây là 169,8 MiB. Đây là phép đo tải ngắn và chưa đo tăng bộ nhớ qua nhiều giờ. Xem [số đo từng yêu cầu](load_samples.csv) và [tổng hợp JSON](load_summary.json).

Phép đo cục bộ không gồm tải mã giao diện qua Internet, render của trình duyệt, độ trễ WAN hay hạn mức CPU của gói hosting. Mức 50 đồng thời mới xác nhận trên máy kiểm thử với 5.000 lượt mỗi yêu cầu. Khả năng phục vụ 50 người chạy 100.000 lượt hoặc dùng hosting miễn phí cần đo riêng.

## Trạng thái xuất bản và kiểm thử production

**30/11/2026 · Streamlit Community Cloud · [NOVA LAB công khai](https://nova-business-lab.streamlit.app/)**

Đã đối chiếu đủ 39 tệp của commit triển khai đầu tiên trên `main`, có `app.py`, `.github` và `.streamlit`. Workflow **NOVA LAB CI** hoàn tất thành công cho commit `50da44b`. [Lần chạy GitHub Actions](https://github.com/hchan1601qwenzz/nova-lab/actions/runs/46294188837)

| Kiểm tra | Kết quả trên production |
|---|---|
| DNS, HTTPS và khách | Địa chỉ phân giải công khai. Trình duyệt thường và trình duyệt riêng không đăng nhập đều mở được homepage. Phiên khách hiển thị đúng liên kết kho và không có điều khiển quản trị. |
| Dashboard và responsive | Hai biểu đồ Plotly hiển thị. Đã kiểm tra ở 1920 × 1080, 1366 × 768, 768 × 1024 và 390 × 844. Không thấy cuộn ngang trên vùng chính. Ở 390 px, hai biểu đồ xếp dọc, mỗi biểu đồ rộng 350 px. |
| Data Cleaning Lab và cách ly | Phiên khách hoàn tất 4/4 bước, còn 11.957 dòng. Phiên Chrome thứ hai vẫn ở 0/4. Kết quả mô phỏng cũng chỉ xuất hiện ở phiên đã chạy. |
| What-if và Monte Carlo | Đã tính và lưu kịch bản để so sánh. Đã chạy Monte Carlo 5.000 lượt trong Visitor Mode và 50.000 lượt trong Presentation Mode. Preset trình chiếu ghi nhận 7,8 ms tính toán trên lần kiểm tra thủ công. |
| Tải về và Learning Mode | Đã tải CSV mô phỏng và notebook, mở mã Python và xác nhận chú giải thuật toán hiển thị. |
| Runtime | Log Cloud ghi Python 3.14.10 dù biểu mẫu được đặt 3.12. Bản đang phục vụ khách. Thay runtime của app này cần xóa và triển khai lại. [Tài liệu Streamlit](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app/upgrade-python) |

### WebSocket production

36 yêu cầu đo trong ba đợt cho mỗi tổ hợp, sau một lượt smoke test riêng. Monte Carlo dùng 5.000 lượt và seed 42. Thời gian WebSocket tính ở phía máy khách, gồm độ trễ mạng. P95 đoạn tính Python được lấy từ ứng dụng. Cột **Python** trong JSON đo là phiên bản của máy khách chạy công cụ, còn phiên bản máy chủ lấy từ Cloud logs.

| Phiên đồng thời | Chức năng | Mẫu | P50 (ms) | P95 (ms) | Lỗi | P95 tính Python (ms) |
|---:|---|---:|---:|---:|---:|---:|
| 1 | Dashboard | 3 | 931,15 | 996,30 | 0 | — |
| 1 | Monte Carlo | 3 | 414,17 | 424,69 | 0 | 1,81 |
| 5 | Dashboard | 15 | 1.444,15 | 1.496,56 | 0 | — |
| 5 | Monte Carlo | 15 | 911,54 | 952,86 | 0 | 232,22 |

Mức cao nhất xác nhận thành công là 5 phiên trong bài đo ngắn. Chưa xác nhận các mức 10, 20, 30 và 50 trên hạ tầng chia sẻ. Công cụ từ xa và bảng log đã xem không cung cấp số CPU hoặc RAM của process. Chưa kiểm tra tình trạng hết hàng đợi hoặc timeout bằng cách gây quá tải production. Kết quả 50 phiên ở mục cục bộ vẫn là thông tin tham khảo riêng. [Điều khoản Streamlit](https://streamlit.io/terms-of-use) · [Giới hạn Community Cloud](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app)

[Số đo production từng yêu cầu](production/load_samples.csv) · [Số liệu tổng hợp production](production/load_summary.json)

## Data Import Studio và nhận diện NOVA LAB

| Kiểm tra cục bộ | Kết quả |
|---|---|
| Tự động hóa | 26 bài pytest đạt, gồm AppTest cho workspace trống, hai phiên độc lập, thay dataset, vô hiệu hóa kết quả cũ, reset và hồi quy. Ruff và quét phụ thuộc đạt. Notebook cũ thực thi đủ 14 ô. |
| CSV / Excel đầy đủ | Cùng 50.280 dòng × 13 cột và 1.746 dòng có vấn đề. Kết quả sau bốn bước giống từng dòng, còn 49.684 dòng. Bản mẫu 800 dòng còn 785 dòng. |
| Workbook Excel | Kiểm tra sheet Transactions, tiêu đề ghim ở A2, bộ lọc của bảng và việc giữ nguyên giá trị thô. Đã render các vùng đại diện của Transactions, Dataset Overview, Data Preview và Data Dictionary. |
| Luồng thực tế | Chrome trên Windows đã upload XLSX đầy đủ, chạy từng bước và Run All Steps, tải CSV/XLSX sạch, mở Dashboard, tính What-if với giá 302.005 ₫ và chạy Monte Carlo 50.000 lượt. Phiên Chrome khác upload bản CSV mẫu, ra 785 dòng và baseline riêng. |
| Dữ liệu bất hợp lệ | Đã thử tệp rỗng, sai phần mở rộng, thiếu/ánh xạ cột, CSV sai mã hóa, vượt dung lượng hoặc số dòng, XLSX có công thức, giới hạn RAM và slot đang bận. Kiểm tra CSV và Excel xuất giữ chuỗi nhạy với công thức ở dạng văn bản. |
| Desktop và mobile | Đã đo vùng cuộn trên Chrome ở 1920 × 1080, 1366 × 768, 768 × 1024 và 390 × 844. Đã đối chiếu tiêu đề tab và nội dung favicon với PNG nhận diện trên Chrome và Microsoft Edge. Kiểm tra mobile dùng viewport giả lập. |

Các số đo tải ở phần trước thuộc bản NOVA LAB trước khi bổ sung import và không được dùng làm cam kết tải đồng thời cho thao tác upload mới.

### Xác minh bản nâng cấp trên production

**30/11/2026 · [NOVA LAB công khai](https://nova-business-lab.streamlit.app/) · [GitHub Actions của bản nâng cấp](https://github.com/hchan1601qwenzz/nova-lab/actions/runs/46299342283)**

| Kiểm tra | Kết quả quan sát |
|---|---|
| Phiên khách | Chrome 158 trên Windows mở được website hiện tại. Start From Raw Data đưa Dashboard và Monte Carlo về Awaiting Dataset; chưa có KPI hay nút chạy mô phỏng. |
| Tải và nhập tệp | Excel và CSV tải từ Dataset Library có SHA-256 khớp tệp phát hành. Cả hai tệp đầy đủ đã được upload riêng, nhận đủ 50.280 dòng thô và còn 49.684 dòng sau khi làm sạch. Đã tải bản sạch dưới hai định dạng CSV và Excel. |
| Phân tích và mô phỏng | Dashboard hiển thị 49.684 dòng. What-if nhận giá cơ sở 274.550 ₫ và tính giá 302.005 ₫. Monte Carlo dùng lại 302.005 ₫, chạy 50.000 lượt với seed 42 và vẽ phân phối. |
| Cách ly và reset | Hai ngữ cảnh trình duyệt độc lập chạy đồng thời. Phiên thứ hai nạp CSV mẫu, còn 785 dòng sạch và nhận giá cơ sở 259.494 ₫. Reset phiên đầy đủ đưa phiên đó về Awaiting Dataset. Giá cơ sở của phiên mẫu vẫn là 259.494 ₫. |
| Logo, tab và màn hình | Chrome 158.0.8127.88 và Edge 158.0.4370.45 đều báo tiêu đề NOVA LAB \| Python Business Analytics và favicon trùng byte PNG nhận diện ở tài liệu cấp tab. Ảnh chụp Chrome ẩn danh ghi nhận biểu tượng trên thanh tab Windows. Đã kiểm tra Data Import Studio ở 1920 × 1080, 1366 × 768, 768 × 1024 và 390 × 844. |

Trong lúc lớp bao Community Cloud khởi động, tab có thể hiện biểu tượng Streamlit trước khi biểu tượng NOVA LAB xuất hiện. Chưa kiểm tra Firefox, Safari hoặc thiết bị di động vật lý. Chưa đo tải nhiều lượt upload đầy đủ đồng thời trên Community Cloud.
