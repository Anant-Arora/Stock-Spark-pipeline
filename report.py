"""Render a portable report from quality.json without a Spark installation."""
import argparse
import json
from html import escape
from pathlib import Path


def render(data):
    total = data["input_rows"]
    results = [("Accepted", data["accepted"], "#52dfbf"),
               ("Quarantined", data["rejected"], "#ffb866"),
               ("Duplicate or late", data["duplicate_or_late"], "#9d9aff")]
    cards = "".join(f'<article><span>{name}</span><b style="color:{color}">{n:,}</b>'
                    f'<small>{n/max(1,total):.1%} of input</small></article>'
                    for name, n, color in results)
    bar = "".join(f'<i style="background:{color};width:{max(0,n)/max(1,total):.4%}"></i>'
                  for _, n, color in results)
    reasons = "".join(f'<p>{escape(key)} <strong>{n:,}</strong></p>'
                      for key, n in sorted(data["reasons"].items())) or "No rejected rows"
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Replay quality</title><style>
*{{box-sizing:border-box}}body{{background:#0d1727;color:#eef4ff;font:16px system-ui;margin:0}}
main{{max-width:1050px;margin:auto;padding:36px}}header,section,div{{display:flex;align-items:center;justify-content:space-between;gap:16px}}
header{{color:#82b9ca;font:bold 14px monospace;letter-spacing:2px}}
em{{border:1px solid currentColor;padding:8px 14px;border-radius:25px;font-style:normal;color:{'#52dfbf' if data['passed'] else '#ffb866'}}}
article{{background:#182639;border:1px solid #2a4054;border-radius:14px;flex:1;padding:22px}}
b{{display:block;font-size:42px;margin:5px 0}}small,span{{color:#bdd1e0}}
div{{gap:3px;overflow:hidden;border-radius:10px;margin:18px 0}}i{{height:15px}}
h1{{font-size:34px;margin-bottom:8px}}h2{{font-size:19px;margin-top:0}}strong{{float:right}}
p{{border-top:1px solid #304258;padding-top:12px;margin-bottom:0}}section{{align-items:stretch}}
@media(max-width:650px){{section{{flex-direction:column}}main{{padding:18px}}}}
</style><main><header>SPARK / DATA QUALITY <em>{'PASSED' if data['passed'] else 'BLOCKED'}</em></header>
<h1>Replay summary</h1><span>{total:,} events · {data['symbol_days']:,} symbol-day groups</span>
<div>{bar}</div><section>{cards}</section><br><section>
<article><h2>Rejection breakdown</h2>{reasons}</article>
<article><h2>Publication gate</h2><p>Rejected share <strong>{data['rejection_rate']:.2%}</strong></p>
<p>Maximum allowed <strong>{data['threshold']:.2%}</strong></p></article></section><br><article><h2>Event integrity</h2>
<p>Long gaps <strong>{data.get('gaps','—')}</strong></p>
<p>Irregular intervals <strong>{data.get('irregular','—')}</strong></p>
<p>Volume outliers <strong>{data.get('volume_outliers','—')}</strong></p></article></main></html>"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    root = parser.parse_args().root
    (root / "report.html").write_text(render(json.loads((root / "quality.json").read_text())), encoding="utf-8")
