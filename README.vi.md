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

## Cài đặt và chạy

Dùng Docker, không cần bộ dữ liệu:

```bash
docker build -t visionqc .
```

```bash
docker run --rm visionqc
```

Lệnh thứ hai kiểm tra bốn sản phẩm do máy tính tạo ra và trả lời:

```text
OK  visionqc-demo/good.tiff  0.162672 mm
REVIEW  visionqc-demo/shallow_dent.tiff  near_limit  0.712633 mm
NG  visionqc-demo/deep_dent.tiff  deviation  1.995714 mm
UNMEASURABLE  visionqc-demo/empty_tray.tiff  no_part
```

Lệnh này cho biết chương trình chạy được, không nói lên độ chính xác; độ chính xác xem ở bảng kết quả phía trên.

Máy ở trạm dùng Ubuntu 24.04 thì có gói `.deb` nhỏ gọn. Cách cài gói đó, tự biên dịch, kiểm tra sản phẩm của bạn và huấn luyện: [hướng dẫn dùng](docs/usage.md) (tiếng Anh).

## Giới hạn

- Đây là bản thử nghiệm, chưa chạy với máy quét thật hay trong nhà máy.
- Một lần quét thấy chưa tới nửa sản phẩm, nên mặt khuất không được kiểm tra.
- Phần lớn vết lõm nông vẫn lọt.

[Kết quả chi tiết, giới hạn và việc tiếp theo](docs/results.vi.md) · [Nhật ký thử nghiệm](docs/thu-nghiem.md)

## Giấy phép

Code: [MIT](LICENSE). Ảnh trong `docs/images/` và mạng học từ bộ dữ liệu: [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/), phi thương mại. Bộ dữ liệu: Bergmann và cộng sự, *The MVTec 3D-AD Dataset for Unsupervised 3D Anomaly Detection and Localization*, VISAPP 2022.
