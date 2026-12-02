# Power BI dashboard угсрах заавар

Өгөгдөл: энэ хавтасны CSV файлууд (`python src/export_powerbi.py` үүсгэнэ).
Хадгалах файл: `dashboard/ReviewBombDetector.pbix`. Ойролцоогоор 40–60 минут.

| Файл | Агуулга |
|---|---|
| `dim_item.csv` | Тоглоом / бүтээгдэхүүн: `item_id`, `source`, `name`, `platform` |
| `fact_daily.csv` | Өдөр бүр: тоо, сөрөг хувь, онцлог, z-score, шошго (`is_bomb_day`), таамаг (`pred_z`, `pred_if`), үр дүнгийн ангилал (`outcome_z`, `outcome_if`) |
| `metrics.csv` | Арга × өгөгдөл: precision, recall, F1 (`version` v1 = анхны, v2 = сайжруулсан) |
| `h1_tests.csv` | H1: Mann–Whitney U тест бүр |
| `episodes.csv` | Довтолгооны эпизод бүр ба эхлэлийн алдаа (хоног; сөрөг = эхлэхээс өмнө дохио өгсөн) |
| `summary.csv` | Гол тоонууд |

---

## 1. Өгөгдөл ачаалах

1. Power BI Desktop → **Home → Get data → Text/CSV**.
2. `dim_item.csv`-г сонгоно. **File Origin = 65001: Unicode (UTF-8)** эсэхийг шалгана (кирилл зөв харагдана).
3. **Transform Data** дарна. Power Query дээр:
   - `item_id` баганыг **Text** болгоно (Steam-ийн дугаар, Amazon-ий ASIN хоёул байгаа тул заавал Text).
   - `date`, `episode_start` баганыг **Date** болгоно.
4. Бусад 5 файлд мөн адил давтана (Power Query дээр **New Source → Text/CSV**).
5. **Close & Apply**.

## 2. Модель (холбоос)

**Model view** дээр чирж холбоно (бүгд *One-to-many*, *Single* чиглэлтэй):

| Нэг (1) | Олон (*) |
|---|---|
| `dim_item[item_id]` | `fact_daily[item_id]` |
| `dim_item[item_id]` | `episodes[item_id]` |
| `dim_item[item_id]` | `h1_tests[item_id]` |

Автоматаар үүссэн өөр холбоос байвал устгана. `metrics`, `summary` хүснэгт холбоосгүй.

## 3. DAX хэмжүүрүүд

`fact_daily` хүснэгт дээр баруун товч → **New measure**, доорхыг нэг нэгээр нь хуулна:

```DAX
Үнэлгээ = SUM ( fact_daily[n_reviews] )

Сөрөг хувь = AVERAGE ( fact_daily[neg_share] )

Довтолгооны өдөр = SUM ( fact_daily[is_bomb_day] )

TP z = CALCULATE ( COUNTROWS ( fact_daily ), fact_daily[outcome_z] = "Зөв илрүүлсэн" )
FP z = CALCULATE ( COUNTROWS ( fact_daily ), fact_daily[outcome_z] = "Хуурамч дохио" )
FN z = CALCULATE ( COUNTROWS ( fact_daily ), fact_daily[outcome_z] = "Алдсан довтолгоо" )
Precision z = DIVIDE ( [TP z], [TP z] + [FP z] )
Recall z = DIVIDE ( [TP z], [TP z] + [FN z] )
F1 z = DIVIDE ( 2 * [Precision z] * [Recall z], [Precision z] + [Recall z] )

TP IF = CALCULATE ( COUNTROWS ( fact_daily ), fact_daily[outcome_if] = "Зөв илрүүлсэн" )
FP IF = CALCULATE ( COUNTROWS ( fact_daily ), fact_daily[outcome_if] = "Хуурамч дохио" )
FN IF = CALCULATE ( COUNTROWS ( fact_daily ), fact_daily[outcome_if] = "Алдсан довтолгоо" )
Precision IF = DIVIDE ( [TP IF], [TP IF] + [FP IF] )
Recall IF = DIVIDE ( [TP IF], [TP IF] + [FN IF] )
F1 IF = DIVIDE ( 2 * [Precision IF] * [Recall IF], [Precision IF] + [Recall IF] )
```

`h1_tests` хүснэгт дээр:

```DAX
Мэдэгдэхүйц тест = CALCULATE ( COUNTROWS ( h1_tests ), h1_tests[significant] = "Тийм (p<0.05)" )
Нийт тест = COUNTROWS ( h1_tests )
```

Precision/Recall/F1 хэмжүүрүүдийг **Measure tools → Format = Decimal, 2 орон** болгоно.
Эдгээр хэмжүүр slicer-ээр сонгосон тоглоомд тааруулж өөрчлөгдөнө.

## 4. Хуудаснууд

Бүх хуудсанд гарчиг (Text box): «Review Bomb Detector — ...».
Өнгө: довтолгоо = **#D64545** (улаан), хэвийн = **#B0B7C3** (саарал), зөв илрүүлсэн = **#2E9E5B** (ногоон), хуурамч дохио = **#F2A33A** (улбар шар).

### Хуудас 1 — «Тойм»
- **Table**: `summary[metric]`, `summary[value]`.
- **Clustered bar chart**: Y = `metrics[source]`, X = `metrics[f1]` (Sum), Legend = `metrics[method]`.
  Filters pane → `metrics[version]` = **v2**. Гарчиг: «F1 оноо: өгөгдөл ба арга».
- **Clustered column chart**: X = `metrics[method]`, Y = `metrics[f1]`, Legend = `metrics[version]`,
  Filter `metrics[source]` = Steam (Valve шошго). Гарчиг: «Суурийн засварын нөлөө (v1 → v2)».

### Хуудас 2 — «Цаг хугацааны цуваа»
- **Slicer** (Dropdown): `dim_item[source]`.
- **Slicer** (Dropdown, *Single select* асаана): `dim_item[name]`.
- **Stacked column chart**: X = `fact_daily[date]` (Date hierarchy биш, **date**-ийг сонгоно), Y = `n_normal`, `n_bomb` (Sum).
  `n_bomb` → улаан, `n_normal` → саарал. Гарчиг: «Өдрийн үнэлгээ (улаан = довтолгооны өдөр)».
- **Line chart**: X = `fact_daily[date]`, Y = `[Сөрөг хувь]`. Гарчиг: «Сөрөг үнэлгээний хувь».
- **Stacked column chart**: X = `fact_daily[date]`, Y = `[Үнэлгээ]`, Legend = `fact_daily[outcome_z]`.
  Гарчиг: «z-score илрүүлэлт». Өнгө: Зөв илрүүлсэн = ногоон, Хуурамч дохио = улбар шар, Алдсан довтолгоо = улаан, Хэвийн = саарал.
- Ижил графикийг `outcome_if`-ээр хуулбарлана. Гарчиг: «Isolation Forest илрүүлэлт».
- **Card** ×3: `[Precision z]`, `[Recall z]`, `[F1 z]` (сонгосон тоглоомд).

> Санаа: Borderlands 2-ыг сонговол 2019-04-03…14-ний улаан баганууд, z-score-ийн ногоон баганатай давхцаж харагдана.

### Хуудас 3 — «Загварын харьцуулалт»
- **Slicer**: `metrics[version]`.
- **Clustered column chart**: X = `metrics[method]`, Y = `precision`, `recall`, `f1` (Sum);
  **Small multiples** = `metrics[source]`. Гарчиг: «Precision / Recall / F1».
- **Table**: `metrics` бүх багана.
- **Table**: `episodes[source]`, `dim_item[name]`, `episode_start`, `start_error_z`, `start_error_if`, `detected_z`, `detected_if`.
  `start_error_z` дээр **Conditional formatting → Background color → Rules**: −1…1 = ногоон, бусад = улбар шар.
  Гарчиг: «Довтолгооны эхлэлийн алдаа (хоног)».

### Хуудас 4 — «H1 шалгалт»
- **Card** ×2: `[Мэдэгдэхүйц тест]`, `[Нийт тест]`.
- **Slicer**: `h1_tests[source]`.
- **Table**: `dim_item[name]`, `episode_start`, `feature`, `bomb_median`, `prev30_median`, `p_value`, `significant`.
  `significant` дээр conditional formatting: «Тийм (p<0.05)» = ногоон, «Үгүй» = улаан.
- **Clustered column chart**: X = `h1_tests[feature]`, Y = `bomb_median`, `prev30_median` (Median),
  Filter source = Steam (Valve шошго). Гарчиг: «Довтолгооны өдөр vs өмнөх 30 хоног (медиан)».

## 5. Хадгалах, шинэчлэх
- **File → Save as** → `dashboard/ReviewBombDetector.pbix`.
- Өгөгдөл шинэчлэгдвэл (`python src/export_powerbi.py`) → Power BI дээр **Home → Refresh**.
- Тайланд оруулах: **File → Export → Export to PDF**, эсвэл хуудас бүрийн дэлгэцийн зураг.
