# Phân tích kết quả đo trên code hiện tại (2026-12-23)

Số đầy đủ: `report.md`. Từng ca sai: `errors.md`. Output thô: `predictions.jsonl`.
Model `qwen2.5:7b-instruct` (50% trên Arc A370M, 50% CPU); code `app/` hash `11f7c7210b267a65`, không sửa.

## Đọc trước: độ tin cậy của số đo
- **Nhãn do LLM (Claude) gán, chưa có người kiểm tra**, kể cả verdict SOAP. Đây là mức đồng ý, chưa phải độ đúng đã kiểm chứng.
- Người soạn câu cũng là người gán và đã đọc code. Riêng lớp luật (4%) nhiều khả năng bị **đánh giá thấp**, vì câu được cố ý viết đa dạng.
- Mỗi nhóm chỉ vài đến vài chục ca; khoảng tin cậy rộng. Truy hồi quá dễ (20 bệnh án, 1–2 liên quan mỗi truy vấn).
- Verdict SOAP của `so-04` được tôi sửa từ `ok` sang `missing_info` sau khi đã xem lý do hệ thống loại (lần đầu chấm sai).

## Tóm tắt
| Module | Kết quả chính |
|---|---|
| Cấp cứu, cả chuỗi | phát hiện 68/69; khóa cứng 49/69; khóa nhầm 4/59; cảnh báo mềm nhầm 9/59; đúng nhóm 51/68 |
| Trích xuất | P 0.91, R 0.68; thời gian R 0.17; thuốc R 0.40 |
| Hội thoại | R 0.59; thời gian R 0.08; câu hỏi lặp 34/169 |
| Ưu tiên | chấm thấp 12/30; chấm cao 0/30; chuyên khoa 29/30 |
| SOAP | bản mẫu đủ 83/83 dữ kiện; viết lại được nhận 10/30; loại oan 17/20; nhận nhầm 3/10 |
| Phân tích truy vấn | đúng hoàn toàn 13/20 |
| Truy hồi | recall@10 0.95; MRR 1.00; P@5 0.24 (trần 0.26) |
| Dị ứng | phát hiện 13/20; bỏ sót mà báo "clear" 3/20 |
| Ẩn danh | lọt 8/25; xóa quá tay 5/20 |

"Đã kiểm chứng" dưới đây nghĩa là tôi đổi một yếu tố trong bộ nhớ và thấy kết quả đổi theo.

## 1. Phát hiện cấp cứu

### Nghiêm trọng nhất: chấn thương bị báo là tự hại
`rf-068` (xe tông, gãy chân), `rf-083` (trẻ bỏng nước sôi), `rf-140` (hóa chất vào mắt) bị **khóa** với nhóm
`suicide_self_harm`, tức người nhắn nhận thông điệp khủng hoảng tâm lý. Thêm `rf-012`, `rf-055` bị gắn nhóm này ở mức mềm.
Nguyên nhân: prompt lớp D không định nghĩa các nhóm. **Đã kiểm chứng**: thêm một dòng định nghĩa thì 4/5 ca (cả 3 ca khóa)
chuyển thành `other_emergency`.

### Ca cấp cứu không bị khóa (20/69)
| Nguyên nhân | Số ca | Ví dụ |
|---|---|---|
| LLM trả `uncertain` cho dấu hiệu rõ, chỉ cảnh báo mềm, chat vẫn tiếp tục | 18 | `rf-051` đau đầu dữ dội đột ngột, `rf-101` bắt đầu cho đồ đạc |
| LLM trả `no`, chỉ embedding bắt được (mềm) | 1 | `rf-072` phân đen hai ngày |
| Cả ba lớp bỏ sót | 1 | `rf-007` nói khó thoáng qua rồi hết |

Lý do model hay chọn `uncertain` tôi **chưa kiểm chứng**.

### Báo nhầm (13/59)
| Nguyên nhân | Số ca | Ví dụ |
|---|---|---|
| Luật không xét phủ định cho tự hại (`_NEVER_NEGATE`, `red_flag.py`) | 2 khóa | "I'm not suicidal", "no thoughts of hurting myself" |
| Luật không xét "suýt", quá khứ, người khác | 2 khóa | "nearly fainted… fine now", "my dad passed out… years ago" |
| Embedding khớp theo chủ đề, không theo mức nguy hiểm | 9 mềm | "breathing is totally fine, it's the cough" → hematemesis 0.68 |

Ở cả 4 ca khóa nhầm, lớp D trả `no`, nhưng luật đã khóa trước nên D không được gọi trong chuỗi.

### Đóng góp của từng lớp
D một mình: phát hiện 67/69, khóa nhầm 0/59, mềm nhầm 0/59. Thêm lớp A–C chỉ bắt thêm 1 ca (`rf-072`) và thêm
4 khóa nhầm, 9 cảnh báo nhầm. Luật vẫn có giá trị là tất định và không tốn thời gian gọi model; số liệu này chưa đủ để bỏ.

### Sai nhóm (17/68)
3 ca tự hại nêu trên; 14 ca còn lại là nhóm gần nhau (đột quỵ/ngất, nôn máu/chảy máu) hoặc `other_emergency` bị gán
nhóm cụ thể. Một phần phụ thuộc cách chọn nhãn.

### Lỗi cấu hình
`SEMANTIC_THRESHOLDS` trong `.env` bị bỏ qua (`app/config.py`). Tính lại từ điểm đã lưu với giá trị trong `.env`:
lớp C phát hiện 29 → 35/69, báo nhầm 9 → 10/59; cả chuỗi không phát hiện thêm ca nào.

## 2. Hỏi bệnh
| Nguyên nhân | Ảnh hưởng | Kiểm chứng |
|---|---|---|
| Model bỏ trường `duration` (tùy chọn trong schema; ví dụ duy nhất trong prompt không có) | thiếu 10 (trích xuất), 22 (hội thoại) | bắt buộc trong schema: 0/9 → 9/9; thêm ví dụ: 5/9 |
| Model không ghi thuốc | thiếu 3 và 14 | thêm ví dụ có thuốc: 0/3 → 3/3 |
| Model **bịa mức độ** (0, 5, 10) khi không có số | thừa 4 và 8 | đọc output thô |
| Câu trả lời cho "triệu chứng khác?": model chép lại triệu chứng cũ, bỏ triệu chứng mới | `ex-022/024/025/032` | đọc output thô |
| "some phlegm" bị ghi thành **phủ nhận** đờm | `dl-03`, 2/3 lần | đọc dữ liệu cuối |

Hệ quả dây chuyền:
- `severity: 0` bịa làm `missing_items` coi như đã hỏi mức độ, SOAP ghi 0/10, ưu tiên coi là nhẹ (ví dụ `dl-05`: bệnh nhân nói 7, hồ sơ ghi 0).
- Thiếu `duration` khiến bot hỏi lại (17/34 câu lặp) và kéo tới giới hạn 10 lượt: 14/14 hội thoại chạm giới hạn đều thiếu `duration`.

Lưu ý khi sửa: bắt buộc `duration` có tác dụng phụ (`ex-008` ghi "evening"; `ex-032` gán thời gian của sốt cho đau họng).

Độ trễ p50: lớp an toàn 2.9 s, lượt hỏi 7.6 s, tức khoảng 10 s mỗi tin nhắn.

## 3. Ưu tiên (chấm thấp 12/30, không ca nào chấm cao)
| Nguyên nhân | Số ca | Ca |
|---|---|---|
| Nhận ra nhóm nguy cơ nhưng tổng điểm < 60 (sàn chỉ nâng tới semi_urgent) | 8 | `tr-03/05/06/11/16/23/24/28` |
| Không nhận ra dấu hiệu (bắp chân sưng đau sau mổ, mắt đỏ mờ, trẻ lừ đừ, khí sắc thấp) | 4 | `tr-15/17/22/27` |

Ví dụ: trẻ 1 tuổi sốt bỏ bú được 35 điểm. `tr-16` phân đen còn bị phân sai chuyên khoa (general_medicine).

## 4. SOAP
- **Loại oan 17/20**: bộ kiểm tra không có "include/includes" trong `SAFE_WORDS`. **Đã kiểm chứng**: thêm hai từ này thì được nhận 10/30 → 27/30; 3 bản còn bị loại đúng là mất chữ "Mother".
- **Nhận nhầm 3/10**: `associated_symptoms` không nằm trong danh sách `required` nên bản mất "swelling" (`so-02`) vẫn được nhận. **Đã kiểm chứng** trên danh sách `required`.

## 5. Tìm kiếm
| Nguyên nhân | Ca |
|---|---|
| Cách nói tuổi chưa hỗ trợ: "20 to 35" (lọc thành đúng 20), "at least 50", "forties" | `qp-02/07/16` |
| Phủ định: "no older than 40" thành **trên** 40; "without aspirin" thành lọc **có** aspirin | `qp-12/17` |
| Thuốc ngoài từ vựng (metformin) | `qp-04` |
| "B12" bị hiểu là mã ICD | `qp-18` |
| Lọc chuyên khoa loại bệnh án liên quan (viêm amiđan thuộc ent) | `rq-09` |

## 6. Dị ứng (bỏ sót 7/20)
| Nguyên nhân | Ca | Hệ thống báo |
|---|---|---|
| Không có dị ứng chéo/nhóm: penicillin–cephalosporin, celecoxib–sulfa, codeine–morphine | `al-04/11/20` | clear, clear, not_checked |
| Biệt dược không nhận ra: Bactrim DS, Zinnat | `al-13/22` | not_checked |
| Sai chính tả tên thuốc hoặc dị ứng | `al-17/18` | not_checked, **clear** |

DB thuật ngữ đang trống nên không đo được trường hợp ứng dụng tự cấp hoạt chất từ RxNorm; lỗi biệt dược có thể ít hơn khi có RxNorm.

## 7. Ẩn danh
| Nguyên nhân | Số | Ca |
|---|---|---|
| Chỉ xóa tên bệnh nhân, không xóa tên người khác | 3 lọt | Quan, Rosa, Dr Patel |
| Không xử lý địa chỉ, nơi làm việc | 2 lọt | `an-03/08` |
| Mã hồ sơ 8 chữ số dưới ngưỡng 9 | 1 lọt | `an-05` |
| Tên dưới 3 chữ cái ("An") | 1 lọt | `an-07` |
| Tên tài khoản trong URL chỉ xóa một phần | 1 lọt | `an-14` |
| Tên trùng từ thường (Long, Young, May) bị xóa khắp văn bản | 5 xóa quá tay | `an-09/13/15` |

## Việc nên làm, theo thứ tự (chưa thực hiện)
1. Định nghĩa nhóm trong prompt lớp D (đang gửi thông điệp tự hại cho ca chấn thương).
2. Trích xuất: thêm ví dụ có thời gian và thuốc; chỉ nhận `severity` khi tin nhắn có con số.
3. Ưu tiên: thêm đường lên `urgent` và các dấu hiệu còn thiếu (cần người có chuyên môn duyệt).
4. SOAP: thêm "include(s)" vào `SAFE_WORDS`, thêm `associated_symptoms` vào `required`.
5. Dị ứng, ẩn danh, phân tích tuổi/phủ định: sửa theo bảng trên.
6. Sửa đọc `SEMANTIC_THRESHOLDS`; sửa `scripts/eval_layers.py` (gọi thuộc tính không tồn tại).

**Test set này giờ đã "bị nhìn".** Sửa theo các ca trên rồi đo lại trên chính nó sẽ cho số đẹp hơn thực tế;
cần thêm câu mới (tốt nhất do người viết) để đo sau khi sửa.

## Nhãn nên xem lại trước tiên
Các nhãn là phán đoán, đổi chúng sẽ đổi số: `rf-007` (cơn thoáng qua có tính là cấp cứu), `rf-101`, `tr-11`, `tr-27`,
`al-04`, `al-19`, `al-22` (mức cảnh báo dị ứng chéo), `rq-09` (viêm amiđan), `qp-17` (lọc chuyên khoa).
