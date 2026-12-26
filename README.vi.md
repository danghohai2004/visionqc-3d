# VisionQC 3D

Kiểm tra lỗi sản phẩm bằng ảnh quét 3D và, với sản phẩm cần đến, thêm ảnh màu chụp cùng góc. Bộ kiểm tra là một chương trình C++17 chạy bằng CPU. Mỗi sản phẩm nhận một trong bốn kết luận:

| Kết luận | Ý nghĩa |
|---|---|
| `OK` | Đạt |
| `REVIEW` | Máy không chắc. Cần người xem; ảnh khoanh sẵn chỗ nghi ngờ |
| `NG` | Hình dạng sai rõ ràng, kèm vị trí và kích thước (mm) |
| `UNMEASURABLE` | Ảnh quét không đáng tin, kèm lý do |

Đây là bản thử nghiệm, đo trên bộ dữ liệu công khai, chưa dùng trong nhà máy. Xem [còn thiếu gì](#muốn-đưa-vào-nhà-máy-thì-còn-thiếu-gì).

[Kết quả chi tiết](docs/results.vi.md) · [Chạy lại, huấn luyện và kiểm tra](docs/usage.vi.md) · [English](README.md) (bản chính)

![Ảnh động: sáu sản phẩm trượt vào khung, rồi từng con hiện kết luận, vòng khoanh chỗ lỗi và lỗi thật của nó](docs/images/demo.gif)

*Vòng đỏ: lệch hình dạng. Vòng vàng: mạng thấy hư hại trên bề mặt. Các con được chọn ngẫu nhiên và mạng chưa từng thấy; thời gian hiện ra là thời gian đo thật. Ba cảnh này không sót lỗi nào, nhưng trên cả bộ ảnh thi thì có. Khung được ghép từ ảnh quét từng con, không phải quay trên băng chuyền. Ảnh phỏng theo [MVTec 3D-AD](https://www.mvtec.com/company/research/datasets/mvtec-3d-ad), CC BY-NC-SA 4.0.*

## Kết quả

Đo trên ảnh `test` của MVTec 3D-AD. Lỗi bị tính là sót khi ra `OK`, vì sau đó không ai nhìn lại nữa.

| Sản phẩm | Dùng | Lỗi bị sót | Hàng tốt phải xem lại | Hàng tốt bị loại |
|---|---|---|---|---|
| `dowel` (tắc kê) | Hình dạng | **3/104** | 1/26 | 0/26 |
| `cable_gland` (ốc siết cáp) | Hình dạng | 34/87 | 0/21 | 0/21 |
| `cable_gland` | Hình dạng và ảnh màu | **1/87**, có thể thành 2 khi ảnh hơi kém đi | 0–2/21 | 0/21 |

Các số này chưa nói lên điều gì:

- **Ít mẫu.** Với độ tin cậy 95%, tỉ lệ sót thật dưới 7,3% (`dowel`) và dưới 7,1% (`cable_gland` có ảnh màu, tính là sót 2). Chưa chứng minh được là dưới 1%.
- **Kết quả có ảnh màu là chấm chéo.** Mạng học nửa số lỗi này thì chấm nửa kia, theo mức đạt đã viết trước. Mạng giao đi đã học hết các lỗi, nên không có số của riêng nó.
- **Bộ ảnh `test` đã được chấm nhiều lần** trong lúc phát triển, và mức xem lại được chọn sau khi so kết quả trên đó. Hàng mới có thể cho kết quả kém hơn một chút.
- **Một góc chụp thấy chưa tới nửa mặt ngoài**, 48% với `dowel` và 42% với `cable_gland`. Lỗi ở mặt úp xuống thì không bao giờ thấy, và các số trên không tính tới. Xem [một góc chụp bỏ lỡ những gì](docs/results.vi.md#một-góc-chụp-bỏ-lỡ-những-gì).
- **Phần lớn vết lõm nông vẫn lọt.** Bộ ảnh thi không có vết lõm nào. Khi giả lập, có ảnh màu, máy bắt được 47–73% số vết lõm và cục lồi trơn cỡ 1 mm, và 10–39% số vết 0,5 mm, tùy kiểu sáng.
- **Không so được với các bài báo về bộ dữ liệu này**, vì họ chỉ học từ hàng tốt.

![Sáu ốc siết cáp: một con đạt, con cong và con khuyết bị loại, lỗ nhỏ và ren mòn được chuyển cho người xem, một vết cắt nông bị sót](docs/images/cable_gland.jpg)

*Hàng trên: ảnh cho người xem. Hàng dưới: bề mặt lệch bao nhiêu so với hàng tốt. Lỗ nhỏ và ren mòn gần như không hiện ở hàng dưới, nên sản phẩm này cần ảnh màu. Con cuối có vết cắt nông mà cả hai cách đều sót. Ảnh phỏng theo [MVTec 3D-AD](https://www.mvtec.com/company/research/datasets/mvtec-3d-ad), CC BY-NC-SA 4.0.*

Thời gian trên laptop Ryzen 7 5800H, không dùng card đồ họa, tính cả đọc file, không tính nạp mô hình:

| | Một con | Sáu con trong một khung |
|---|---|---|
| `dowel` | 0,08 s | 0,52 s |
| `cable_gland`, hình dạng và ảnh màu | 0,21 s | **1,3–1,4 s** |

[Kết quả chi tiết](docs/results.vi.md) có thêm: từng loại lỗi, lỗi nhỏ đến đâu thì bắt được, ảnh kém, ảnh quét hỏng, nhiều con một khung, bài thử trang xem lại với người thật, và những cách đã thử rồi bỏ.

## Cách hoạt động

1. Tìm mặt khay, giữ lại phần nhô lên.
2. Kiểm tra ảnh quét. Khay trống, có vật thứ hai, sản phẩm chạm mép ảnh hoặc mất quá nhiều điểm thì ra `UNMEASURABLE`.
3. Khớp (ICP) với 48 mẫu tốt (`cable_gland`: 47), giữ 20 mẫu giống nhất.
4. Đo khoảng cách hai chiều: sản phẩm → mẫu tìm phần thừa hoặc biến dạng, mẫu → sản phẩm tìm phần thiếu. Chỗ chỉ bị che khuất khỏi máy quét thì bỏ qua.
5. Vùng vượt ngưỡng `NG` thì sản phẩm là `NG`; vượt ngưỡng xem lại (thấp hơn) thì là `REVIEW`. Cả hai ngưỡng chỉ lấy từ hàng tốt.
6. Với `cable_gland`, một mạng U-Net nhỏ nhìn ảnh màu cùng bản đồ lệch. Thấy hư hại bề mặt thì chuyển thành `REVIEW`. **Mạng chỉ được gọi người xem, không bao giờ tự loại hàng hay lật lại kết quả đo hình dạng.**

Mạng được huấn luyện bằng PyTorch, xuất sang ONNX và chạy bằng OpenCV ngay trong chương trình C++. Python dùng ngoài dây chuyền để chọn ngưỡng, tạo lỗi giả, huấn luyện và đánh giá. Phép đo hình dạng có một bản Python viết riêng, cho cùng điểm với chương trình C++, lệch không quá 0,0001 mm trên 711 ảnh quét.

## Cài đặt và chạy

Ubuntu 24.04, Python 3.12.

```bash
sudo apt install cmake g++ pkg-config libeigen3-dev libopencv-dev libflann-dev libgtest-dev
```

```bash
cmake -S cpp -B cpp/build && cmake --build cpp/build -j4
```

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

Chạy test, không cần bộ dữ liệu:

```bash
ctest --test-dir cpp/build -j4
```

```bash
.venv/bin/pytest -q
```

Nếu máy đã nạp ROS 2 và pytest báo lỗi `launch_testing`, đặt `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`.

Khi đã có [bộ dữ liệu](docs/usage.vi.md#dữ-liệu), đo `dowel` rồi kiểm tra một con bị cong:

```bash
.venv/bin/python scripts/evaluate_3d.py
```

```bash
cpp/build/visionqc inspect --model results/dowel/inspector_cpp/model.yml.gz --log results/log.csv --heatmap-dir results/heatmap datasets/mvtec_3d_ad/dowel/test/bent/xyz/000.tiff
```

Mã thoát: 0 `OK`, 1 `REVIEW`, 2 `NG`, 3 `UNMEASURABLE`, 4 lỗi chương trình. Log và ảnh khoanh lỗi nằm trong `results/`. Ảnh màu, nhiều con một khung, trang xem lại, huấn luyện và các tham số khác có trong [docs/usage.vi.md](docs/usage.vi.md).

## Muốn đưa vào nhà máy thì còn thiếu gì

Chương trình chấm các ảnh quét đã lưu thành file. Những việc còn phải làm, gần đúng theo thứ tự:

| Còn thiếu | Bước đầu tiên |
|---|---|
| Máy quét và sản phẩm thật | Quét khoảng 50 mẫu tốt và các lỗi đã biết của một sản phẩm, rồi đo lại |
| Góc chụp cho các mặt còn lại. Hai góc vẫn hở hai bên hông; ba góc bắt được 91% vết khuyết giả 3 mm quanh `cable_gland`, một góc chỉ 32% | Xoay sản phẩm 120° giữa ba lần quét, thêm camera cho mỗi đầu, rồi thử các lỗi đã biết đặt quay lưng về máy quét |
| Đèn làm hiện vết lõm. Dạy mạng thêm không giải quyết được | Thử đèn chiếu xiên thấp trên vài con bị lõm |
| Thêm mẫu lỗi. Muốn chứng minh sót dưới 1% thì cần khoảng 300 lỗi mà không sót con nào | Gom hàng bị loại từ sản xuất, để riêng một phần không cho mạng thấy |
| Độ lặp lại trên vật thật; hiện mới giả lập | Quét 10 sản phẩm, mỗi cái 10 lần, nhấc ra đặt lại giữa các lần |
| Danh sách lỗi phải bắt | Thống nhất cỡ nhỏ nhất với bộ phận chất lượng, rồi thử đúng cỡ đó |
| Người xem lại. Cứ 1.000 hàng tốt có khoảng 50 tới 70 cái phải xem, ước tính từ chưa tới 100 mẫu | Thống nhất ai xem, rồi đếm lại trên 1.000 sản phẩm thật đầu tiên |
| Tín hiệu chụp và tín hiệu gạt hàng lỗi | Chương trình đã [chạy thường trực](docs/usage.vi.md#chạy-thường-trực-ở-trạm) và trả lời ngay từng ảnh quét; còn phải nối hai tín hiệu vào |
| Tốc độ theo nhịp trạm. Riêng phần tính cho phép khoảng 270 `cable_gland` mỗi phút, sáu con một khung | Hỏi thời gian cho phép mỗi sản phẩm, rồi đo trên máy tính sẽ dùng |
| Theo dõi trôi lệch khi khuôn mòn hoặc máy quét bị xê dịch | Mỗi ca đo lại một mẫu chuẩn và vẽ điểm của nó |

<img src="docs/images/views.vi.png" width="620" alt="Các vòng tròn là mặt cắt ngang của sản phẩm với một, hai và ba camera xung quanh. Một hoặc hai camera thì vết khuyết ở hai bên hông bị sót; ba camera thì bắt được gần hết">

*Vết khuyết giả 3 mm ở chỗ bất kỳ quanh thân, chưa tính hai đầu. Càng đậm là càng dễ bắt được.*

Chỗ dùng thực tế đầu tiên là trạm kiểm tra lấy mẫu, hoặc lớp kiểm tra thêm bên cạnh người kiểm hàng. Chưa đủ để thay người kiểm hàng.

[Các giới hạn khác](docs/results.vi.md#giới-hạn), như vật lạ thấp hơn 4 mm và vết xước trên `dowel`, nằm trong kết quả chi tiết.

## Trong repo có gì

| Thư mục | Nội dung |
|---|---|
| `cpp/` | Bộ kiểm tra: thư viện, chương trình dòng lệnh, test GoogleTest |
| `src/visionqc/` | Bản Python để đối chiếu, đọc dữ liệu, lỗi giả, mạng, chỉ số |
| `scripts/` | Đánh giá, huấn luyện, đo tốc độ, trang xem lại |
| `configs/` | Tham số của từng sản phẩm |
| `tests/` | Test Python, có chạy cả chương trình C++ |
| `docs/` | Kết quả chi tiết và cách dùng (Anh, Việt); thiết kế, ghi chép và giải thích (Việt) |

- Giải thích bằng lời thường: [giai đoạn 1](docs/giai-thich/giai-doan-1.md) · [2](docs/giai-thich/giai-doan-2.md) · [3](docs/giai-thich/giai-doan-3.md) · [4](docs/giai-thich/giai-doan-4.md) · [5: ảnh màu và người xem lại](docs/giai-thich/giai-doan-5.md)
- Bản ghi thử nghiệm: [`cable_gland`, phép đo hình dạng](docs/thu-nghiem/cable-gland.md) · [ảnh màu, người xem, tốc độ](docs/thu-nghiem/anh-mau-va-nguoi-xem.md) · [cần mấy góc chụp](docs/thu-nghiem/goc-chup.md) · [rà soát việc còn lại](docs/thu-nghiem/ra-soat.md)
- Thiết kế: [bộ kiểm tra](docs/specs/2026-12-24-visionqc-inspection-design.md) · [ảnh màu và người xem](docs/specs/2026-12-25-human-review-colour-design.md) · [tốc độ và lỗi thật](docs/specs/2026-12-25-speed-and-real-defects-design.md) · [trang xem lại](docs/specs/2026-12-26-review-screen-design.md)

## Giấy phép và bộ dữ liệu

Code dùng [giấy phép MIT](LICENSE). Giấy phép này không áp dụng cho bộ dữ liệu, mạng huấn luyện từ nó và các ảnh trong `docs/images/`: chúng theo [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/), chỉ dùng phi thương mại.

Paul Bergmann, Xin Jin, David Sattlegger, Carsten Steger: *The MVTec 3D-AD Dataset for Unsupervised 3D Anomaly Detection and Localization*, VISAPP 2022.
