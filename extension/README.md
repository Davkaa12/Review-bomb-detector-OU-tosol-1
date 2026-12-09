# Review Bomb Detector — Chrome extension

Steam дэлгүүрийн тоглоомын хуудсыг (`store.steampowered.com/app/<appid>`) нээхэд үнийн хэсгийн дээр самбар гарч,
сүүлийн 30 / 60 / 90 хоногт review bomb болсон эсэх, довтолгооны өдрүүд, тэдгээрийг хассан эерэг үнэлгээний хувийг харуулна.

## Суулгах (хөгжүүлэгчийн горим)
1. Chrome-д `chrome://extensions` нээнэ.
2. Баруун дээд буланд **Developer mode**-ыг асаана.
3. **Load unpacked** → энэ `extension/` хавтсыг сонгоно.
4. Дурын Steam тоглоомын хуудас нээнэ (жишээ нь https://store.steampowered.com/app/553850/).

Хугацааг extension-ий дүрс дээр дарж сонгоно. Эхний шалгалтад ~25 секунд (67 хүсэлт) орно; дараа нь кэшээс шууд гарна.

## Хэрхэн ажилладаг вэ
| Файл | Үүрэг |
|---|---|
| `background.js` | `IUserReviewsService/GetAppReviews`-ийн `query_summary`-аас өдөр бүрийн нийт ба сөрөг үнэлгээг татна (`src/fetch_daily_counts.py`-тай ижил), `chrome.storage`-д кэшлэнэ |
| `detector.js` | `src/detector.py`-ийн тэсвэртэй z (өмнөх 7 хоногийг алгасаж 30 хоногийн медиан/MAD) ба Random Forest-ийн JS хувилбар |
| `model.js` | `python src/export_extension_model.py`-оор үүсгэсэн RF (base: `log_n`, `neg_share`, `z_n_reviews`, `z_neg_share`; 100 мод) |
| `content.js`, `content.css` | Steam хуудсанд самбар, график |
| `popup.html`, `popup.js` | Хугацаа сонгох, кэш цэвэрлэх |

Загвар: судалгааны Random Forest-ийг 500-аас 100 мод болгосон (файлын хэмжээ 302 KB). Leave-one-game-out үнэлгээ:
precision 0.75, recall 0.59, **F1 0.66** (500 модтой 0.67).

## Шалгах
```
python src/export_extension_model.py   # загварыг дахин экспортлох + шалгах жишээ
node extension/test/parity.mjs         # JS ба Python-ы RF магадлал, z утга ижил эсэх
node extension/test/live.mjs 553850    # Chrome-гүйгээр бодит Steam API дээр турших
```

## Хязгаарлалт
* Загвар Valve-ийн «off-topic» тэмдэглэгээнд суралцсан. Сөрөг хувь удаан хугацаанд өндөр байвал (жишээ нь шинэчлэлтэд
  дургүйцсэн жинхэнэ шүүмжлэл) z-score дүрэм илрүүлэхгүй ч RF «довтолгоо» гэж үзэж болно. Самбар хоёуланг нь харуулна.
* Өдрийг UTC-ээр тоолно; өнөөдрийн (дуусаагүй) өдрийг оруулахгүй.
* Steam-ийн түлхүүргүй API-д хүсэлтийн хязгаар бий: 429 ирвэл хүлээж дахин оролдоно.
