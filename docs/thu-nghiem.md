# Nhật ký thử nghiệm

[Về README](../README.vi.md) · [Kết quả chi tiết](results.vi.md)

Đã thử gì, mức đạt đặt ra trước là bao nhiêu, kết quả ra sao, vì sao giữ hay bỏ. Số đang dùng của chương trình nằm trong [kết quả chi tiết](results.vi.md); số ở đây là của lúc thử, nên có chỗ khác.

Đây là bản rút gọn. Bản đầy đủ, với mọi bảng số, còn trong lịch sử git:

```bash
git show 7f9ddd5:docs/thu-nghiem/anh-mau-va-nguoi-xem.md
```

Cùng chỗ đó có `cable-gland.md`, `goc-chup.md`, `ra-soat.md` và bốn bản thiết kế trong `docs/specs/`.

## Cách làm việc

1. **Mức đạt viết trước khi đo.** Trượt thì ghi là trượt. Không dời mức sau khi đã thấy số.
2. **Chọn trên hàng tốt và lỗi giả.** Ảnh `test` chỉ để chấm. Có một ngoại lệ, ghi rõ ở [mục 5](#5-bớt-hàng-phải-xem-lại-từ-10-xuống-5).
3. **Mạng không bao giờ chấm ảnh nó đã học.** Ảnh lỗi được chia đôi: học nửa này, chấm nửa kia.
4. **Ghi cả lần trượt và chỗ kém đi.**

## Tóm tắt

| Thử gì | Mức đặt trước | Kết quả | |
|---|---|---|---|
| Đem sang sản phẩm thứ hai, giữ nguyên tham số | công bố dù ra sao | không đo được con tốt nào; sửa xong bắt 43/85 lỗi | sửa |
| Bỏ qua phần tự che khuất | lỗi giả bắt thêm ≥ 10 điểm % | thêm 11,6 điểm; bắt 50/85 lỗi | nhận |
| PatchCore (anomalib) trên ảnh màu | bắt ≥ 60% vết giả, cả hai loại | vết xước 58% | **bỏ** |
| Chạy mạng ngay trong C++ | lệch ≤ 0,001; thêm ≤ 0,3 giây một nhân | lệch 0,00001; 0,19 giây | nhận |
| Mạng chỉ học lỗi giả | ba điều kiện, tối đa hai lượt | trượt cả hai lượt vì sót vết xước | **bỏ** |
| Mạng học thêm lỗi thật | sót ≤ 11/87 | sót 2/87 | nhận |
| Dạy mạng quen ảnh kém | 12 kiểu ảnh: giữ oan ≤ 18/91 | nhiều nhất 11/91; sót 1/87 | nhận |
| Nhiều con một khung | điểm lệch ≤ 0,02 mm ở mốc 95% | `cable_gland` 0,015; `dowel` 0,027 | `dowel` **trượt** |
| Bảng tra điểm gần nhất | sáu `cable_gland` ≤ 2,0 giây | 4,53 xuống 1,67 giây | nhận |
| Cắt ảnh sát từng con | nhanh hơn ≥ 0,35 giây | nhanh hơn 0,43–0,63 giây | nhận |
| Khớp hình bằng 1/4 số điểm | ≤ 1,6 giây, có ảnh màu | 1,34 giây | nhận |
| Cho mạng nhìn vài lần rồi lấy trung bình | ít con đổi kết luận hơn | không giảm | **bỏ** |
| Dạy mạng về vết lõm | vết 0,5 mm bắt thêm ≥ 15 điểm % | thêm 4 điểm | **bỏ** |
| Bớt hàng phải xem lại, 10% xuống 5% | sót ≤ 2/87 và ≤ 3/104 | 1/87 và 3/104 | nhận |
| Trang xem 20 con một màn | nhanh gấp đôi xem từng con | 1,16 so với 1,25 giây mỗi con | **trượt** |
| Cần mấy góc chụp | ≥ 95% mặt ngoài đủ rõ | ba góc, trừ vết 3 mm trên `cable_gland` | đã đo |
| Phép chiếu 3D chính xác hơn | sáu điều kiện | trượt hai | **bỏ** |
| Vá điểm ảnh chết | giữ oan ≤ 6/91 | 38 xuống 3 | nhận |
| Biên dịch cho AVX2 | nhanh hơn ≥ 10% | 2,2% | không bật |

## 1. Đo hình dạng

### Các lựa chọn chính và lý do

| Chọn | Vì sao |
|---|---|
| Chỉ học từ hàng tốt | Trong sản xuất, lỗi hiếm và không ai liệt kê hết được. Điểm tính bằng mm nên người vận hành hiểu |
| Đo hai chiều | Vật → mẫu thấy phần thừa. Mất một mảnh thì các điểm còn lại vẫn nằm đúng trên mẫu, nên phải đo thêm mẫu → vật |
| 48 mẫu tham chiếu, so kỹ 20 mẫu giống nhất | Sản phẩm nằm ở nhiều góc lăn. So với 7 mẫu, 20 mẫu bắt 111/120 lỗi giả thay vì 79/120; tới 48 mẫu lại giảm còn 104 |
| Tìm mặt khay bằng bình phương tối thiểu lặp, không dùng RANSAC | RANSAC chạy đa luồng cho điểm khác nhau tới 0,55 mm giữa hai lần chạy |
| Có câu trả lời "không đo được" | Cảm biến mất điểm mà báo `NG` thì vứt oan hàng tốt, báo `OK` thì lọt lỗi. Cả hai đều sai |
| Chương trình C++, có bản Python đối chiếu | Một file chạy dễ đặt ở xưởng hơn môi trường Python. Hai bản cùng điểm trên 711 ảnh, lệch không quá 0,0001 mm |

Lần đối chiếu C++ và Python đầu tiên **trượt**: một mẫu lệch 0,43 mm vì thư viện toán tự lật chiều trục dài. Quy tắc lật đoán từ 8 mẫu là sai; kiểm tra trên cả 452 mẫu mới ra quy tắc đúng.

### Sản phẩm thứ hai

Với tham số của `dowel`, máy không đo được con `cable_gland` tốt nào. Ba điều máy ngầm tin đều sai:

1. Mặt khay là mặt phẳng khớp nhất với mọi điểm. Vật cao gần 40 mm kéo mặt phẳng đó lệch đi. Giờ mặt khay chỉ lấy từ nửa số điểm gần nó nhất.
2. Mảng trống lớn là do cảm biến bị che. Khay tối mất điểm lấm tấm khắp nơi. Giờ các đốm hẹp hơn 3 pixel bị bỏ qua.
3. Sản phẩm là một khối liền và khay phẳng tới 2 mm. Giờ các giới hạn này đặt riêng cho từng sản phẩm.

### Phần tự che khuất

Máy bắt 43/85 lỗi (bộ `test` có 87, hai con máy từ chối đo). Nguyên nhân: vật cao tự che một phần của nó, và máy tưởng phần bị che là "thiếu". Hàng tốt vì vậy cũng bị điểm cao, đẩy ngưỡng lên và lỗi nông lọt qua.

Quy tắc mới so chiều cao tại đúng pixel. Đo được cao hơn điểm mẫu thì điểm đó bị che, không tính. Thấp hơn thì là thiếu. Pixel trống vẫn tính là thiếu, vì lỗ thủng thật cũng có thể trông như vậy; thử bỏ qua cả pixel trống thì máy gần như mù với lỗ thủng (bắt 4% thay vì 79%).

| Bộ `test`, chấm một lần | Trước | Sau |
|---|---|---|
| `cable_gland`: lỗi bắt được | 43/85 | 50/85 |
| `dowel`: lỗi bắt được | 104/104 | **101/104** |
| `dowel`: hàng tốt bị loại | 0/26 | 1/26 |

`dowel` kém đi, nhưng quyết định dùng chung đã commit trước khi chấm nên vẫn giữ. Mức tăng ở lần thử nháp là 20 điểm phần trăm; trên mẫu chưa dùng chỉ còn 11,6. Chọn cách tốt nhất trong vài chục cách trên ít mẫu thì luôn bị lạc quan như vậy.

## 2. Cho máy nhìn ảnh màu

### Hai cách không đạt

**PatchCore.** Mạng có sẵn tìm chỗ nào trên ảnh không giống hàng tốt nào. Bắt 75% vết sẫm nhưng chỉ 58% vết xước, dưới mức 60%. Ghép vào phép đo 3D ở cùng mức loại nhầm 5% thì bắt lỗi hình dạng kém đi 5,2 điểm, quá mức 5. Chữ dập nổi trên hàng tốt cũng bị coi là lạ.

**Mạng tự dạy, chỉ bằng lỗi giả.** Cổng cần bắt ít nhất 166/184 vết xước. Lượt một được 150 và 153. Lượt hai đổi cách tính điểm, được 147 và 151. Quyết định theo hạt giống 0 như đã chốt: hạt giống 2 đạt cả hai lượt, nhưng chọn lại hạt giống sau khi xem kết quả thì cổng không còn ý nghĩa. Lý do thật: ngưỡng do vài mẫu tốt cao điểm nhất quyết định, nên học lại là ra ngưỡng khác, từ 0,04 tới 0,73.

### Cách được nhận: học thêm lỗi thật

87 ảnh lỗi của `cable_gland` được chia đôi. Mỗi nửa do ba mạng chỉ học nửa kia chấm, lấy trung bình. Sáu cặp ảnh nghi là chụp cùng một con được tìm bằng mắt và xếp về cùng một nửa. Chương trình ghi dấu trước khi chấm và từ chối chấm lại.

| Lỗi thật ra `OK` (sót) | Chỉ đo hình dạng | Lần 1 | Lần 2, học thêm ảnh kém |
|---|---|---|---|
| Cong | 0/21 | 0/21 | 0/21 |
| Khuyết | 4/22 | 1/22 | 1/22 |
| Thủng | 9/22 | 1/22 | 0/22 |
| Hỏng ren | 9/22 | 0/22 | 0/22 |
| **Tổng** | **22/87** | **2/87** | **1/87** |
| Hàng tốt bị giữ, trung bình hai nửa | 0/21 | 3/21 | 1,5/21 |

Cột đầu dùng cùng mức giữ hàng tốt với hai cột sau. Khi chấm riêng, với ngưỡng không lấy từ `validation`, bản chỉ đo hình dạng lúc đó sót 30/87. Tám lỗi nằm giữa hai ngưỡng chỉ cách nhau 0,017 mm, nên con số này rất nhạy với ngưỡng.

**Vì sao có lần 2.** Mạng của lần 1 giữ lại cả 91/91 con tốt khi ảnh chỉ hơi nhiễu, tức là gần như không dùng được với máy ảnh thật. Dạy lại với một nửa số ảnh bị làm kém ngẫu nhiên thì còn 9/91. Trong 12 kiểu ảnh kém nhẹ để chấm có ba kiểu mạng chưa hề học.

**Mạng nhìn đúng chỗ hỏng.** Che vùng lỗi đi thì chỉ còn 4/85 ảnh vượt ngưỡng.

**Con còn sót:** `cut/013`, vết cắt nông sát chân ren, màu gần giống nhựa xung quanh. `cut/017` chỉ vừa đủ điểm nên ảnh kém đi là lọt. Vì vậy số để dẫn là sót 1–2/87.

### Mạng nhỏ tới đâu

Mức đặt trước là thêm không quá 0,3 giây trên một nhân. Mạng 16 kênh lúc đầu đo được 0,294 giây, nhìn như đạt; đo lặp lại và tính đủ phần đọc ảnh thì lên 0,300–0,305. Vì vậy chọn 12 kênh, 0,19 giây.

### Mạng chỉ được gọi người

Mạng chỉ đổi `OK` thành `REVIEW`, không bao giờ tự loại hàng. Có con tốt được mạng cho điểm gần tuyệt đối, nên để mạng tự loại thì sẽ vứt oan.

### Hai chuyện bất ngờ

- **Mép răng cưa.** Ghép thử sáu con vào một khung thì 81/83 con tốt bị giữ. Lỗi ở công cụ ghép: nó làm mép vật bị răng cưa. Lúc đó chỉ sửa công cụ, không thử các kiểu ảnh kém khác, nên mãi sau mới biết nhiễu và ảnh nén cũng làm mạng hỏng. Bài học: một kiểu ảnh lạ làm mạng sai thì phải thử cả họ.
- **Card đồ họa tính bớt chính xác.** Điểm của C++ lệch Python 0,0014, quá mức 0,001. C++ mới đúng: PyTorch mặc định cho card tính bằng số rút gọn. Sửa phía Python, không nới mức; độ lệch còn 0,0000014.

## 3. Vết lõm

Bộ `test` không có vết lõm nào, nên phải giả lập. Ảnh màu được tô lại sáng tối theo hình dạng mới, không có bóng đổ.

**Lần đo đầu ra 88%, và con số đó không đáng tin.** Ảnh sạch, mỗi ảnh một con, vết sâu 1 mm quá rõ. Vị trí lỗi lại dùng chung hạt giống giữa các cỡ, nên 152 lần thử thật ra chỉ là 19 vị trí. Đo lại cho giống sản xuất hơn: sáu con một khung, ảnh hơi kém, vị trí bốc lại mỗi lần.

| Không ra `OK`, vết trơn Ø 2–6 mm, mức xem lại 10% | Chỉ đo hình dạng | Có ảnh màu |
|---|---|---|
| 1 mm | 20% | 71% |
| 0,5 mm | 2% | 29% |
| 0,3 mm | 0% | 6% |
| 0,05 mm, để đối chứng | 0/85 | 0/84 |

**Dạy mạng về vết lõm: trượt.** Phỏng đoán là mạng chưa được dạy rằng vết lõm làm đổi sáng tối. Dạy xong, vết 0,5 mm chỉ đi từ 25% lên 29%, trong khi mức đặt trước là thêm 15 điểm. Đếm lại thì thấy lý do: vết làm ảnh đổi dưới 8 mức trên 255 thì mạng nào cũng chỉ bắt 1–2%, trên 60 mức thì 84–87%. Vết nông gần như không hiện trên ảnh, nên học thêm không giúp. Việc nên thử trước ở nhà máy là đổi đèn.

## 4. Tốc độ

Sáu `cable_gland` một khung, Ryzen 7 5800H, mọi nhân. Mỗi thay đổi phải giữ được khả năng bắt lỗi theo mức đặt trước:

| Bước | Trước | Sau |
|---|---|---|
| Báo trước khoảng cách tối đa khi tìm điểm gần nhất | 6,03 giây | 4,76 giây |
| Bảng tra điểm gần nhất, và chia khay thành ô để gom cụm | 4,53 giây | 1,67 giây |
| *Thêm mạng ảnh màu* | | *2,34–2,54 giây* |
| Mạng chỉ nhìn ô 256 × 256 sát vật thay vì 400 × 400 | 2,50 giây | 2,01 giây |
| Khớp hình bằng 1/4 số điểm; phép đo vẫn dùng đủ điểm | 1,86 giây | 1,34 giây |

Số "trước" của mỗi dòng đo cùng buổi với số "sau", nên không nối thẳng từ dòng trên xuống.

- **Lần đầu không đạt mục tiêu:** cần 3 giây, chỉ được 4,8. Tìm điểm gần nhất chiếm khoảng 88% thời gian một nhân, nên mới chuyển sang bảng tra.
- **Bảng tra đơn giản thì sai.** Test khớp hình bắt được vật trượt 0,27 mm. Thêm bước xét 8 điểm kề bên thì 99% lần tra ra đúng điểm gần nhất.
- **Chia việc gom cụm cho nhiều nhân cũng bỏ.** Khi máy bận nó chậm từ 0,9 lên 7 giây.
- **Khớp bằng 1/4 số điểm có kém đi một chút** khi chỉ đo hình dạng `cable_gland`: sót 32 thay vì 30, do ngưỡng tính lại cao hơn. Có ảnh màu thì không đổi.

## 5. Bớt hàng phải xem lại, từ 10% xuống 5%

Mức này là phần hàng tốt được phép không ra `OK`. Chỉ ngưỡng đổi, mạng và phép đo giữ nguyên:

| Mức | `cable_gland` có ảnh màu, sót | `dowel`, sót |
|---|---|---|
| 10% | 1/87 | 3/104 |
| **5%, đã chọn** | **1/87** | **3/104** |
| 3% | 1/87 | 4/104 |
| 2% | 4/87 | 6/104 |
| 1% | 4/87 | 9/104 |

Mức 3% nằm sát chỗ số lỗi lọt tăng vọt: bốc lại nhóm hàng tốt để chỉnh ngưỡng 1.000 lần thì `cable_gland` có thể sót tới 8, còn mức 5% tới 4.

**Điểm yếu:** các mức này được so trên chính ảnh lỗi `test`. Vì vậy 1/87 và 3/104 không còn là phép thử độc lập, và có thể hơi đẹp hơn thực tế.

## 6. Nhiều con trong một khung

Khung ghép từ mẫu `validation`, 3–6 con, xoay bốn hướng, có cả lỗi giả:

| | Mức | `dowel` | `cable_gland` |
|---|---|---|---|
| Tách đúng số con | mọi khung | 38/38 | 24/24 |
| Điểm lệch so với đo riêng, mốc 95% | ≤ 0,02 mm | **0,027, trượt** | 0,015 |
| Đổi kết luận khi điểm cách ngưỡng hơn 0,02 mm | 0 | **1/170, trượt** | 0/115 |
| Hai con dính nhau mà ra `OK` | 0 | 0/76 | 0/35 |

Không lỗi giả nào đổi kết luận. Mức 0,02 mm được đặt từ một lần thử chỉ có sáu con nên có thể quá chặt, nhưng nới ra sau khi thấy số thì cổng không còn ý nghĩa. Nguyên nhân ở `dowel` chưa chắc chắn: bỏ hết con bên cạnh thì ba trong bốn ca tệ nhất vẫn lệch như cũ.

## 7. Người xem lại

Một người thử một lần, 120 con. Xem từng con mất 1,25 giây, xem 20 con một màn mất 1,16 giây, trong khi mức đặt trước là nhanh gấp đôi. Giả định ban đầu 5 giây mỗi con là sai. Không lỗi nào trong 12 lỗi bị bỏ qua, nhưng 12 thì quá ít: tỉ lệ thật vẫn có thể tới 22%.

Trang xem lại vẫn được giữ, vì trước đó không có chỗ nào để người xem trả lời và lưu lại.

## 8. Cần mấy góc chụp

Một vết khuyết giả sâu 2 mm được khoét vào hàng tốt ở một góc biết trước quanh trục dài, rồi chính chương trình chấm. Chỗ khuất vẫn khuất trong ảnh tính lại. Phép đo được kiểm tra bằng một ống trụ lý tưởng: góc thấy xa nhất 87,4°, lý thuyết 88,7°.

Một góc dùng được khi còn bắt ít nhất 90% so với lúc nhìn thẳng. Đạt khi 95% mặt ngoài nằm trong góc dùng được:

| | Góc dùng được | Số góc chụp cần |
|---|---|---|
| `dowel`, vết 3 mm | 60° | 3 |
| `cable_gland`, vết 5 mm | 60° | 3 |
| `cable_gland`, vết 3 mm | 30° | **6** |

**Kết luận: ba góc**, dù theo luật đặt trước thì chưa đủ cho vết 3 mm trên `cable_gland`. Tỉ lệ bắt trung bình quanh thân đi từ 32% (một góc) lên 64%, 91% rồi 95%, nên góc thứ tư chỉ thêm 4 điểm.

58 trong 65 lỗi thật của `cable_gland` nằm gần chính diện. Số sót đã công bố vì vậy chủ yếu nói về mặt trước. Hai đầu sản phẩm cần camera riêng.

## 9. Rà soát lần cuối (2026-12-26)

Mọi giới hạn đã ghi được chia làm hai: vướng bộ ảnh hoặc phần cứng thì để lại, làm được thì làm.

### Phép chiếu chính xác hơn: bỏ

Chương trình đổi điểm 3D sang pixel bằng phép affine, lệch giữa 1,1 pixel với `dowel` và 2,6 pixel với `cable_gland`. Phép chiếu đầy đủ chỉ lệch giữa 0,02–0,03 pixel, nhưng kết quả lại không tốt hơn:

| Điều kiện | Mức | Kết quả | |
|---|---|---|---|
| `dowel`, sót | ≤ 3/104 | **4/104** | trượt |
| `cable_gland` chỉ đo hình dạng, sót | ≤ 34/87 | 28/87 | đạt |
| Có ảnh màu, sót | ≤ 2/87 | 1/87, như cũ | đạt |
| `cable_gland`, nhiều con một khung | lệch ≤ 0,02 mm | **0,024 mm** | trượt |

Con `dowel` sót thêm chỉ thấp hơn ngưỡng 0,0013 mm. Nhưng đã trượt hai trong sáu điều kiện, và với bản có ảnh màu thì không được gì, nên giữ cách cũ.

### Điểm ảnh chết: nhận

Với 0,2% điểm chết, mạng giữ oan 38/91 con tốt (điểm trắng) hoặc 91/91 (điểm đen). Chương trình giờ thay pixel nào khác hẳn mọi pixel kề, trừ nhiều nhất một, bằng trung vị của chúng: còn 3 và 4. Ảnh gốc không đổi kết luận nào. Bước này mất khoảng 1 ms mỗi khung.

### Sập trên CPU có AVX2: sửa

Khoảng một nửa số lần chạy bị sập. `std::stable_sort` xin vùng nhớ tạm không theo độ căn lề mà ma trận của Eigen cần khi có AVX. Đã sửa, chạy 20 lần không sập, và thêm một dòng kiểm tra lúc biên dịch. AVX2 chỉ nhanh hơn 2,2% nên không bật mặc định.

### Chạy thường trực: nhận

`inspect --stdin` nạp mô hình một lần rồi trả lời từng file. Trên 20 ảnh thật, câu trả lời giống hệt khi truyền cả danh sách.

## Điều chưa chứng minh được

- **Sót thật dưới 1%.** Với 87 và 104 lỗi, tỉ lệ thật có thể tới khoảng 7%.
- **Bộ `test` đã được chấm nhiều lần.** Riêng ảnh lỗi `cable_gland` đã dùng năm lần tới lúc chọn mức 5%, sau đó còn dùng để kiểm tra các bản sửa.
- **Mạng giao đi không có số của riêng nó**, vì nó đã học mọi ảnh lỗi.
- **Kiểu lỗi mới.** Lỗi trong bộ ảnh do người tạo ra và khá giống nhau.
- **Máy quét, đèn, băng chuyền thật.** Khung nhiều con là ảnh ghép, ảnh kém là do phần mềm.
