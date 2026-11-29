# Triển khai NOVA LAB

## Trạng thái production

- Website công khai [nova-business-lab.streamlit.app](https://nova-business-lab.streamlit.app/), được xác minh qua phiên khách.
- Mã nguồn [hchan1601qwenzz/nova-lab](https://github.com/hchan1601qwenzz/nova-lab), nhánh `main`, tệp `app.py`. Community Cloud đọc `NOVA_REPO_URL` trong **Secrets** để hiển thị liên kết kho.
- Log production ghi nhận Python 3.14.10. Mục tiêu cấu hình khi triển khai là Python 3.12, phiên bản đã chạy CI và bản offline. Đổi runtime của app hiện tại cần xóa app và triển khai lại. Thao tác này làm gián đoạn truy cập trong lúc tạo lại. [Hướng dẫn đổi phiên bản Python](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app/upgrade-python)
- Bài đo production kiểm tra tối đa 5 phiên đồng thời. Theo dõi kết quả và phạm vi kiểm thử tại [báo cáo](reports/TEST_REPORT.md).

## Streamlit Community Cloud

1. Đăng nhập GitHub và tạo kho công khai cho dự án, chẳng hạn `nova-lab`. Đưa toàn bộ nội dung thư mục NOVA-LAB lên nhánh `main`, kể cả các thư mục ẩn `.streamlit` và `.github`. Bỏ qua `.venv`, secrets và kết quả tạm theo `.gitignore`.
2. Mở [Streamlit Community Cloud](https://share.streamlit.io/), đăng nhập và kết nối với kho GitHub. Chọn **Create app → Yup, I have an app**. Chọn kho, nhánh `main`, đường dẫn `app.py` và Python 3.12 trong **Advanced settings**. Có thể chọn tên miền phụ nếu còn trống.
3. Để hiển thị liên kết kho trên trang chủ, nhập `NOVA_REPO_URL = "https://github.com/OWNER/REPO"` trong phần **Secrets** của app với địa chỉ kho thực tế. Ứng dụng dùng dữ liệu cục bộ và không cần API key.
4. Sau khi deploy thành công, vào **App settings → Sharing** để xác nhận app công khai. Mở URL từ cửa sổ ẩn danh và xác nhận có thể dùng Dashboard, Data Cleaning Lab, What-if và Monte Carlo mà khách không cần đăng nhập. Các lần thay đổi trên GitHub sẽ tự cập nhật ứng dụng theo cơ chế của nhà cung cấp.

Tài liệu chính thức. [Triển khai ứng dụng](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy) · [Chia sẻ và quyền truy cập](https://docs.streamlit.io/deploy/streamlit-community-cloud/share-your-app)

### Cập nhật và khôi phục

Chạy CI cục bộ trước khi đưa thay đổi lên GitHub. Sau khi GitHub Actions đạt, đồng bộ thay đổi vào `main`, kiểm tra **Manage app** để xác nhận Cloud nhận mã rồi mở lại các luồng chính bằng phiên khách. Nếu thay đổi gây lỗi, dùng `git revert` trên commit liên quan, cập nhật `main` và đợi Cloud nạp lại mã.

Trước khi trình bày, thử URL và một lượt Monte Carlo từ mạng của phòng học. Nếu app đang ngủ, chọn đánh thức. Nếu Internet hoặc Cloud gián đoạn, mở `start_local.bat` trên máy đã chạy `start_local.bat -Prepare` và dùng `http://localhost:8501`. Có thể trình chiếu ngay bốn ảnh từ `snapshots/` nếu chưa chuẩn bị môi trường Python.

## Render và Docker-compatible VPS

- **Render** · Kết nối kho GitHub và tạo **Blueprint** từ `render.yaml`. Blueprint chọn gói `free`, Docker, health check `/_stcore/health` và tự deploy sau khi CI đạt. Thêm `NOVA_REPO_URL` trong môi trường nếu muốn bật liên kết kho. Render cung cấp HTTPS và hỗ trợ WebSocket. [Blueprint](https://render.com/docs/blueprint-spec) · [WebSocket](https://render.com/docs/websocket)
- **VPS** · Chạy Docker và dùng reverse proxy HTTPS. Proxy phải giữ `Host` và cho phép WebSocket upgrade tới cùng một tiến trình trong thời gian phiên hoạt động. Bind Docker vào loopback khi proxy ở trên cùng máy.

```sh
docker build -t nova-lab .
docker run --rm -p 127.0.0.1:8501:8501 --name nova-lab --env-file .env.example nova-lab
```

Đối với Docker hoặc Render, đặt giá trị cấu hình bằng biến môi trường. Community Cloud có thể nạp `NOVA_REPO_URL` từ Secrets. Khi cần giới hạn tài nguyên riêng trên Cloud, cấu hình biến môi trường phù hợp với dịch vụ hoặc sửa mặc định trong `nova_lab/runtime.py` và triển khai lại.

| Biến | Mặc định | Tác dụng |
|---|---:|---|
| `NOVA_MAX_DRAWS` | 100.000 | Số lượt tối đa ở backend. Visitor tối đa 10.000 |
| `NOVA_SIM_WORKERS` | 2 | Số phép tính mô phỏng đồng thời trong một process |
| `NOVA_QUEUE_SIZE` | 32 | Số yêu cầu được chờ song song |
| `NOVA_TIMEOUT_SECONDS` | 8 | Thời gian chờ và tính Monte Carlo tính chung, kiểm tra theo batch |
| `NOVA_COOLDOWN_SECONDS` | 2 | Thời gian cách nhau giữa hai lần gửi mô phỏng của một phiên |
| `NOVA_RSS_LIMIT_MB` | 700 | Ngưỡng dừng nhận mô phỏng theo RSS process, tính theo MiB. Blueprint Render dùng 380 |

Một phiên giữ tối đa một mảng Monte Carlo và năm bản tóm tắt. Bộ nhớ đệm chứa dữ liệu demo dùng chung, còn dữ liệu upload và kết quả dẫn xuất nằm trong phiên. `disconnectedSessionTTL` được cấu hình là 30 giây. CSV xuất theo phiên được tạo khi tải và thêm tiền tố văn bản cho ô có thể bị diễn giải thành công thức. Giới hạn số lượt, hàng đợi, thời hạn và RAM được kiểm tra ở backend. Nhiều replica có hạn mức riêng theo từng process. Trên VPS dùng CORS/XSRF và sticky routing khi có nhiều replica. [Cấu hình bị ghi đè trên Community Cloud](https://docs.streamlit.io/deploy/streamlit-community-cloud/status)

### Giới hạn Data Import Studio

CSV UTF-8 và XLSX một bảng có giới hạn 12 MiB/tệp, 60.000 dòng, 24 cột, 256 ký tự/ô và 12 sheet/workbook. XLSX được kiểm tra cấu trúc gói, tối đa 55 MiB nội dung giải nén, rồi đọc theo luồng. Các workbook có macro, liên kết ngoài, ô công thức hoặc lỗi Excel bị từ chối. Luồng ZIP nhiều bảng chưa áp dụng cho schema giao dịch một bảng. Mỗi process nhận một yêu cầu đọc, làm sạch hoặc xuất Excel tại một thời điểm, có thời hạn 35 giây kiểm tra theo lô/bước và ngưỡng RSS nhập mặc định 560 MiB qua `NOVA_IMPORT_RSS_MB`. Khi chạm ngưỡng, process thu gom đối tượng đã bỏ tham chiếu và kiểm tra lại trước khi nhận việc. Giới hạn hosting toàn cụm còn phụ thuộc nhà cung cấp. Khi hosting bận, đợi rồi thử lại hoặc dùng bản offline.

## Đo tải và tạo bộ chia sẻ

Chạy bài đo WebSocket trên máy cục bộ hoặc với URL công khai đã được phép kiểm thử. Đo tải hosting từ mạng mục tiêu và lấy CPU/RAM từ bảng thống kê của hosting. Lệnh từ máy khách không đọc được CPU/RAM của máy chủ từ xa.

```sh
python scripts/load_test.py
NOVA_PUBLIC_URL='https://nova-business-lab.streamlit.app'
NOVA_SERVER_URL='https://nova-business-lab.streamlit.app/~/+'
python scripts/load_test.py --url "$NOVA_SERVER_URL" --levels 1 --repeats 1 --out reports/smoke
python scripts/make_share.py "$NOVA_PUBLIC_URL" --server-url "$NOVA_SERVER_URL"
```

`NOVA_PUBLIC_URL` là URL HTTPS dùng để chia sẻ. `NOVA_SERVER_URL` là endpoint cùng origin của iframe Streamlit hiển thị cho khách, dùng riêng cho phép đo WebSocket và health check. Nếu hosting cho phép xác nhận tải cao hơn, tăng từng mức và dừng khi phát hiện throttling hoặc suy giảm rõ rệt. Script kiểm tra DNS công khai, phản hồi HTTPS và một phiên Streamlit WebSocket ẩn danh trước khi ghi PNG, SVG, poster 16:9 và tệp chia sẻ vào `share/`. Sau khi tạo xong, quét QR bằng camera điện thoại trong phòng học để kiểm tra khoảng cách trình chiếu.

## Giới hạn hosting

- **Community Cloud** ngủ sau 12 giờ không truy cập. Tài nguyên CPU và RAM được cấp tùy nền tảng và giới hạn có thể thay đổi. Mở ứng dụng trước buổi học và đo trên instance thực tế. [Quản lý ứng dụng và tài nguyên](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app)
- **Render Free** công bố 0,1 CPU và 512 MB RAM, ngủ sau 15 phút không có lưu lượng vào. Quá trình thức dậy có thể mất khoảng một phút. Có hạn mức giờ chạy, băng thông và thời gian build theo workspace. Dữ liệu phiên trong RAM hết khi service ngủ hoặc restart. [Gói tính toán](https://render.com/docs/compute-plans) · [Giới hạn free](https://render.com/docs/free)
- Mục tiêu là 30–50 khách đồng thời. Số đo cục bộ trong báo cáo là đường cơ sở. Nếu bài đo HTTPS trên gói miễn phí quá chậm hoặc báo lỗi ở mức này, thử trên một VPS hoặc gói Render có tối thiểu 1 CPU và 2 GB RAM rồi đo lại trước khi quyết định.
