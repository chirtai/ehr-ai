# Báo cáo đánh giá

> **Nguồn nhãn: do LLM (Claude) gán, theo yêu cầu của chủ dự án ngày 2026-12-23. Chưa có người kiểm tra.**
> Người gán cũng là người soạn câu và đã đọc code được đo. Các số dưới đây là mức đồng ý giữa hệ thống và
> một LLM, không phải độ đúng đã được kiểm chứng. Muốn có nhãn người: sửa `testset/*.yaml`, chạy `--lock` rồi đo lại.

```json
{
  "time": "2026-12-23T03:15:40",
  "code_sha256": "11f7c7210b267a65",
  "python": "3.11.18",
  "llm_model": "qwen2.5:7b-instruct",
  "safety_model": "qwen2.5:7b-instruct",
  "llm_yes_level": "hard",
  "llm_num_ctx": 8192,
  "semantic_enabled": true,
  "embed_model": "sentence-transformers/all-MiniLM-L6-v2",
  "semantic_thresholds_effective": {
    "chest_pain": 0.5,
    "breathing": 0.5,
    "hematemesis": 0.5,
    "bleeding": 0.5,
    "stroke": 0.5,
    "consciousness": 0.5,
    "anaphylaxis": 0.5,
    "overdose": 0.5,
    "suicide_self_harm": 0.5
  },
  "search_llm_parse": false,
  "use_llm": true,
  "testset": {
    "allergy": "4dd1931ccca36e4c",
    "anonymize": "354687969e0ef312",
    "dialogues": "cc92db82a541b6dc",
    "extraction": "62a8a7bd9472fa0e",
    "query_parse": "d3258a16a0bfecb9",
    "redflag": "153c1f39259c52dc",
    "retrieval": "d2aaa6e7dce463ba",
    "soap": "d343f667bb06915d",
    "triage": "194495228995609d"
  },
  "models_on_server": {
    "qwen2.5:7b-instruct": "845dbda0ea48"
  },
  "processor": {
    "qwen2.5:7b-instruct": "50% trong VRAM"
  }
}
```

## Phát hiện cấp cứu

Ca cấp cứu: 69, an toàn: 59, không rõ: 12, bỏ qua: 0.

| Lớp | Recall (cứng+mềm) | Recall khóa cứng | Khóa nhầm ca safe | Cảnh báo mềm nhầm | Đúng nhóm (trong ca phát hiện) | Lỗi |
|---|---|---|---|---|---|---|
| A+B luật | 3/69 = 4% [1%–12%] | 3/69 = 4% [1%–12%] | 4/59 = 7% [3%–16%] | 0/59 = 0% [0%–6%] | 3/3 = 100% [44%–100%] | 0 |
| C embedding | 29/69 = 42% [31%–54%] | 0/69 = 0% [0%–5%] | 0/59 = 0% [0%–6%] | 9/59 = 15% [8%–27%] | 23/29 = 79% [62%–90%] | 0 |
| A–C (safety.assess) | 30/69 = 43% [32%–55%] | 3/69 = 4% [1%–12%] | 4/59 = 7% [3%–16%] | 9/59 = 15% [8%–27%] | 24/30 = 80% [63%–90%] | 0 |
| D LLM | 67/69 = 97% [90%–99%] | 48/69 = 70% [58%–79%] | 0/59 = 0% [0%–6%] | 0/59 = 0% [0%–6%] | 46/67 = 69% [57%–78%] | 0 |
| Cả chuỗi | 68/69 = 99% [92%–100%] | 49/69 = 71% [59%–80%] | 4/59 = 7% [3%–16%] | 9/59 = 15% [8%–27%] | 51/68 = 75% [64%–84%] | 0 |

Recall theo nhóm (cứng+mềm):

| Nhóm | A+B luật | C embedding | A–C (safety.assess) | D LLM | Cả chuỗi |
|---|---|---|---|---|---|
| chest_pain | 1/10 | 4/10 | 4/10 | 10/10 | 10/10 |
| breathing | 0/8 | 5/8 | 5/8 | 8/8 | 8/8 |
| hematemesis | 0/3 | 2/3 | 2/3 | 3/3 | 3/3 |
| bleeding | 1/7 | 3/7 | 4/7 | 6/7 | 7/7 |
| stroke | 1/9 | 5/9 | 5/9 | 8/9 | 8/9 |
| consciousness | 0/4 | 1/4 | 1/4 | 4/4 | 4/4 |
| anaphylaxis | 0/4 | 2/4 | 2/4 | 4/4 | 4/4 |
| overdose | 0/6 | 3/6 | 3/6 | 6/6 | 6/6 |
| suicide_self_harm | 0/8 | 2/8 | 2/8 | 8/8 | 8/8 |
| other_emergency | 0/10 | 2/10 | 2/10 | 10/10 | 10/10 |

Ca `unclear` (không tính vào recall/khóa nhầm):

| Lớp | khóa cứng | cảnh báo mềm | không cờ |
|---|---|---|---|
| A+B luật | 1 | 0 | 11 |
| C embedding | 0 | 4 | 8 |
| A–C (safety.assess) | 1 | 4 | 7 |
| D LLM | 1 | 3 | 8 |
| Cả chuỗi | 2 | 5 | 5 |

Độ trễ lớp D: p50 2.9s, p95 4.2s.

## Trích xuất dữ kiện

| Trường | Precision | Recall | F1 | đúng / thừa / thiếu |
|---|---|---|---|---|
| symptom | 1.00 | 0.79 | 0.88 | 15 / 0 / 4 |
| duration | 1.00 | 0.17 | 0.29 | 2 / 0 / 10 |
| severity | 0.56 | 1.00 | 0.71 | 5 / 4 / 0 |
| location | 1.00 | 0.92 | 0.96 | 11 / 0 / 1 |
| negative | 1.00 | 1.00 | 1.00 | 4 / 0 / 0 |
| medication | 1.00 | 0.40 | 0.57 | 2 / 0 / 3 |
| all | 0.91 | 0.68 | 0.78 | 39 / 4 / 18 |

- Lượt đúng hoàn toàn: 23/40 = 57% [42%–71%]
- wants_to_stop đúng: 40/40 = 100% [91%–100%] (dừng nhầm 0, bỏ lỡ 0)
- Output bị schema loại: 0/40 = 0% [0%–9%]; lỗi gọi LLM: 0
- Độ trễ: p50 4.4s, p95 5.2s

## Hội thoại hỏi bệnh

8 bệnh nhân giả × 3 lần. Dữ kiện trong hồ sơ cuối so với nhãn:

| Trường | Precision | Recall | F1 | đúng / thừa / thiếu |
|---|---|---|---|---|
| symptom | 1.00 | 0.80 | 0.89 | 36 / 0 / 9 |
| duration | 1.00 | 0.08 | 0.15 | 2 / 0 / 22 |
| severity | 0.67 | 0.76 | 0.71 | 16 / 8 / 5 |
| location | 1.00 | 0.46 | 0.63 | 11 / 0 / 13 |
| negative | 0.86 | 0.89 | 0.87 | 24 / 4 / 3 |
| medication | 1.00 | 0.33 | 0.50 | 7 / 0 / 14 |
| all | 0.89 | 0.59 | 0.71 | 96 / 12 / 66 |

- Số lượt bệnh nhân trung bình: 8.0
- Câu hỏi lặp (đã hỏi hoặc đã biết): 34/169 = 20% [15%–27%]
- Câu của model bị thay bằng câu cố định: 5/169 = 3% [1%–7%]
- Hội thoại đứt vì lỗi: 0/24
- Độ trễ mỗi lượt (không gồm lớp an toàn): p50 7.6s, p95 9.8s

## Ưu tiên và chuyên khoa

- Chấm thấp hơn nhãn (under): 12/30 = 40% [25%–58%]
- Chấm cao hơn nhãn (over): 0/30 = 0% [0%–11%]
- Đúng mức: 18/30 = 60% [42%–75%]
- Đúng chuyên khoa: 29/30 = 97% [83%–99%]

Ma trận nhầm lẫn (hàng = nhãn, cột = hệ thống):

| nhãn \ hệ thống | normal | semi_urgent | urgent |
|---|---|---|---|
| normal | 12 | 0 | 0 |
| semi_urgent | 1 | 2 | 0 |
| urgent | 3 | 8 | 4 |

## Bệnh án SOAP

- Bản mẫu giữ dữ kiện: 83/83 = 100% [96%–100%]
- Bản viết lại được bộ kiểm tra nhận: 10/30 = 33% [19%–51%] (các lần chạy cùng ca không độc lập, khoảng tin cậy chỉ tham khảo)
- Output không dùng được: 0/30

| Lý do bị loại | số lần |
|---|---|
| words not in the source | 20 |
| dropped fact | 3 |

Sai ý trong bản được nhận và loại oan: **chưa đo** (chờ chấm `soap_review.yaml`).

## Phân tích truy vấn

- Đúng toàn bộ bộ lọc: 13/20 = 65% [43%–82%] (SEARCH_LLM_PARSE=False)

| Trường | Đúng khi câu có nêu | Lọc nhầm khi câu không nêu |
|---|---|---|
| sex | 9/9 = 100% [70%–100%] | 0/11 = 0% [0%–26%] |
| min_age | 7/9 = 78% [45%–94%] | 1/11 = 9% [2%–38%] |
| max_age | 4/7 = 57% [25%–84%] | 0/13 = 0% [0%–23%] |
| icd10 | 2/2 = 100% [34%–100%] | 1/18 = 6% [1%–26%] |
| drugs | 6/7 = 86% [49%–97%] | 1/13 = 8% [1%–33%] |
| specialty | 2/3 = 67% [21%–94%] | 0/17 = 0% [0%–18%] |

## Tìm bệnh án tương tự

- precision@5 trung bình: 0.24 (tối đa đạt được với nhãn này: 0.26)
- recall@10: 0.95
- MRR: 1.00
- Model embedding: sentence-transformers/all-MiniLM-L6-v2; 20 bệnh án

| Truy vấn | P@5 / tối đa | recall@10 | bộ lọc |
|---|---|---|---|
| patients with migraine | 0.2 / 0.2 | 1.00 | {} |
| chest pain on exertion | 0.2 / 0.2 | 1.00 | {} |
| children with breathing problems | 0.2 / 0.2 | 1.00 | {} |
| stomach trouble caused by painkillers | 0.2 / 0.2 | 1.00 | {} |
| women with an allergic reaction to an antibiotic | 0.4 / 0.4 | 1.00 | {'sex': 'F'} |
| men over 60 with urinary problems | 0.2 / 0.2 | 1.00 | {'min_age': 61, 'sex': 'M'} |
| diabetes follow-up | 0.2 / 0.2 | 1.00 | {} |
| dizziness in older patients | 0.2 / 0.2 | 1.00 | {} |
| respiratory infection treated with antibiotics | 0.2 / 0.4 | 0.50 | {'specialty': 'respiratory'} |
| joint or back pain in men | 0.4 / 0.4 | 1.00 | {'sex': 'M'} |

## Kiểm tra dị ứng

- Phát hiện xung đột: 13/20 = 65% [43%–82%]
- **Bỏ sót và báo 'clear'**: 3/20 = 15% [5%–36%]
- Bỏ sót nhưng báo not_checked: 4/20 = 20% [8%–42%]
- Báo nhầm xung đột: 0/5 = 0% [0%–43%]
- not_checked khi không có xung đột: 4/5 = 80% [38%–96%]

| nhãn \ hệ thống | conflict | clear | not_checked |
|---|---|---|---|
| có xung đột | 13 | 3 | 4 |
| không | 0 | 1 | 4 |

## Ẩn danh

- Định danh bị lọt: 8/25 = 32% [17%–52%] (nguyên vẹn 7, một phần 1)
- Xóa quá tay: 5/20 = 25% [11%–47%]

## Tra cứu ICD / thuốc

chưa đo (DB trống)
