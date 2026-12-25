# Zippto Night Owl: are late-night orders making or losing money?

**Answer:** losing. Night orders make −₹21.52 each against +₹97.17 for day orders. Free delivery lifted night orders 14.9% on average, but the lift faded to zero by week 8.

- Report (with CFO memo): [report.pdf](report.pdf)
- One-page CFO memo: [cfo_memo.pdf](cfo_memo.pdf)
- Live dashboard: https://zippto-night-owl-qpfotxjjft4jcfp7ujczuo.streamlit.app/
- Answer table with queries: [answers.md](answers.md)

## Run it
1. Download the Zippto dataset and put its files next to these scripts.
2. `pip install pandas numpy scipy statsmodels matplotlib streamlit`
3. `python run_sql.py` (cleaning and the 12 questions, SQLite)
4. `python analysis.py` (experiment, forecast, charts, dashboard data)
5. `streamlit run streamlit_app.py`
