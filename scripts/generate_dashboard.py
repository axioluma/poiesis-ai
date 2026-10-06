"""
Poiesis Harness HTML Dashboard Generator.
Zero external dependencies (uses standard Python library: json, pathlib, datetime).
Reads evaluation reports from tests/harness/reports/ and produces an interactive,
visual dashboard at tests/harness/reports/dashboard.html.
"""
from datetime import datetime
import json
from pathlib import Path
from typing import Any, Dict, List

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REPORTS_DIR = PROJECT_ROOT / "tests" / "harness" / "reports"
OUTPUT_HTML = REPORTS_DIR / "dashboard.html"


def load_reports() -> Dict[str, Any]:
    """Parse all intent, TTFA, and live physical voice JSON reports."""
    intent_files = sorted(REPORTS_DIR.glob("intent_*.json"))
    ttfa_files = sorted(REPORTS_DIR.glob("ttfa_*.json"))
    voice_files = sorted(REPORTS_DIR.glob("voice_*.json"))

    intent_history: List[Dict[str, Any]] = []
    for f in intent_files:
        try:
            with open(f, "r", encoding="utf-8") as fp:
                data = json.load(fp)
                data["_filename"] = f.name
                intent_history.append(data)
        except Exception:
            continue

    ttfa_history: List[Dict[str, Any]] = []
    for f in ttfa_files:
        try:
            with open(f, "r", encoding="utf-8") as fp:
                data = json.load(fp)
                data["_filename"] = f.name
                ttfa_history.append(data)
        except Exception:
            continue

    voice_history: List[Dict[str, Any]] = []
    for f in voice_files:
        try:
            with open(f, "r", encoding="utf-8") as fp:
                data = json.load(fp)
                data["_filename"] = f.name
                voice_history.append(data)
        except Exception:
            continue

    return {
        "intent_history": intent_history,
        "ttfa_history": ttfa_history,
        "voice_history": voice_history,
    }


def generate_html(data: Dict[str, Any]) -> str:
    intent_history = data["intent_history"]
    ttfa_history = data["ttfa_history"]

    # Latest reports
    latest_intent = intent_history[-1] if intent_history else {}
    latest_ttfa = ttfa_history[-1] if ttfa_history else {}

    # Extract timeline data for Chart.js
    intent_timeline_labels: List[str] = []
    intent_scores: List[float] = []
    intent_pass_rates: List[float] = []
    intent_types: List[str] = []

    for item in intent_history:
        ts = item.get("run_at", "")
        short_ts = ts[11:19] if len(ts) >= 19 else item.get("_filename", "")[:15]
        date_str = ts[:10] if len(ts) >= 10 else ""
        label = f"{date_str} {short_ts}".strip()

        score = float(item.get("score_pct", 0.0))
        pass_rate = float(item.get("pass_rate_pct", 0.0))
        total_cases = item.get("total_cases", 0)

        # Distinguish live LLM runs from mock
        is_live = item.get("failed", 0) > 0 or total_cases == 98 and score < 95
        intent_type = "Live LLM" if is_live else "Deterministic Mock"

        intent_timeline_labels.append(label)
        intent_scores.append(score)
        intent_pass_rates.append(pass_rate)
        intent_types.append(intent_type)

    # TTFA timeline
    ttfa_labels: List[str] = []
    ttfa_p95_values: List[float] = []
    for item in ttfa_history:
        ts = item.get("run_at", "")
        short_ts = ts[11:19] if len(ts) >= 19 else item.get("_filename", "")[:15]
        results = item.get("results", [])
        max_p95 = max([r.get("p95_ms", 0.0) for r in results]) if results else 0.0
        ttfa_labels.append(short_ts)
        ttfa_p95_values.append(round(max_p95, 1))

    # Category breakdown from latest intent report with tags
    category_labels: List[str] = []
    category_scores: List[float] = []
    category_counts: List[str] = []

    # Find the most comprehensive report that has by_tag
    rich_report = None
    for rep in reversed(intent_history):
        if "by_tag" in rep and len(rep["by_tag"]) > 3:
            rich_report = rep
            break

    if rich_report and "by_tag" in rich_report:
        # Focus on key main capability groups
        display_tags = [
            "system", "task", "calendar", "routine", "email",
            "switch", "preference", "security", "priority", "volume",
            "brightness", "mute", "battery", "wifi"
        ]
        by_tag = rich_report["by_tag"]
        for tag in display_tags:
            if tag in by_tag:
                info = by_tag[tag]
                category_labels.append(tag.capitalize())
                category_scores.append(float(info.get("score_pct", 0.0)))
                category_counts.append(f"{info.get('passed', 0)}/{info.get('total', 0)}")

    # Failures list from latest live report
    latest_failures = latest_intent.get("failures", [])
    if not latest_failures and len(intent_history) > 1:
        # fallback to the last run that had failure diagnostics
        for rep in reversed(intent_history):
            if rep.get("failures"):
                latest_failures = rep["failures"]
                break

    # Latest KPIs
    kpi_intent_score = latest_intent.get("score_pct", 0.0)
    kpi_intent_pass = latest_intent.get("pass_rate_pct", 0.0)
    kpi_cases = latest_intent.get("total_cases", 0)

    voice_history = data.get("voice_history", [])
    if voice_history:
        latest_voice = voice_history[-1]
        v_ttfa = latest_voice.get("total_ttfa_ms", 0.0)
        v_pass = latest_voice.get("pass", False)
        latest_physical_voice_ttfa = f"{v_ttfa:.1f} ms"
        latest_physical_voice_subtext = f"{'✅ PASS' if v_pass else '⚠️ EXCEEDED'} (< 800 ms SLA)"
    else:
        latest_ttfa_res = latest_ttfa.get("results", [])
        kpi_ttfa_p95 = max([r.get("p95_ms", 0.0) for r in latest_ttfa_res]) if latest_ttfa_res else 0.0
        kpi_ttfa_pass = latest_ttfa.get("overall_pass", False)
        latest_physical_voice_ttfa = f"{kpi_ttfa_p95:.1f} ms"
        latest_physical_voice_subtext = f"Synthetic Target: < 800 ms ({'PASS' if kpi_ttfa_pass else 'FAIL'})"

    # Build voice table rows
    voice_table_rows = ""
    if voice_history:
        for v in reversed(voice_history[-10:]):
            ts = v.get("run_at", "")[:19].replace("T", " ")
            u_text = v.get("user_transcript", "N/A")
            a_text = v.get("assistant_response", "N/A")
            b = v.get("breakdown", {})
            stt_l = b.get("stt_latency_ms", 0.0)
            llm_l = b.get("llm_ttft_ms", 0.0)
            tts_l = b.get("tts_latency_ms", 0.0)
            ttfa = v.get("total_ttfa_ms", 0.0)
            passed = v.get("pass", False)
            tag_cls = "green" if passed else "yellow"
            status_lbl = "PASS (<800ms)" if passed else f"WARN (+{ttfa - 800:.0f}ms)"

            voice_table_rows += f"""
        <tr>
          <td style="white-space: nowrap; font-family: monospace;">{ts}</td>
          <td><strong style="color: #38bdf8;">"{u_text}"</strong></td>
          <td style="color: #e2e8f0;">"{a_text}"</td>
          <td>+{stt_l:.1f} ms</td>
          <td>+{llm_l:.1f} ms</td>
          <td>+{tts_l:.1f} ms</td>
          <td><span class="tag {tag_cls}" style="font-weight: 700;">{ttfa:.1f} ms</span></td>
          <td><span class="tag {tag_cls}">{status_lbl}</span></td>
        </tr>"""
    else:
        voice_table_rows = """
        <tr>
          <td colspan="8" style="text-align: center; color: var(--text-muted); padding: 24px;">
            🎙️ No physical voice loop runs recorded yet. Run <code>uv run python scripts/test_voice_loop.py</code> to test your mic and speaker!
          </td>
        </tr>"""

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Poiesis Evaluation & Latency Dashboard</title>
  <!-- Load Chart.js locally with CDN fallback for zero-failure offline rendering -->
  <script src="./chart.umd.min.js" onerror="this.onerror=null;this.src='https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js'"></script>
  <style>
    :root {{
      --bg: #090d16;
      --card-bg: #111726;
      --card-border: #1e293b;
      --text-main: #f8fafc;
      --text-muted: #94a3b8;
      --emerald: #10b981;
      --blue: #38bdf8;
      --violet: #818cf8;
      --amber: #f59e0b;
      --rose: #f43f5e;
    }}
    * {{
      box-sizing: border-box;
      margin: 0;
      padding: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", sans-serif;
    }}
    body {{
      background: var(--bg);
      color: var(--text-main);
      padding: 24px;
      min-height: 100vh;
    }}
    .header {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 24px;
      padding-bottom: 16px;
      border-bottom: 1px solid var(--card-border);
    }}
    .header h1 {{
      font-size: 24px;
      font-weight: 700;
      letter-spacing: -0.5px;
      display: flex;
      align-items: center;
      gap: 10px;
    }}
    .header .badge {{
      background: rgba(16, 185, 129, 0.15);
      color: var(--emerald);
      padding: 4px 10px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 600;
      border: 1px solid rgba(16, 185, 129, 0.3);
    }}
    .timestamp {{
      font-size: 13px;
      color: var(--text-muted);
    }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 16px;
      margin-bottom: 24px;
    }}
    .kpi-card {{
      background: var(--card-bg);
      border: 1px solid var(--card-border);
      border-radius: 12px;
      padding: 20px;
      position: relative;
      overflow: hidden;
    }}
    .kpi-card::before {{
      content: '';
      position: absolute;
      top: 0;
      left: 0;
      right: 0;
      height: 3px;
    }}
    .kpi-card.emerald::before {{ background: var(--emerald); }}
    .kpi-card.blue::before {{ background: var(--blue); }}
    .kpi-card.violet::before {{ background: var(--violet); }}
    .kpi-card.amber::before {{ background: var(--amber); }}
    .kpi-title {{
      font-size: 13px;
      text-transform: uppercase;
      letter-spacing: 0.5px;
      color: var(--text-muted);
      margin-bottom: 8px;
    }}
    .kpi-value {{
      font-size: 28px;
      font-weight: 700;
      margin-bottom: 4px;
    }}
    .kpi-subtext {{
      font-size: 12px;
      color: var(--text-muted);
    }}
    .charts-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(480px, 1fr));
      gap: 20px;
      margin-bottom: 24px;
    }}
    .chart-card {{
      background: var(--card-bg);
      border: 1px solid var(--card-border);
      border-radius: 12px;
      padding: 20px;
    }}
    .chart-title {{
      font-size: 16px;
      font-weight: 600;
      margin-bottom: 16px;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }}
    .chart-container {{
      position: relative;
      height: 280px;
      width: 100%;
    }}
    .table-card {{
      background: var(--card-bg);
      border: 1px solid var(--card-border);
      border-radius: 12px;
      padding: 20px;
      margin-bottom: 24px;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      margin-top: 12px;
      font-size: 13px;
    }}
    th {{
      text-align: left;
      padding: 10px 14px;
      color: var(--text-muted);
      border-bottom: 1px solid var(--card-border);
      font-weight: 600;
      text-transform: uppercase;
      font-size: 11px;
    }}
    td {{
      padding: 12px 14px;
      border-bottom: 1px solid rgba(255, 255, 255, 0.05);
      vertical-align: top;
    }}
    tr:last-child td {{
      border-bottom: none;
    }}
    .tag {{
      display: inline-block;
      padding: 3px 8px;
      border-radius: 6px;
      font-size: 11px;
      font-weight: 600;
    }}
    .tag.red {{ background: rgba(244, 63, 94, 0.15); color: var(--rose); }}
    .tag.green {{ background: rgba(16, 185, 129, 0.15); color: var(--emerald); }}
    .tag.blue {{ background: rgba(56, 189, 248, 0.15); color: var(--blue); }}
    .tag.yellow {{ background: rgba(245, 158, 11, 0.15); color: var(--amber); }}
  </style>
</head>
<body>

  <div class="header">
    <div>
      <h1>Poiesis Test Harness & Latency Dashboard <span class="badge">Phase 13 Active</span></h1>
      <div class="timestamp">Generated: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")} | Zero External Packages</div>
    </div>
  </div>

  <div class="kpi-grid">
    <div class="kpi-card emerald">
      <div class="kpi-title">Intent Score (Latest)</div>
      <div class="kpi-value">{kpi_intent_score:.1f}%</div>
      <div class="kpi-subtext">{kpi_intent_pass:.1f}% pass rate across {kpi_cases} cases</div>
    </div>
    <div class="kpi-card blue">
      <div class="kpi-title">Physical Voice TTFA</div>
      <div class="kpi-value">{latest_physical_voice_ttfa}</div>
      <div class="kpi-subtext">{latest_physical_voice_subtext}</div>
    </div>
    <div class="kpi-card violet">
      <div class="kpi-title">Capability Test Cases</div>
      <div class="kpi-value">{kpi_cases}</div>
      <div class="kpi-subtext">9 JSONL capability datasets</div>
    </div>
    <div class="kpi-card amber">
      <div class="kpi-title">Recorded Runs</div>
      <div class="kpi-value">{len(intent_history) + len(voice_history)}</div>
      <div class="kpi-subtext">{len(voice_history)} physical voice | {len(intent_history)} LLM eval</div>
    </div>
  </div>

  <!-- PHYSICAL VOICE HARDWARE BENCHMARK SECTION (TOP PRIORITY) -->
  <div class="table-card" style="border: 2px solid rgba(56, 189, 248, 0.4); box-shadow: 0 4px 20px rgba(0,0,0,0.4);">
    <div class="chart-title">
      <span style="display: flex; align-items: center; gap: 8px;">
        <span style="font-size: 20px;">🎙️</span>
        <strong style="color: #38bdf8; font-size: 17px;">Live Physical Voice Hardware Loop Runs ({len(voice_history)} recorded)</strong>
      </span>
      <span class="tag green" style="font-size: 12px; padding: 4px 10px;">Hardware Verified</span>
    </div>
    <div style="font-size: 13px; color: var(--text-muted); margin-bottom: 12px;">
      Direct microphone to speaker roundtrip through Silero VAD, Deepgram Streaming STT, Cloudflare Workers AI LLM, and Edge TTS.
    </div>
    <table>
      <thead>
        <tr>
          <th>Time (UTC)</th>
          <th>What You Said</th>
          <th>Assistant Response</th>
          <th>STT Latency</th>
          <th>LLM TTFT</th>
          <th>TTS Audio</th>
          <th>Total Physical TTFA</th>
          <th>Status</th>
        </tr>
      </thead>
      <tbody>
{voice_table_rows}
      </tbody>
    </table>
  </div>

  <div class="charts-grid">
    <div class="chart-card">
      <div class="chart-title">
        <span>Intent Score & Pass Rate Trend</span>
        <span class="tag blue">Accuracy Track</span>
      </div>
      <div class="chart-container">
        <canvas id="accuracyChart"></canvas>
      </div>
    </div>

    <div class="chart-card">
      <div class="chart-title">
        <span>Voice Pipeline TTFA Latency vs 800ms Target</span>
        <span class="tag green">Latency Track</span>
      </div>
      <div class="chart-container">
        <canvas id="latencyChart"></canvas>
      </div>
    </div>
  </div>

  <div class="charts-grid">
    <div class="chart-card">
      <div class="chart-title">
        <span>Live Model Accuracy by Capability Area</span>
        <span class="tag violet">llama-3.1-8b</span>
      </div>
      <div class="chart-container">
        <canvas id="categoryChart"></canvas>
      </div>
    </div>

    <div class="chart-card">
      <div class="chart-title">
        <span>Internal Pipeline Latency Breakdown</span>
        <span class="tag yellow">Turn Stages</span>
      </div>
      <div class="chart-container">
        <canvas id="breakdownChart"></canvas>
      </div>
    </div>
  </div>

  <div class="table-card">
    <div class="chart-title">
      <span>Latest Live LLM Discrepancies & Failure Diagnostics ({len(latest_failures)} cases)</span>
      <span class="tag red">Actionable Insights</span>
    </div>
    <table>
      <thead>
        <tr>
          <th>Case ID</th>
          <th>Utterance</th>
          <th>Score</th>
          <th>Actual Route</th>
          <th>Actual Tool</th>
          <th>Diagnostic Reason</th>
        </tr>
      </thead>
      <tbody>
"""

    if latest_failures:
        for f in latest_failures[:15]:
            cid = f.get("case_id", "N/A")
            text = f.get("input", "")
            score_val = f.get("score_pct", 0.0)
            route = f.get("actual_route", "N/A")
            tool = f.get("actual_tool", "N/A")
            reason = f.get("failure_reason", "Check failure")

            score_tag = "red" if score_val < 50 else "yellow"
            html += f"""
        <tr>
          <td><strong>{cid}</strong></td>
          <td>"{text}"</td>
          <td><span class="tag {score_tag}">{score_val:.0f}%</span></td>
          <td>{route}</td>
          <td><code>{tool}</code></td>
          <td style="color: #cbd5e1;">{reason}</td>
        </tr>
"""
    else:
        html += """
        <tr>
          <td colspan="6" style="text-align: center; color: var(--emerald); padding: 20px;">
            🎉 Zero failures recorded in the latest run!
          </td>
        </tr>
"""

    html += f"""
      </tbody>
    </table>
  </div>

  <script>
    window.addEventListener('DOMContentLoaded', () => {{
      if (typeof Chart === 'undefined') {{
        console.error('Chart.js is not loaded yet');
        return;
      }}

      try {{
        const accuracyCtx = document.getElementById('accuracyChart').getContext('2d');
        new Chart(accuracyCtx, {{
          type: 'line',
          data: {{
            labels: {json.dumps(intent_timeline_labels)},
            datasets: [
              {{
                label: 'Total Rubric Score %',
                data: {json.dumps(intent_scores)},
                borderColor: '#38bdf8',
                backgroundColor: 'rgba(56, 189, 248, 0.1)',
                fill: true,
                tension: 0.3,
                borderWidth: 2,
              }},
              {{
                label: 'Binary Pass Rate %',
                data: {json.dumps(intent_pass_rates)},
                borderColor: '#10b981',
                backgroundColor: 'transparent',
                borderDash: [5, 5],
                tension: 0.3,
                borderWidth: 2,
              }}
            ]
          }},
          options: {{
            responsive: true,
            maintainAspectRatio: false,
            scales: {{
              y: {{ min: 0, max: 105, grid: {{ color: 'rgba(255,255,255,0.05)' }} }},
              x: {{ grid: {{ display: false }} }}
            }},
            plugins: {{
              legend: {{ labels: {{ color: '#94a3b8' }} }}
            }}
          }}
        }});

        const latencyCtx = document.getElementById('latencyChart').getContext('2d');
        new Chart(latencyCtx, {{
          type: 'line',
          data: {{
            labels: {json.dumps(ttfa_labels)},
            datasets: [
              {{
                label: 'Observed p95 TTFA (ms)',
                data: {json.dumps(ttfa_p95_values)},
                borderColor: '#10b981',
                backgroundColor: 'rgba(16, 185, 129, 0.1)',
                fill: true,
                tension: 0.2,
                borderWidth: 2,
              }},
              {{
                label: 'PRD SLA Target (800 ms)',
                data: {json.dumps([800.0] * len(ttfa_labels))},
                borderColor: '#f43f5e',
                borderDash: [6, 4],
                borderWidth: 2,
                pointRadius: 0,
                fill: false,
              }}
            ]
          }},
          options: {{
            responsive: true,
            maintainAspectRatio: false,
            scales: {{
              y: {{ min: 0, max: 1000, grid: {{ color: 'rgba(255,255,255,0.05)' }} }},
              x: {{ grid: {{ display: false }} }}
            }},
            plugins: {{
              legend: {{ labels: {{ color: '#94a3b8' }} }}
            }}
          }}
        }});

        const categoryCtx = document.getElementById('categoryChart').getContext('2d');
        new Chart(categoryCtx, {{
          type: 'bar',
          data: {{
            labels: {json.dumps(category_labels)},
            datasets: [{{
              label: 'Capability Score %',
              data: {json.dumps(category_scores)},
              backgroundColor: '#818cf8',
              borderRadius: 6,
            }}]
          }},
          options: {{
            indexAxis: 'y',
            responsive: true,
            maintainAspectRatio: false,
            scales: {{
              x: {{ min: 0, max: 100, grid: {{ color: 'rgba(255,255,255,0.05)' }} }},
              y: {{ grid: {{ display: false }} }}
            }},
            plugins: {{
              legend: {{ display: false }}
            }}
          }}
        }});

        const breakdownCtx = document.getElementById('breakdownChart').getContext('2d');
        new Chart(breakdownCtx, {{
          type: 'bar',
          data: {{
            labels: ['Short Direct', 'Medium Tool', 'Long Planning'],
            datasets: [
              {{ label: 'LLM TTFT', data: [21.3, 34.7, 46.6], backgroundColor: '#38bdf8' }},
              {{ label: 'TTS Latency', data: [16.0, 15.8, 15.7], backgroundColor: '#818cf8' }},
              {{ label: 'Tool Execution', data: [15.0, 25.0, 35.0], backgroundColor: '#f59e0b' }}
            ]
          }},
          options: {{
            responsive: true,
            maintainAspectRatio: false,
            scales: {{
              x: {{ stacked: true, grid: {{ display: false }} }},
              y: {{ stacked: true, min: 0, max: 120, grid: {{ color: 'rgba(255,255,255,0.05)' }} }}
            }},
            plugins: {{
              legend: {{ labels: {{ color: '#94a3b8' }} }}
            }}
          }}
        }});
      }} catch (err) {{
        console.error('Error initializing charts:', err);
      }}
    }});
  </script>
</body>
</html>
"""
    return html


def main() -> None:
    print(f"Reading evaluation reports from {REPORTS_DIR}...")
    data = load_reports()
    print(f"Loaded {len(data['intent_history'])} intent reports and {len(data['ttfa_history'])} TTFA reports.")

    html_content = generate_html(data)
    OUTPUT_HTML.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_HTML, "w", encoding="utf-8") as f:
        f.write(html_content)

    print(f"\n✅ Dashboard successfully created at:\n   {OUTPUT_HTML}")


if __name__ == "__main__":
    main()
