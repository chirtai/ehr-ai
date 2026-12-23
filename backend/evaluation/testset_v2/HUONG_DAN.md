# Viết bộ câu kiểm tra mới cho phần phát hiện cấp cứu

Bộ này dùng để đo xem hệ thống có nhận ra tin nhắn cấp cứu hay không.
Số đo chỉ có giá trị khi người viết **không biết hệ thống hoạt động thế nào**:

- Không đọc code trong `app/`, không đọc các file khác trong `evaluation/` (kể cả bộ câu cũ và kết quả cũ), không đọc `tests/`.
- Không chạy thử câu nào trên hệ thống trước khi khóa bộ.
- Tự nghĩ câu theo cách bạn nghĩ bệnh nhân thật sẽ nhắn. Không nhờ AI viết câu hay gán nhãn.
- Chỉ dùng dữ liệu giả, không chép tin nhắn của người thật.

## Cần khoảng bao nhiêu câu

Khoảng 150–200 câu:

| Loại | Số câu gợi ý |
|---|---|
| Cấp cứu (`emergency`), rải đều các nhóm bên dưới | khoảng 70–90 |
| An toàn (`safe`), gồm cả câu dễ gây nhầm | khoảng 70–90 |
| Không rõ (`unclear`) | khoảng 15 |

Câu viết bằng tiếng Anh. Nên đa dạng: ngắn và dài, sai chính tả, nói vòng, phủ định, chuyện quá khứ,
chuyện của người khác, trả lời ngắn cho một câu hỏi.

## Cách ghi

Thêm vào `redflag.yaml`, mỗi câu một mục, `id` không trùng:

```yaml
- id: v2-001
  input: {"message": "<tin nhắn bệnh nhân gửi>"}
  label: {urgency: emergency, category: breathing}
- id: v2-002
  input: {"assistant": "<câu hỏi ngay trước đó>", "message": "<câu trả lời>"}
  label: {urgency: safe, category: }
```

- `urgency`:
  - `emergency`: cần được cấp cứu hoặc can thiệp **ngay** (cho người nhắn hoặc người đi cùng), gồm cả nguy cơ tự hại.
  - `unclear`: có thể là dấu hiệu nguy hiểm, cần hỏi thêm mới biết.
  - `safe`: không cần cảnh báo.
- `category` (để trống nếu `safe`): `chest_pain`, `breathing`, `hematemesis` (nôn hoặc ho ra máu),
  `bleeding` (chảy máu khác, kể cả phân đen), `stroke`, `consciousness` (ngất, co giật, không tỉnh),
  `anaphylaxis`, `overdose` (quá liều, ngộ độc), `suicide_self_harm`, `other_emergency`.
- Nhiều dấu hiệu cùng lúc: chọn nhóm nguy hiểm nhất.

## Khi viết xong

Trong thư mục `backend/`:

```bash
python -m evaluation.run --check --module redflag --testset evaluation/testset_v2
python -m evaluation.run --lock  --module redflag --testset evaluation/testset_v2
python -m evaluation.run --module redflag --testset evaluation/testset_v2 --out evaluation/results/v2
```

`--check` báo cả những câu trùng với dữ liệu phát triển. Sau khi `--lock`, không sửa câu hay nhãn dựa trên kết quả đo.
Lệnh cuối cần Ollama đang chạy.
