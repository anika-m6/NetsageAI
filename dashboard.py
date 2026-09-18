
import csv
from collections import Counter

def load_csv(path):
    try:
        with open(path, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))
    except FileNotFoundError:
        return []


def main():
    cases = load_csv("cases.csv")
    reviews = load_csv("review_log.csv")

    issue_counts = Counter(c["concept_tag"] for c in cases)
    severity_counts = Counter(c["severity"] for c in cases)

    decision_counts = Counter(r["human_decision"] for r in reviews)
    total_reviewed = sum(decision_counts.values())
    agreement_rate = (decision_counts.get("Accepted", 0) / total_reviewed * 100) if total_reviewed else 0

    # Write summary CSV
    with open("dashboard_summary.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["metric", "value"])
        writer.writerow(["total_cases", len(cases)])
        writer.writerow(["total_reviewed", total_reviewed])
        writer.writerow(["ai_accepted", decision_counts.get("Accepted", 0)])
        writer.writerow(["ai_edited", decision_counts.get("Edited", 0)])
        writer.writerow(["ai_rejected", decision_counts.get("Rejected", 0)])
        writer.writerow(["ai_agreement_rate_percent", round(agreement_rate, 1)])
        writer.writerow([])
        writer.writerow(["issue_type", "count"])
        for tag, count in issue_counts.most_common():
            writer.writerow([tag, count])
        writer.writerow([])
        writer.writerow(["severity", "count"])
        for sev, count in severity_counts.most_common():
            writer.writerow([sev, count])

    print("Summary:")
    print(f"  Total cases: {len(cases)}")
    print(f"  Reviewed: {total_reviewed}  |  Accepted: {decision_counts.get('Accepted',0)}  "
          f"Edited: {decision_counts.get('Edited',0)}  Rejected: {decision_counts.get('Rejected',0)}")
    print(f"  AI agreement rate: {agreement_rate:.1f}%")
    print("Wrote dashboard_summary.csv")

    # Optional chart
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        fig, axes = plt.subplots(1, 3, figsize=(15, 4.5))

        # Issue types
        tags, counts = zip(*issue_counts.most_common())
        axes[0].barh(tags, counts, color="#4C72B0")
        axes[0].set_title("Cases by issue type")
        axes[0].invert_yaxis()

        # Severity
        sevs = ["High", "Medium", "Low"]
        sev_vals = [severity_counts.get(s, 0) for s in sevs]
        axes[1].bar(sevs, sev_vals, color=["#C44E52", "#DD8452", "#55A868"])
        axes[1].set_title("Cases by severity")

        # AI agreement
        labels = ["Accepted", "Edited", "Rejected"]
        vals = [decision_counts.get(l, 0) for l in labels]
        if sum(vals) > 0:
            axes[2].pie(vals, labels=labels, autopct="%1.0f%%",
                        colors=["#55A868", "#DD8452", "#C44E52"])
        else:
            axes[2].text(0.5, 0.5, "No reviews logged yet", ha="center", va="center")
        axes[2].set_title("AI vs human review outcomes")

        plt.tight_layout()
        plt.savefig("dashboard.png", dpi=150)
        print("Wrote dashboard.png")
    except ImportError:
        print("(matplotlib not installed — skipped chart, CSV summary still written)")


if __name__ == "__main__":
    main()
