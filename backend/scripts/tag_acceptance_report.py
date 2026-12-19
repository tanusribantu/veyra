"""CLI script to calculate and display model suggestion acceptance rates per attribute.

Usage:
    python backend/scripts/tag_acceptance_report.py
    python -m backend.scripts.tag_acceptance_report
"""

import os
import sys

# Ensure repository root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from backend.app import create_app
from backend.app.models.wardrobe import WardrobeItem


def generate_tag_acceptance_report():
    app = create_app()
    with app.app_context():
        items = WardrobeItem.query.filter(
            WardrobeItem.suggested_tags.isnot(None),
            WardrobeItem.confirmed_tags.isnot(None),
        ).all()

        print("\n" + "=" * 70)
        print(" VEYRA ATELIER - AUTO-TAGGING SUGGESTION ACCEPTANCE REPORT")
        print("=" * 70)
        print(f" Total Garment Items with Auto-Tag Data: {len(items)}\n")

        if not items:
            print(" No garments with auto-tagging history found in the database.")
            print(" Add garments via photo upload in the Atelier to populate metrics.\n")
            return

        attributes = ["category", "slot", "color", "pattern", "silhouette", "neckline", "length"]
        stats = {
            attr: {
                "suggested": 0,
                "accepted": 0,
            }
            for attr in attributes
        }

        for item in items:
            sug = item.suggested_tags or {}
            conf = item.confirmed_tags or {}

            for attr in attributes:
                sug_entry = sug.get(attr)
                sug_val = sug_entry.get("value") if isinstance(sug_entry, dict) else sug_entry
                conf_val = conf.get(attr) or getattr(item, attr, None)

                if sug_val is not None:
                    stats[attr]["suggested"] += 1
                    if conf_val and str(sug_val).strip().lower() == str(conf_val).strip().lower():
                        stats[attr]["accepted"] += 1

        header = f"{'ATTRIBUTE':<18} | {'SUGGESTED':<12} | {'ACCEPTED':<12} | {'ACCEPTANCE RATE':<16}"
        print(header)
        print("-" * len(header))

        total_sug = 0
        total_acc = 0

        for attr in attributes:
            s = stats[attr]["suggested"]
            a = stats[attr]["accepted"]
            total_sug += s
            total_acc += a
            rate = (a / s * 100.0) if s > 0 else 0.0
            print(f"{attr.capitalize():<18} | {s:<12} | {a:<12} | {rate:>12.1f}%")

        print("-" * len(header))
        overall_rate = (total_acc / total_sug * 100.0) if total_sug > 0 else 0.0
        print(f"{'OVERALL TOTAL':<18} | {total_sug:<12} | {total_acc:<12} | {overall_rate:>12.1f}%")
        print("=" * 70 + "\n")


if __name__ == "__main__":
    generate_tag_acceptance_report()
