"""Run sample queries end-to-end, print summary, save full results to JSON."""
import json
from datetime import datetime
from pathlib import Path
from engine.pipeline import initialize, run_query

print("Initializing...")
print(initialize())
print()

queries = [
    "Which categories have the most products where Flipkart is cheaper than us?",
    "Show top 10 products where we are most expensive vs Flipkart",
    "How many sellers does PUNEET KUMAR manage and what is their average parity gap?",
    "What is the average price difference for Sarees?",
]

results = []

for q in queries:
    print("=" * 70)
    print(f"Q: {q}")
    print("-" * 70)
    try:
        r = run_query(q)
        print(f"SQL:\n{r['sql']}")
        print(f"\nRows returned: {r['row_count']}")
        print(f"\nAnswer:\n{r['answer']}")
        print(f"\n[{r['elapsed_sec']}s]")
        results.append({"status": "ok", **r})
    except Exception as e:
        print(f"ERROR: {e}")
        results.append({"status": "error", "question": q, "error": str(e)})
    print()

# Save full results
out_path = Path(__file__).parent / f"query_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
out_path.write_text(json.dumps(results, indent=2, ensure_ascii=False, default=str))
print(f"Full results saved to: {out_path.name}")
