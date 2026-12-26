# Rà soát: việc nào làm được mà không cần ảnh mới hay máy thật

Mọi giới hạn đã ghi được chia ba loại. Loại vướng bộ ảnh hoặc phần cứng thì để lại, vì có viết code cũng không biết
đúng hay sai. Loại làm được thì làm, với mức đạt viết trước khi đo.

## 1. Phân loại

| Giới hạn | Vướng ở đâu |
|---|---|
| Sót thật dưới 1% chưa chứng minh được; mạng giao đi không có số riêng | Bộ ảnh: quá ít lỗi |
| Vết lõm nông vẫn lọt | Bộ ảnh không có vết lõm, và đèn không làm hiện vết lõm |
| Mặt khuất, hai đầu, độ lặp lại, tốc độ theo nhịp trạm | Phần cứng: cần nhiều góc quét, sản phẩm thật, máy tính ở trạm |
| Lời đáp của mạng chưa ổn định sát ngưỡng | Đã thử cho nhìn nhiều lần, không giúp được |
| Đổi điểm 3D sang pixel bằng phép gần đúng | **Làm được** |
| `dowel` trượt cổng nhiều sản phẩm trong một khung | **Làm được**, có thể cùng nguyên nhân với dòng trên |
| Điểm ảnh chết làm mạng giữ lại 38/91 mẫu tốt | **Làm được** |
| Mỗi lần gọi phải nạp lại mô hình (0,5–2,4 giây) | **Làm được** |
| Sập ngẫu nhiên khi biên dịch cho CPU có AVX2 | **Làm được**, tìm thấy lúc rà |

## 2. Mức đạt, chốt trước khi đo (2026-12-26)

**Phép chiếu.** Hiện dùng phép affine, lệch giữa 1,1 pixel (`dowel`) và 2,6 pixel (`cable_gland`) trên sản phẩm, có chỗ
hơn 5 pixel. Thay bằng phép chiếu đầy đủ khớp ngay trên ảnh quét. Nhận khi đạt cả sáu:

1. Lệch không quá 0,5 pixel ở mốc 95% trên sản phẩm.
2. Bản C++ và Python cùng điểm, lệch không quá 0,0001 mm trên mọi ảnh.
3. Chấm `test` một lần, ngưỡng đặt lại theo đúng quy tắc cũ: chỉ đo hình dạng thì sót không quá 3/104 và 34/87; hàng tốt
   bị giữ không quá 2/26 và 1/21; không loại con tốt nào.
4. Có ảnh màu, chấm chéo bằng sáu mạng cũ: sót không quá 2/87, mỗi nửa giữ không quá 2/21.
5. Cổng nhiều sản phẩm với luật cũ: `cable_gland` vẫn đạt. `dowel` thì ghi lại kết quả dù đạt hay không.
6. Không chậm hơn 5%.

**AVX2.** Sửa lỗi sập thì luôn làm. Chỉ bật mặc định khi nhanh hơn ít nhất 10% với sáu `cable_gland` có ảnh màu, điểm
lệch không quá 0,0001 mm và 20 lần chạy không sập.

**Điểm ảnh chết.** Vá trước khi cho mạng nhìn, đo trên 91 mẫu tốt không dùng để học và các lỗi thật (chấm chéo):

1. Với 0,2% điểm chết: giữ lại không quá 6/91 (hiện 38/91), với cả điểm chết sáng lẫn tối.
2. Ảnh gốc: số mẫu tốt bị giữ đổi không quá 1, và không sót thêm lỗi thật nào.

**Chạy thường trực.** Nhận tên file qua đầu vào chuẩn, trả lời ngay từng con; kết quả giống hệt khi truyền cả danh sách.

## 3. Phép chiếu, bản 1: trượt mức 3

| | Trước | Bản 1 | Mức |
|---|---|---|---|
| `dowel`, sót | 3/104 | **4/104** | ≤ 3 |
| `dowel`, hàng tốt bị giữ | 1/26 | 0/26 | ≤ 2 |
| `cable_gland` chỉ đo hình dạng, sót | 34/87 | 32/87 | ≤ 34 |
| `cable_gland`, hàng tốt bị giữ | 0/21 | **2/21** | ≤ 1 |

**Vì sao.** Trên mẫu tốt của `train`, phép chiếu cũ lệch nên cả dải mép dưới của sản phẩm bị báo thiếu nhẹ. Chiếu đúng thì
dải đó biến mất, nhưng điểm mẫu nằm đúng trên mép có lúc rơi vào pixel của khay ngay bên cạnh, nên bị tưởng là khuyết.
Vài mẫu tốt vì vậy tăng điểm từ 0,17 lên 0,34 mm và kéo ngưỡng lên theo.

**Bản 2.** Một điểm mẫu chỉ bị coi là khuyết khi không pixel nào trong ô 3 × 3 quanh nó đo được cao bằng nó. Một pixel là
sai số làm tròn (0,5) cộng độ lệch giữa hai lưới pixel của máy quét (0,24). Chọn trên mẫu tốt và lỗi giả, không nhìn `test`:

1. Điểm của mẫu tốt ở mốc 95% và 99% không cao hơn bản cũ, ở cả hai sản phẩm.
2. Tỉ lệ bắt lỗi giả trên mẫu `validation` không thấp hơn bản cũ (87% và 60%).

Đạt cả hai thì mới chấm `test`, và đó là lần chấm thứ hai của mục này.

**Bản 2 thử lần đầu: `dowel` đạt, `cable_gland` trượt cả hai điều** (mốc 95% từ 0,361 lên 0,395 mm, bắt 56%). Chỗ nới một
pixel vô tình lấy chiều cao của khay đắp vào pixel không có điểm đo, nên "không đo được" bị đổi thành "khuyết". Sửa: pixel
trống vẫn là pixel trống, trừ khi ngay cạnh đó đo được cao bằng điểm mẫu.

Sau khi sửa, mốc 95% của `cable_gland` xuống 0,339 mm nhưng mốc 99% vẫn lên 0,467 mm (cũ 0,407), do hai mẫu. Đai ốc của
sản phẩm này xoay tự do, nên góc đai của hai mẫu đó khác mọi mẫu tham chiếu. Sai lệch này có thật; phép chiếu cũ đặt nhầm
điểm vào giữa thân nên không thấy.

**Chọn giữa nới một và hai pixel, chốt trước khi đo.** Hai pixel bằng đúng độ lan của mỗi điểm khi vẽ bản đồ. Vì mốc 99% chỉ
do một hai mẫu quyết định, điều kiện 1 được thay bằng thứ người dùng thật sự nhận được, tính trên mẫu tốt và lỗi giả:

1. Tỉ lệ bắt lỗi giả không thấp hơn bản cũ, ở cả hai sản phẩm.
2. Mẫu tốt ngoài nhóm chỉnh bị giữ lại không nhiều hơn bản cũ (12/178 và 8/126).
3. Cả hai cùng đạt thì lấy bản bắt được nhiều hơn, tính gộp hai sản phẩm. Không bản nào đạt thì giữ phép chiếu cũ.

### Kết quả chọn (mẫu tốt và lỗi giả, chưa nhìn `test`): nới một pixel

| | `dowel` cũ | nới 1 | nới 2 | `cable_gland` cũ | nới 1 | nới 2 |
|---|---|---|---|---|---|---|
| Lỗi giả bắt được, mẫu vốn `OK` | 87,3% | **90,7%** | 86,9% | 60,2% | **64,4%** | 59,1% |
| Mẫu tốt ngoài nhóm chỉnh bị giữ | 12/178 | **7/178** | 6/178 | 8/126 | **7/126** | 5/126 |
| Ngưỡng xem lại (mm) | 0,253 | 0,206 | 0,206 | 0,351 | 0,331 | 0,312 |

Nới hai pixel trượt điều kiện 1 vì che mất vết nhỏ. Nới một pixel đạt cả hai. Đổi lại, vết lõm 2 mm của `dowel` bắt kém đi
(82% xuống 65%).

### Chấm `test` lần hai: vẫn trượt mức 3, vì một con `dowel`

| | Trước | Bản 2 | Mức | |
|---|---|---|---|---|
| `dowel`, sót | 3/104 | **4/104** | ≤ 3 | trượt |
| `dowel`, hàng tốt bị giữ | 1/26 | 0/26 | ≤ 2 | đạt |
| `cable_gland` chỉ đo hình dạng, sót | 34/87 | **28/87** | ≤ 34 | đạt |
| `cable_gland`, hàng tốt bị giữ | 0/21 | 1/21 | ≤ 1 | đạt |

Con sót thêm là `bent/006`: đo được 0,2043 mm, ngưỡng 0,2056 mm. Xem lại sau khi đã biết kết quả thì thấy nếu giữ lại
nhiều hàng tốt ngang bản cũ (16/274), bản mới không sót con `dowel` nào. Nhưng ngưỡng đó được nhìn từ `test` nên
không dùng, và mức đã đặt không dời.

### Hai điều kiện còn lại, và kết luận: không dùng

| Điều kiện | Kết quả | |
|---|---|---|
| 4. Có ảnh màu, chấm chéo | sót 1/87 (`cut/013`, như bản cũ), giữ 2/21 và 1/21 | đạt |
| 5. `cable_gland`, nhiều con một khung | chênh điểm ở mốc 95%: 0,015 → **0,024 mm** (mức 0,02); 3 con đổi kết luận | **trượt** |
| 5. `dowel`, nhiều con một khung | 0,027 → 0,049 mm; 3 con đổi kết luận (trước 2) | trượt, trước cũng trượt |

Trượt hai trong sáu điều kiện nên **giữ phép affine cũ**. Bản mới chỉ giúp khi `cable_gland` không có ảnh màu; có ảnh màu
thì số lỗi sót không đổi. Khung trong điều kiện 5 là ảnh ghép từ nhiều ảnh quét, nên không có một phép chiếu chung cho cả
khung. Đó có thể là lý do phép chiếu chính xác lại kém hơn ở đây, nhưng chưa kiểm chứng được khi không có ảnh nhiều con thật.

## 4. Điểm ảnh chết: đạt

Pixel nào khác hẳn (hơn 40 mức xám) mọi pixel kề, trừ nhiều nhất một, thì được thay bằng trung vị của các pixel kề. Vết xước
rộng một pixel vẫn còn, vì mỗi pixel của nó có hai pixel kề giống nó. Đo bằng bản đồ sai lệch của cách đo đang dùng:

| | Không vá | Có vá | Mức |
|---|---|---|---|
| Mạng giao đi, 0,2% điểm chết trắng: mẫu tốt bị giữ | 38/91 | **3/91** | ≤ 6 |
| Mạng giao đi, 0,2% điểm chết đen | 91/91 | **4/91** | ≤ 6 |
| Sáu mạng chấm chéo, trắng, nửa tệ hơn | 75/91 | **5/91** | ≤ 6 |
| Ảnh gốc: mẫu tốt bị giữ | 3/91 | 3/91, đúng ba con đó | đổi ≤ 1 |
| Ảnh gốc: lỗi thật bị sót | 1/87 | 1/87, vẫn `cut/013` | không thêm |

Mười sáu kiểu ảnh kém còn lại hầu như không đổi: lệch nhiều nhất một mẫu tốt mỗi kiểu với mạng giao đi. Không vá được: từ ba
điểm chết dính nhau trở lên, hoặc cả một hàng chết.

Đo lại cả bảng vết lõm và cục lồi trong khung sáu con bằng chương trình đã có bước vá: 1 trên 783 lần thử đổi kết luận, không
tỉ lệ nào đã công bố phải sửa. Số về góc chụp của `cable_gland` đo trước khi có bước vá và chưa đo lại.

Bước vá mất khoảng 1 ms cho khung 1020 × 680 pixel, 5 ms khi chỉ dùng một nhân. Cả khung sáu con vẫn mất 1,3–1,4 giây.

## 5. AVX2: hết sập, nhưng không bật mặc định

Bản biên dịch cho CPU có AVX2 sập ở khoảng một nửa số lần chạy với `cable_gland`. Lý do: `std::stable_sort` xin vùng nhớ tạm
không theo độ căn lề mà ma trận của Eigen cần khi có AVX. Bản thường không bị. Đã sửa, và thêm một dòng kiểm tra lúc biên
dịch để lỗi không quay lại.

| Khung sáu `cable_gland` có ảnh màu, 20 lần mỗi bản, chạy xen kẽ | Bản thường | Bản AVX2 | Mức |
|---|---|---|---|
| Số lần sập | 0 | 0 | 0 |
| Trung vị | 1,33 s | 1,30 s, nhanh hơn 2,2% | ≥ 10% |
| Lệch điểm | | 0 mm | ≤ 0,0001 mm |

Chưa tới 10% nên không bật mặc định. Ai cần vẫn biên dịch được bằng `-DCMAKE_CXX_FLAGS=-march=x86-64-v3`.

## 6. Chạy thường trực: đạt

`inspect --stdin` nạp mô hình một lần rồi chờ. Với 20 ảnh quét thật của `dowel`, từng câu trả lời giống hệt khi truyền cả
danh sách. Bài thử tự động chỉ gửi file sau khi đã nhận xong câu trả lời của file trước, nên câu trả lời bị giữ lại trong bộ
đệm là trượt ngay. File hỏng trả mã 4 và chương trình chạy tiếp. Log có thêm cột thời điểm.

Gộp kết luận của nhiều góc chụp thì không cần viết thêm: truyền mọi ảnh quét của một sản phẩm trong cùng một lệnh, mã thoát
đã là kết luận xấu nhất. Chỗ còn thiếu là ảnh nhiều góc của cùng một sản phẩm để thử.
