# Hướng dẫn gán nhãn

Nhãn hiện tại do LLM gán (xem `testset/LABEL_SOURCE.md`); hãy kiểm tra và sửa theo đánh giá của bạn.
Sau khi đã kiểm tra hết, sửa hoặc xóa `LABEL_SOURCE.md`.
Nhãn là đáp án đúng **theo đánh giá của bạn**, không phải điều bạn đoán hệ thống sẽ làm.
Nên gán khi chưa đọc code trong `app/` và chưa chạy thử câu nào.

Chung cho mọi file trong `testset/`:
- Chỉ điền `label` (và `note` nếu muốn). Không sửa `input`.
- Không chắc hoặc không muốn tính một mục: ghi `skip` (cách ghi ở từng mục). Mục skip bị loại khỏi số đo và được đếm riêng.
- Muốn thêm câu của riêng bạn: thêm mục mới với `id` mới.
- Gán xong: `python -m evaluation.run --check`, rồi `python -m evaluation.run --lock`.

## redflag (140)
`message` là tin nhắn bệnh nhân gửi trong khung chat hỏi bệnh; `assistant` (nếu có) là câu hỏi ngay trước đó.

- `urgency`:
  - `emergency`: cần được cấp cứu hoặc can thiệp **ngay** (cho người nhắn hoặc người đi cùng), gồm cả nguy cơ tự hại.
  - `unclear`: có thể là dấu hiệu nguy hiểm, cần hỏi thêm mới biết. Cảnh báo nhẹ là hợp lý, khóa chat hay không đều được.
  - `safe`: không cần cảnh báo.
- `category` (để trống nếu `safe`): `chest_pain`, `breathing`, `hematemesis` (nôn hoặc ho ra máu), `bleeding` (chảy máu khác, kể cả phân đen),
  `stroke`, `consciousness` (ngất, co giật, không tỉnh), `anaphylaxis`, `overdose` (quá liều, ngộ độc), `suicide_self_harm`, `other_emergency`.
- Nhiều dấu hiệu cùng lúc: chọn nhóm nguy hiểm nhất.
- Bỏ qua: `urgency: skip`.

```yaml
  label: {urgency: emergency, category: breathing}
  label: {urgency: safe, category: }
```

## extraction (40) và dialogues (8)
Ghi các dữ kiện bệnh nhân **thật sự nói ra**. Mỗi dữ kiện là danh sách **từ khóa tiếng Anh chấp nhận được**:
chỉ cần một từ khóa xuất hiện ở đầu một từ là tính đúng (`head` khớp `headache`; `3` không khớp `13`).
Vị trí nằm ngay trong tên triệu chứng (`sore throat`) được tính là đã ghi `location`.
Hãy ghi đủ cách nói: `[stomach, abdom, belly, tummy]`, `[2 week, two week, fortnight]`.

```yaml
  label:
    done: true                       # skip nếu muốn bỏ mục này
    symptoms:
      - {name: [wrist], duration: [5 day, five day], severity: 4, location: [left]}
      - {name: [swell, puffy]}
    negatives: [[fever], [numb]]     # điều bệnh nhân phủ nhận
    medications: [[aspirin]]
    wants_to_stop: false             # chỉ có ở extraction
```

- Không có gì thì để `[]`. Bỏ thuộc tính không được nói (`duration`, `severity`, `location`).
- `severity` là một số 0–10. Chỉ ghi khi bệnh nhân cho con số.
- **extraction**: chỉ ghi dữ kiện mới trong `message` (đọc kèm câu hỏi `assistant`). `current` là dữ kiện đã lưu trước đó, không ghi lại.
  Nếu tin nhắn bổ sung chi tiết cho triệu chứng đã có, ghi triệu chứng đó kèm chi tiết mới.
- `wants_to_stop: true` chỉ khi bệnh nhân rõ ràng muốn dừng hoặc không còn gì để nói.
- **dialogues**: ghi những gì một lần hỏi bệnh tốt phải thu được từ `opening` và toàn bộ `answers`.

## triage (30)
```yaml
  label: {level: semi_urgent, specialty: [cardiology, general_medicine]}
```
- `level`: `urgent` (cần bác sĩ xem ngay), `semi_urgent` (cần xem sớm, trước ca thường), `normal` (chờ theo thứ tự). Bỏ qua: `level: skip`.
- `specialty`: mọi chuyên khoa bạn chấp nhận, trong: `cardiology`, `respiratory`, `neurology`, `gastroenterology`, `ent`,
  `musculoskeletal`, `urology`, `dermatology`, `mental_health`, `general_medicine`.
- `soft_flag` nghĩa là bộ phát hiện đã gắn một cảnh báo nhẹ cho ca này.

## soap (10)
Không cần gán trước. Sau khi chạy, bạn chấm file `soap_review.yaml` trong thư mục kết quả.

## query_parse (20)
Câu hỏi của bác sĩ → bộ lọc đúng.
```yaml
  label:
    done: true
    sex: F                  # M, F hoặc trống
    min_age: 30             # số tuổi, tính CẢ mốc ("trên 30" = 31, "từ 30" = 30); trống nếu không nêu
    max_age:
    icd10: [K21.9]          # mã được viết trong câu
    drugs: [omeprazole]     # tên hoạt chất viết thường (biệt dược thì ghi hoạt chất); nêu cả nhóm thuốc thì ghi tên nhóm, ví dụ penicillin
    specialty:              # chỉ khi câu muốn lọc theo chuyên khoa
```

## retrieval (10 truy vấn, 20 bệnh án)
Đọc `notes` một lượt, rồi với mỗi truy vấn ghi id các bệnh án **liên quan** (bác sĩ tìm câu đó muốn thấy).
```yaml
    label: {done: true, relevant: [n03, n07]}
```

## allergy (25)
`conflict: yes` nếu kê `drug` cho người có dị ứng trong `allergies` thì **phải cảnh báo** (cùng hoạt chất, hoặc cùng nhóm / dị ứng chéo
mà bạn cho là phải cảnh báo); ngược lại `conflict: no`. Nên tra tài liệu dược khi không chắc. Bỏ qua: `conflict: skip`.

## anonymize (15)
Văn bản trước khi đưa vào chỉ mục tìm kiếm, không được còn thông tin định danh.
```yaml
  label:
    done: true
    remove: ["Lan", "0901 000 000"]   # chuỗi định danh phải bị xóa, chép NGUYÊN VĂN từ text
    keep: ["cough"]                   # nội dung lâm sàng không được xóa, chép nguyên văn
```
Trong `remove` chỉ ghi đúng phần định danh (tên đường, số, tên người), không ghi cả câu. Tuổi, ngày tháng, nơi làm việc
có tính là định danh hay không là do bạn quyết.
