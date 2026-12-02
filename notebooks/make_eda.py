"""notebooks/01_eda.ipynb-г үүсгэж ажиллуулна (графикууд reports/figures/-д хадгалагдана).

Ажиллуулах: python notebooks/make_eda.py
"""
from pathlib import Path

import nbformat as nbf
from nbconvert.preprocessors import ExecutePreprocessor

HERE = Path(__file__).resolve().parent
nb = nbf.v4.new_notebook()
md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell

nb.cells = [
    md("# 01 — Өгөгдлийн судалгаа (EDA)\n\n"
       "Steam-ийн Valve тэмдэглэсэн 5 довтолгооны эпизод (4 тоглоом), тус бүр ±60 хоног. "
       "Шошго: `is_bomb_day` = тухайн өдрийн off-topic хувь ≥ 50%."),
    code("""import pandas as pd, numpy as np, matplotlib.pyplot as plt, seaborn as sns
from pathlib import Path
ROOT = Path.cwd().parent
FIG = ROOT / 'reports' / 'figures'; FIG.mkdir(parents=True, exist_ok=True)
NAMES = {49520: 'Borderlands 2', 261640: 'Borderlands: TPS', 214950: 'Total War: ROME II', 1091500: 'Cyberpunk 2077'}
rev = pd.read_parquet(ROOT / 'data/processed/steam_clean.parquet')
d = pd.read_parquet(ROOT / 'data/processed/daily_features.parquet')
d['game'] = d['appid'].map(NAMES); rev['game'] = rev['appid'].map(NAMES)
rev = rev.merge(d[['appid', 'date', 'is_bomb_day']], on=['appid', 'date'], how='left')
sns.set_theme(style='whitegrid')
print(f'{len(rev):,} үнэлгээ, {len(d):,} тоглоом×өдөр, довтолгооны өдөр {int(d.is_bomb_day.sum())}')"""),
    md("## 1. Өгөгдлийн хураангуй ба чанар"),
    code("""summary = rev.groupby('game').agg(reviews=('recommendationid', 'size'),
    first=('date', 'min'), last=('date', 'max'), neg_share=('voted_up', lambda s: 1 - s.mean()),
    offtopic=('is_offtopic', 'sum'))
summary['bomb_days'] = d.groupby('game')['is_bomb_day'].sum()
summary"""),
    code("""rev[['review', 'playtime_at_review', 'author_num_reviews', 'language', 'voted_up']].isna().mean().rename('дутуу утгын хувь').to_frame().T"""),
    md("## 2. Өдрийн үнэлгээний тоо ба сөрөг хувь (довтолгооны өдрийг улаанаар)"),
    code("""fig, axes = plt.subplots(len(NAMES), 2, figsize=(14, 3 * len(NAMES)))
for i, (appid, name) in enumerate(NAMES.items()):
    x = d[d.appid == appid].set_index('date').asfreq('D').reset_index()  # татаагүй хугацаа = тасархай
    for j, col in enumerate(['n_reviews', 'neg_share']):
        ax = axes[i, j]
        ax.plot(x['date'], x[col], lw=1)
        for day in x.loc[x.is_bomb_day == 1, 'date']:
            ax.axvspan(day, day + pd.Timedelta(days=1), color='red', alpha=.15, lw=0)
        ax.set_title(f'{name}: {col}'); ax.tick_params(axis='x', rotation=30)
plt.tight_layout(); plt.savefig(FIG / 'timeseries.png', dpi=120); plt.show()"""),
    md("## 3. Довтолгооны ба хэвийн өдрийн онцлогийн харьцуулалт"),
    code("""feats = ['log_n', 'neg_share', 'playtime_med_h', 'len_med', 'new_reviewer_share', 'text_sim', 'short_play_share', 'english_share']
fig, axes = plt.subplots(2, 4, figsize=(16, 7))
for ax, f in zip(axes.flat, feats):
    sns.boxplot(data=d, x='is_bomb_day', y=f, ax=ax, showfliers=False)
    ax.set_xticks([0, 1], ['хэвийн', 'довтолгоо']); ax.set_xlabel('')
plt.tight_layout(); plt.savefig(FIG / 'features_box.png', dpi=120); plt.show()
d.groupby('is_bomb_day')[feats].median().T.rename(columns={0: 'хэвийн', 1: 'довтолгоо'}).round(3)"""),
    md("## 4. Үнэлгээ бүрийн түвшин: текстийн урт ба тоглосон хугацаа"),
    code("""fig, axes = plt.subplots(1, 2, figsize=(14, 4))
r = rev.dropna(subset=['is_bomb_day'])
r = r.assign(grp=r.is_bomb_day.map({0: 'хэвийн', 1: 'довтолгоо'}), play_h=r.playtime_at_review / 60)
sns.histplot(data=r, x=np.log10(r.review_len + 1), hue='grp', stat='density', common_norm=False, bins=40, ax=axes[0])
axes[0].set_xlabel('log10(текстийн урт + 1)')
sns.histplot(data=r, x=np.log10(r.play_h + 0.1), hue='grp', stat='density', common_norm=False, bins=40, ax=axes[1])
axes[1].set_xlabel('log10(тоглосон цаг + 0.1)')
plt.tight_layout(); plt.savefig(FIG / 'review_level_dist.png', dpi=120); plt.show()"""),
    md("## 5. Онцлогуудын хамаарал"),
    code("""corr = d[feats + ['z_n_reviews', 'z_neg_share', 'is_bomb_day']].corr(method='spearman')
plt.figure(figsize=(9, 7)); sns.heatmap(corr, annot=True, fmt='.2f', cmap='vlag', center=0)
plt.tight_layout(); plt.savefig(FIG / 'corr.png', dpi=120); plt.show()"""),
    md("## 6. Дүгнэлт\n\n"
       "- Довтолгооны өдрүүдэд үнэлгээний тоо (медиан ~2 дахин) ба сөрөг хувь (0.16 → 0.50) огцом өсдөг — "
       "H1-ийн чиглэлтэй нийцэж байна; статистик шалгалтыг 13-р долоо хоногт хийнэ.\n"
       "- Тоглосон хугацаа ба текстийн урт довтолгооны өдөр **илүү өндөр**, шинэ шүүмжлэгчийн хувь бага, "
       "текстийн ижил төстэй байдал бараг ялгаагүй байна. Энэ нь H2-ийн «бага тоглосон, богино текст» таамаглалын эсрэг: "
       "Steam-ийн off-topic довтолгоо (Epic Store, контент өөрчлөлт)-ыг тоглоомыг удаан тоглосон хэрэглэгчид хийсэн байх магадлалтай. "
       "H2-ийг загварын түвшинд (ΔF1) шалгана.\n"
       "- Хямдрал, шинэчлэлтийн үеийн тооны өсөлт (жишээ нь Cyberpunk 2022-02-15) нь сөрөг хувь өсөөгүй тул "
       "зөвхөн тоонд суурилсан илрүүлэгч хуурамч дохио өгөх эрсдэлтэй — сөрөг хувийг хослуулах шаардлагатай."),
]

ExecutePreprocessor(timeout=1200, kernel_name="python3").preprocess(nb, {"metadata": {"path": str(HERE)}})
nbf.write(nb, HERE / "01_eda.ipynb")
print("saved", HERE / "01_eda.ipynb")
