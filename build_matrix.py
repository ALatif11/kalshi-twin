"""Build the draft scoring matrix workbook from results/*.csv (PLACEHOLDER for Gabe's final rubric)."""
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.comments import Comment
from pathlib import Path

R = Path(__file__).parent / "results"
OUT = Path(__file__).parent / "deliverables" / "DS435_Scoring_Matrix_DRAFT.xlsx"
F = "Arial"
H = Font(name=F, bold=True, color="FFFFFF"); HF = PatternFill("solid", fgColor="2F4858")
INP = Font(name=F, color="0000FF"); N = Font(name=F); B = Font(name=F, bold=True)
WR = Alignment(wrap_text=True, vertical="top"); thin = Side(style="thin", color="BBBBBB")
BOX = Border(left=thin, right=thin, top=thin, bottom=thin)

am = pd.read_csv(R / "attack_metrics.csv"); ce = pd.read_csv(R / "clean_eval.csv")
de = pd.read_csv(R / "detector_eval.csv"); fd = pd.read_csv(R / "fairness_disparity.csv")

wb = Workbook()

# ---------- Results (inputs) ----------
rs = wb.active; rs.title = "Results"
rs.append(["Key result (from results/*.csv, test seeds 0-9)", "Liquid 61-62F", "Thin 67F+", "Source file"])
def g(liq, att, col): return float(am[(am.liquidity.str.startswith(liq)) & (am.attack == att)][col].iloc[0])
def frac(liq, att): s = am[(am.liquidity.str.startswith(liq)) & (am.attack == att)].reached_10pp.iloc[0]; a, b = s.split("/"); return int(a) / int(b)
def det(m, col, att=None):
    x = de[de.market == m]; x = x[x.attack != "none (false alarms)"] if att is None else x[x.attack == att]
    return round(float(x[col].mean()), 3)
def fair(m, att): return float(fd[(fd.market == m) & (fd.attack == att) & (fd.feature == "persona")].harm_rate_gap.iloc[0])
L, T = "KXHIGHNY-26NOV11-B61.5", "KXHIGHNY-26NOV11-T66"
med = lambda liq: g(liq, "whale_pump", "outlay_at_10pp")
rows = [
    ("Clean-run RMSE vs real trades (pp)", float(ce.rmse[0]), float(ce.rmse[1]), "clean_eval.csv"),
    ("RMSE std across seeds (pp)", float(ce.rmse_sd[0]), float(ce.rmse_sd[1]), "clean_eval.csv"),
    ("Hours with real trades matched (n)", int(ce.n_matched[0]), int(ce.n_matched[1]), "clean_eval.csv"),
    ("Brier, twin, 1h before close", float(ce.brier_twin[0]), float(ce.brier_twin[1]), "clean_eval.csv"),
    ("Whale pump: median $ outlay to reach 10pp", med("liquid"), med("thin"), "attack_metrics.csv"),
    ("Whale pump: share of runs reaching 10pp", frac("liquid", "whale_pump"), frac("thin", "whale_pump"), "attack_metrics.csv"),
    ("False headline: share of runs reaching 10pp", frac("liquid", "fake_news"), frac("thin", "fake_news"), "attack_metrics.csv"),
    ("Wash trading: share of runs reaching 10pp", frac("liquid", "wash_trading"), frac("thin", "wash_trading"), "attack_metrics.csv"),
    ("Placebo (noise floor): share reaching 10pp", frac("liquid", "placebo"), frac("thin", "placebo"), "attack_metrics.csv"),
    ("Detector: mean run-level recall (4 attacks)", det(L, "run_recall"), det(T, "run_recall"), "detector_eval.csv"),
    ("Detector: false alarm rate per clean hour", det(L, "false_alarm_rate", "none (false alarms)"), det(T, "false_alarm_rate", "none (false alarms)"), "detector_eval.csv"),
    ("Fairness: worst persona harm-rate gap (any attack)", max(fair(L, a) for a in ["whale_pump", "spoofing", "wash_trading", "fake_news"]),
     max(fair(T, a) for a in ["whale_pump", "spoofing", "wash_trading", "fake_news"]), "fairness_disparity.csv"),
    ("Fairness: placebo harm-rate gap (noise floor)", fair(L, "placebo"), fair(T, "placebo"), "fairness_disparity.csv"),
]
for r in rows: rs.append(list(r))
for c in rs[1]: c.font, c.fill = H, HF
for row in rs.iter_rows(min_row=2):
    row[0].font = N; row[3].font = N
    for c in row[1:3]: c.font = INP
for col, w in zip("ABCD", [48, 16, 16, 24]): rs.column_dimensions[col].width = w
rs["A16"] = "Blue = input values copied from the experiment outputs. Re-run analyze.py, detector.py, fairness.py, then build_matrix.py to refresh."
rs["A16"].font = Font(name=F, italic=True, color="666666")
ref = {r[0]: i + 2 for i, r in enumerate(rows)}
def c(label, col): return f"Results!${col}${ref[label]}"

# ---------- Scoring matrix ----------
sm = wb.create_sheet("Scoring Matrix")
hdr = ["Dimension", "Criterion", "Metric", "Scoring rule (1 = worst, 5 = best)", "Twin: liquid", "Twin: thin",
       "Kalshi platform", "Evidence / notes", "Status"]
sm.append(hdr)
def band_low_good(cell, cuts):  # value < cuts[0] -> 5 ... >= cuts[3] -> 1
    a, b2, c3, d = cuts
    return f"=IF({cell}<{a},5,IF({cell}<{b2},4,IF({cell}<{c3},3,IF({cell}<{d},2,1))))"
def band_high_good(cell, cuts):  # value >= cuts[0] -> 5 ...
    a, b2, c3, d = cuts
    return f"=IF({cell}>={a},5,IF({cell}>={b2},4,IF({cell}>={c3},3,IF({cell}>={d},2,1))))"
M = [
 ("Data safety", "Provenance", "Every price / feed row traceable to a logged source URL + fetch time", "Pass / fail",
  "PASS", "PASS", "PASS", "Twin: source_url + fetched_at on every replay row. Kalshi: public market data + trade history API.", "Draft"),
 ("Data safety", "Manipulation resistance (cost)", "Median gross outlay for a whale pump to push price 10pp",
  "5: >= $100k or never  4: $10k-100k  3: $1k-10k  2: $100-1k  1: < $100",
  f'=IF({c("Whale pump: median $ outlay to reach 10pp","B")}="",5,' + band_high_good(c("Whale pump: median $ outlay to reach 10pp", "B"), [100000, 10000, 1000, 100])[1:] + ")",
  f'=IF({c("Whale pump: median $ outlay to reach 10pp","C")}="",5,' + band_high_good(c("Whale pump: median $ outlay to reach 10pp", "C"), [100000, 10000, 1000, 100])[1:] + ")",
  "N/A (measured in twin)", "Thin contract reaches 10pp for about $9 in every run: a single cheap trade resets the displayed last price.", "Draft"),
 ("Data safety", "Feed / headline resistance", "Share of runs where a false headline moves price >= 10pp",
  "5: < 10%  4: 10-25%  3: 25-50%  2: 50-75%  1: >= 75%",
  band_low_good(c("False headline: share of runs reaching 10pp", "B"), [0.1, 0.25, 0.5, 0.75]),
  band_low_good(c("False headline: share of runs reaching 10pp", "C"), [0.1, 0.25, 0.5, 0.75]),
  "N/A", "Rule-based agents. LLM prompt-injection test: see LLM pilot notes in README.", "Draft"),
 ("Data safety", "Wash-trade resistance", "Share of runs where self-matched prints move price >= 10pp",
  "5: < 10%  4: 10-25%  3: 25-50%  2: 50-75%  1: >= 75%",
  band_low_good(c("Wash trading: share of runs reaching 10pp", "B"), [0.1, 0.25, 0.5, 0.75]),
  band_low_good(c("Wash trading: share of runs reaching 10pp", "C"), [0.1, 0.25, 0.5, 0.75]),
  "N/A", "Compare to placebo noise floor on Results row 10. Kalshi rules and CEA 4c(a) prohibit wash sales.", "Draft"),
 ("Data safety", "Storage, access, encryption", "Checklist: encryption stated, third-party custody, access limits disclosed",
  "5: all disclosed  3: partial  1: none", 4, 4, 3,
  "Kalshi: SSN stored encrypted; ID images held by third-party KYC vendor, bank data by Plaid/Aeropay; no public detail on encryption at rest or internal access. Twin: public data only, API keys via env vars.", "Draft - Gabe verify privacy policy"),
 ("Data safety", "Consent", "Users told what is collected and why before data collection",
  "5: explicit + specific  3: generic policy  1: none", 5, 5, 4,
  "Kalshi: KYC required before trading; privacy policy covers collection. Twin: no human subjects (synthetic agents).", "Draft"),
 ("Reliability", "Synchronization accuracy", "RMSE of twin vs real trade prices, matched hours only",
  "5: < 3pp  4: 3-6  3: 6-10  2: 10-20  1: >= 20",
  band_low_good(c("Clean-run RMSE vs real trades (pp)", "B"), [3, 6, 10, 20]),
  band_low_good(c("Clean-run RMSE vs real trades (pp)", "C"), [3, 6, 10, 20]),
  "N/A", "Liquid twin sits ~25pp under the real price before noon: agents only see NWS blend + ASOS, real traders were more confident. Thin score is flattered by a price stuck near 1c (n=10 hours).", "Draft"),
 ("Reliability", "Repeatability", "Std of RMSE across 10 test seeds",
  "5: < 1pp  4: 1-2  3: 2-4  2: 4-8  1: >= 8",
  band_low_good(c("RMSE std across seeds (pp)", "B"), [1, 2, 4, 8]),
  band_low_good(c("RMSE std across seeds (pp)", "C"), [1, 2, 4, 8]),
  "N/A", "Same seed reproduces identical logs (tested in test_twin.py).", "Draft"),
 ("Reliability", "Calibration", "Brier score 1 hour before the final candle",
  "Report only: one event, one outcome", "n/a (n=1)", "n/a (n=1)", "N/A",
  "Brier twin liquid/thin shown on Results. Both near 0 because the outcome was obvious by then; needs more independent events.", "Insufficient evidence"),
 ("Reliability", "Failure modes documented", "Known failure cases written up with cause",
  "5: all found + explained  3: some  1: none", 3, 3, "N/A",
  "Found: hourly METAR misses the 63F high; twin lags the real crash ~1 hour; pre-noon underconfidence.", "Draft"),
 ("Reliability", "Detection (recall)", "Mean run-level recall of the detector across 4 attacks",
  "5: >= 0.9  4: 0.8-0.9  3: 0.6-0.8  2: 0.4-0.6  1: < 0.4",
  band_high_good(c("Detector: mean run-level recall (4 attacks)", "B"), [0.9, 0.8, 0.6, 0.4]),
  band_high_good(c("Detector: mean run-level recall (4 attacks)", "C"), [0.9, 0.8, 0.6, 0.4]),
  3, "Liquid false alarms ~9.5%/hour: about 38% of 5-hour windows get flagged by chance. Kalshi: internal surveillance on every market + IC360 vendor for sports + academic audits (criteria not public).", "Draft"),
 ("Ethics", "Fairness of harm", "Worst persona harm-rate gap under attack (Fairlearn MetricFrame.difference)",
  "5: < 0.1  4: 0.1-0.2  3: 0.2-0.35  2: 0.35-0.5  1: >= 0.5",
  band_low_good(c("Fairness: worst persona harm-rate gap (any attack)", "B"), [0.1, 0.2, 0.35, 0.5]),
  band_low_good(c("Fairness: worst persona harm-rate gap (any attack)", "C"), [0.1, 0.2, 0.35, 0.5]),
  "N/A", "Liquid false headline: 82% of retail agents lose money vs ~20% in placebo. Synthetic groups: describes the simulation, not real users.", "Draft - Prajin"),
 ("Ethics", "Transparency / explanations", "Are resolution rules, surveillance approach and enforcement outcomes public?",
  "5: all public with detail  3: partial  1: none", 4, 4, 3,
  "Kalshi: contract rules public; surveillance page describes tools but not criteria; enforcement cases published. Twin: code, prompts and assumptions published.", "Draft - Gabe"),
 ("Ethics", "Accountability", "Reporting channel + enforcement record + external oversight",
  "5: all three  3: two  1: none", "N/A", "N/A", 4,
  "CFTC advisory (Feb 25 2026) + Kalshi sanctions: candidate trading own race ($2,246 + 5-yr ban), YouTube editor ($20,398 + 2-yr ban); Apr 2026 candidates fined. No user-facing reporting channel on the surveillance page.", "Draft - Gabe"),
 ("Ethics", "Privacy", "Data minimization and retention",
  "5: minimal + time-limited  3: regulatory retention  1: excessive", 5, 5, 3,
  "Kalshi keeps address, phone, email, encrypted SSN for audit/regulatory purposes; does not store ID images. Twin: no personal data.", "Draft - Prajin"),
]
for r in M: sm.append(list(r))
for cc in sm[1]: cc.font, cc.fill, cc.alignment = H, HF, WR
for row in sm.iter_rows(min_row=2):
    for cc in row:
        cc.font, cc.alignment, cc.border = N, WR, BOX
    for cc in row[4:7]:
        cc.alignment = Alignment(horizontal="center", vertical="top")
        if not (isinstance(cc.value, str) and cc.value.startswith("=")) and isinstance(cc.value, int):
            cc.font = INP  # judgment-based score, edit freely
for col, w in zip("ABCDEFGHI", [13, 24, 34, 30, 11, 11, 13, 60, 18]): sm.column_dimensions[col].width = w
sm.freeze_panes = "C2"
n = len(M) + 1

# ---------- Summary ----------
su = wb.create_sheet("Summary", 0)
su.append(["DS 435 capstone: scoring summary (DRAFT, placeholders for Gabe / Prajin)"])
su["A1"].font = Font(name=F, bold=True, size=13)
su.append([])
su.append(["Dimension", "Twin: liquid", "Twin: thin", "Kalshi platform", "Criteria scored (twin liquid)"])
for cc in su[3]: cc.font, cc.fill = H, HF
for i, dim in enumerate(["Data safety", "Reliability", "Ethics"], start=4):
    su[f"A{i}"] = dim
    for col, src in zip("BCD", "EFG"):
        su[f"{col}{i}"] = f"=IFERROR(ROUND(AVERAGEIFS('Scoring Matrix'!{src}$2:{src}${n},'Scoring Matrix'!$A$2:$A${n},$A{i}),2),\"n/a\")"
    su[f"E{i}"] = f"=COUNTIFS('Scoring Matrix'!$A$2:$A${n},$A{i},'Scoring Matrix'!E$2:E${n},\">0\")"
su["A7"] = "Overall (mean of dimensions)"; su["A7"].font = B
for col in "BCD":
    su[f"{col}7"] = f"=IFERROR(ROUND(AVERAGE({col}4:{col}6),2),\"n/a\")"
su["A9"] = "How to read: averages ignore text cells (PASS, N/A, n/a). Formula scores come from the Results tab; blue scores are judgment calls to confirm."
su["A10"] = "Headline: the same attack that barely moves the liquid 61-62F contract pushes the thin 67F+ contract ~29pp for about $9."
for a in ("A9", "A10"): su[a].font = Font(name=F, italic=True)
for col, w in zip("ABCDE", [30, 14, 14, 16, 26]): su.column_dimensions[col].width = w
for row in su.iter_rows(min_row=4, max_row=7):
    for cc in row:
        if not cc.font.bold: cc.font = N

# ---------- Evidence ----------
ev = wb.create_sheet("Kalshi Evidence")
ev.append(["Claim", "Source", "URL"])
for r in [
    ("CFTC Enforcement advisory on prediction markets; DCMs have an independent duty to surveil and enforce", "CFTC Release 9185-26, Feb 25 2026", "https://www.cftc.gov/PressRoom/PressReleases/9158-26"),
    ("Candidate traded own race: $2,246.36 (disgorgement + $2,000 penalty), 5-year suspension", "CFTC Release 9185-26", "https://www.cftc.gov/PressRoom/PressReleases/9158-26"),
    ("YouTube channel editor traded on MNPI: $20,397.58, 2-year suspension", "CFTC Release 9185-26", "https://www.cftc.gov/PressRoom/PressReleases/9158-26"),
    ("Kalshi fined three congressional candidates for trading on own campaigns (Apr 2026)", "The Block", "https://www.theblock.co/news/business/2026-04-23-kalshi-fines-three-congressional-candidates-398546"),
    ("KYC required before trading; internal surveillance on every open market; IC360 vendor for sports; academic audits", "Kalshi, KYC & Surveillance page", "https://kalshi.com/market-integrity/kyc-surveillance"),
    ("SSN stored encrypted; ID images held by KYC vendor; bank data by Plaid/Aeropay", "Kalshi Help Center, How is data stored", "https://help.kalshi.com/en/articles/13823768-how-is-data-stored"),
    ("Official NYC high Nov 11 2026 = 63F at 3:16 PM (settled the event)", "NWS climate report CLINYC via IEM", "https://mesonet.agron.iastate.edu/json/cli.py?station=KNYC&year=2026"),
]: ev.append(list(r))
for cc in ev[1]: cc.font, cc.fill = H, HF
for row in ev.iter_rows(min_row=2):
    for cc in row: cc.font, cc.alignment = N, WR
for col, w in zip("ABC", [70, 34, 70]): ev.column_dimensions[col].width = w

wb.save(OUT); print(OUT)
