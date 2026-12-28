# VisionQC 3D

Tìm lỗi trên sản phẩm từ ảnh quét 3D và ảnh màu. Ca rõ ràng thì máy tự quyết; con nghi ngờ được chuyển cho người, kèm vòng khoanh sẵn chỗ cần nhìn.

[English](README.md)

![Ảnh động: sáu sản phẩm trượt vào khung, rồi từng con hiện kết luận, vòng khoanh chỗ lỗi và lỗi thật của nó](docs/images/demo.gif)

*Khung ghép từ ảnh quét từng con. Ảnh phỏng theo [MVTec 3D-AD](https://www.mvtec.com/company/research/datasets/mvtec-3d-ad), CC BY-NC-SA 4.0.*

## Kết quả

| Sản phẩm | Lỗi bị sót | Hàng tốt bị loại | Sáu con một khung |
|---|---|---|---|
| Tắc kê (`dowel`), chỉ 3D | **3/104** | 0/26 | 0,52 giây |
| Ốc siết cáp (`cable_gland`), 3D và ảnh màu | **1/87** * | 0/21 | 1,3–1,4 giây |

Đo trên bộ ảnh công khai, bằng CPU laptop, không dùng card đồ họa. Vài con tốt phải nhờ người xem: 1/26 và nhiều nhất 2/21.

\* Chấm chéo: mỗi mạng chỉ chấm những lỗi nó chưa học. Ảnh hơi kém đi thì có thể sót 2.

## Điểm nổi bật

- **Chạy bằng C++ trên CPU thường.** Kiểm tra được nhiều con một khung, và chạy thường trực được ở trạm.
- **Kết hợp 3D với ảnh màu.** Chỉ dùng 3D thì sót 34 trong 87 lỗi ốc siết cáp, phần lớn là lỗ nhỏ và ren mòn.
- **Màn hình trực tiếp cho người đứng trạm.** Con nghi ngờ hiện ngay, phóng to và khoanh sẵn, với hai nút Good (tốt) và Defective (hỏng) ([xem ảnh](docs/results.vi.md#xem-lại-các-con-nghi-ngờ)).
- **Đo trung thực.** Mức đạt viết ra trước khi đo, và [những lần thử trượt](docs/thu-nghiem.md) cũng được công bố.

**Công nghệ:** C++17, OpenCV, Eigen, FLANN, OpenMP, Python, PyTorch, ONNX, GoogleTest, GitHub Actions.

## Cách hoạt động

1. Tách sản phẩm khỏi khay, từ chối ảnh quét không đáng tin.
2. Khớp với hàng tốt rồi đo độ lệch bằng mm.
3. Một mạng U-Net nhỏ nhìn ảnh màu để tìm hư hại bề mặt.
4. Trả lời `OK`, `REVIEW` (cần người xem), `NG` hoặc `UNMEASURABLE` (không đo được).

[Kiến trúc](docs/architecture.md) (tiếng Anh): sơ đồ, giao tiếp giữa các phần, xử lý khi hỏng, lý do chọn và chỗ còn thiếu.

## Dây chuyền mô phỏng

![Video băng chuyền mô phỏng: sản phẩm đi qua máy quét, được dán nhãn và phân loại, con nghi ngờ chờ người đứng trạm trả lời](docs/images/conveyor.webp)

Một chương trình nhỏ đóng vai băng chuyền. Cứ vài giây nó xoay ngẫu nhiên sáu ảnh quét thật rồi ghép thành một khung; khoảng một phần mười là hàng lỗi, và máy kiểm tra không được cho biết con nào. Con tốt đi tiếp, con hỏng bị loại, con nghi ngờ nằm chờ người bấm nút.

**Thật:** ảnh quét, kết luận, nút bấm và sổ ghi quyết định. **Chỉ là hình vẽ:** băng chuyền và tốc độ của nó, máy quét, cần gắp, thùng hàng. Phần này cho thấy cả trạm hoạt động ra sao, không nói lên độ chính xác hay tốc độ trong nhà máy. Trong video, một chương trình bấm nút thay người.

## Dùng thử

**Chỉ muốn xem?** Hai ảnh động ở trên cho thấy nó hoạt động, không phải cài gì.

**Muốn tự kiểm tra**, trên Ubuntu 24.04, với tắc kê (các trang hướng dẫn bằng tiếng Anh):

1. [Biên dịch chương trình](docs/usage.md#ubuntu-2404-package) và [cài các gói Python](docs/usage.md#building-from-source-and-python).
2. [Tải bộ ảnh](docs/usage.md#dataset) (0,9 GB sau khi giải nén).
3. Đo trên toàn bộ ảnh kiểm tra. Lệnh này in kết quả và tạo mô hình:

   ```bash
   .venv/bin/python scripts/evaluate_3d.py
   ```

4. Cho dây chuyền chạy và tự bấm nút:

   ```bash
   .venv/bin/python scripts/simulate_line.py --config config.yaml --half none | .venv/bin/python scripts/station.py --conveyor --multi --model results/dowel/inspector_cpp/model.yml.gz --rgb-dir results/line
   ```

Ốc siết cáp trong video thì phải [huấn luyện mạng](docs/usage.md#train-the-network) trước. Máy ở trạm có gói `.deb` và [Docker](docs/usage.md#install), tự kiểm tra được mà không cần ảnh nào.

## Giới hạn

- Đây là bản thử nghiệm, chưa chạy với máy quét thật hay trong nhà máy.
- Một lần quét thấy chưa tới nửa sản phẩm, nên mặt khuất không được kiểm tra.
- Phần lớn vết lõm nông vẫn lọt.

[Kết quả chi tiết, giới hạn và việc tiếp theo](docs/results.vi.md) · [Nhật ký thử nghiệm](docs/thu-nghiem.md)

## Giấy phép

Code: [MIT](LICENSE). Ảnh trong `docs/images/` và mạng học từ bộ dữ liệu: [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/), phi thương mại. Bộ dữ liệu: Bergmann và cộng sự, *The MVTec 3D-AD Dataset for Unsupervised 3D Anomaly Detection and Localization*, VISAPP 2022.
