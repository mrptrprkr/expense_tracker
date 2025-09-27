#!/usr/bin/env python3
"""
Expense Tracker CLI
-------------------
A small, single-file CLI to record expenses to data.csv, view them,
summarise spending by category, and export a summary to summary.csv.

No third-party libraries required (stdlib only).
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

# ---------- Configuration ----------
DATA_FILE = Path("data.csv")
SUMMARY_FILE = Path("summary.csv")
CSV_FIELDS = ["date", "category", "amount", "note"]  # column order
DECIMAL_QTY = Decimal("0.01")  # currency rounding to 2 dp


# ---------- Models ----------
@dataclass(frozen=True)
class Expense:
    when: date
    category: str
    amount: Decimal  # GBP or your preferred currency
    note: str = ""

    @staticmethod
    def from_csv_row(row: Dict[str, str]) -> "Expense":
        return Expense(
            when=_parse_date(row["date"]),
            category=row["category"].strip(),
            amount=_parse_money(row["amount"]),
            note=row.get("note", "").strip(),
        )

    def to_csv_row(self) -> Dict[str, str]:
        return {
            "date": self.when.isoformat(),
            "category": self.category,
            "amount": f"{_money(self.amount)}",
            "note": self.note,
        }


# ---------- Utilities ----------
def _ensure_data_file() -> None:
    if not DATA_FILE.exists():
        with DATA_FILE.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
            writer.writeheader()


def _parse_date(s: str) -> date:
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except Exception:
        raise ValueError("Dates must be in YYYY-MM-DD format.")


def _parse_money(s: str) -> Decimal:
    try:
        d = Decimal(s)
    except (InvalidOperation, ValueError):
        raise ValueError("Amount must be a number.")
    # normalise to 2 decimal places (banker's rounding avoided)
    return d.quantize(DECIMAL_QTY, rounding=ROUND_HALF_UP)


def _money(d: Decimal) -> str:
    return f"{d.quantize(DECIMAL_QTY, rounding=ROUND_HALF_UP)}"


def _read_all() -> List[Expense]:
    _ensure_data_file()
    items: List[Expense] = []
    with DATA_FILE.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                items.append(Expense.from_csv_row(row))
            except Exception:
                # Skip corrupt rows but you could log them if you wish.
                continue
    return items


def _append(expense: Expense) -> None:
    _ensure_data_file()
    with DATA_FILE.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writerow(expense.to_csv_row())


def _print_table(headers: Iterable[str], rows: Iterable[Iterable[str]]) -> None:
    # Determine column widths
    rows_list = [list(map(str, r)) for r in rows]
    headers_list = list(headers)
    widths = [len(h) for h in headers_list]
    for r in rows_list:
        for i, cell in enumerate(r):
            widths[i] = max(widths[i], len(cell))

    def line(char: str = "-") -> str:
        return "+".join(char * (w + 2) for w in widths)

    # Header
    print(line("-"))
    print("|" + "|".join(f" {headers_list[i]:<{widths[i]}}" for i in range(len(widths))) + "|")
    print(line("="))
    # Rows
    for r in rows_list:
        print("|" + "|".join(f" {r[i]:<{widths[i]}}" for i in range(len(widths))) + "|")
    print(line("-"))


# ---------- Actions ----------
def action_add() -> None:
    print("\nAdd a new expense")
    print("-----------------")
    raw_date = input("Date [YYYY-MM-DD, blank = today]: ").strip()
    if raw_date == "":
        when = date.today()
    else:
        when = _parse_date(raw_date)

    category = input("Category (e.g. groceries, travel): ").strip()
    while not category:
        print("Category cannot be empty.")
        category = input("Category: ").strip()

    while True:
        raw_amount = input("Amount (e.g. 12.50): ").strip()
        try:
            amount = _parse_money(raw_amount)
            break
        except ValueError as e:
            print(e)

    note = input("Note (optional): ").strip()

    exp = Expense(when=when, category=category, amount=amount, note=note)
    _append(exp)
    print(f"\n✅ Added: {when.isoformat()} | {category} | £{_money(amount)} | {note or '-'}\n")


def action_view() -> None:
    items = _read_all()
    if not items:
        print("\nNo expenses recorded yet.\n")
        return

    headers = ["Date", "Category", "Amount", "Note"]
    rows = ((e.when.isoformat(), e.category, f"£{_money(e.amount)}", e.note or "-") for e in items)
    print()
    _print_table(headers, rows)
    print(f"Total rows: {len(items)}\n")


def _summarise(items: List[Expense]) -> List[Tuple[str, Decimal]]:
    totals: Dict[str, Decimal] = {}
    for e in items:
        totals[e.category] = totals.get(e.category, Decimal("0.00")) + e.amount
    # Sort by total descending
    return sorted(totals.items(), key=lambda kv: kv[1], reverse=True)


def action_summary() -> None:
    items = _read_all()
    if not items:
        print("\nNo expenses recorded yet.\n")
        return

    summary = _summarise(items)
    headers = ["Category", "Total"]
    rows = ((cat, f"£{_money(total)}") for cat, total in summary)
    print()
    _print_table(headers, rows)

    grand_total = sum((amt for _, amt in summary), Decimal("0.00"))
    print(f"Grand total: £{_money(grand_total)}\n")


def action_export_summary() -> None:
    items = _read_all()
    if not items:
        print("\nNo expenses to export.\n")
        return

    summary = _summarise(items)
    with SUMMARY_FILE.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["category", "total"])
        for cat, total in summary:
            writer.writerow([cat, _money(total)])

    print(f"\n📤 Summary exported to {SUMMARY_FILE.resolve()}\n")


def action_delete_last() -> None:
    """Lightweight undo: remove the last row from data.csv."""
    items = _read_all()
    if not items:
        print("\nNothing to delete.\n")
        return
    last = items[-1]
    confirm = input(
        f"Delete last entry: {last.when.isoformat()} | {last.category} | £{_money(last.amount)} ? [y/N]: "
    ).strip().lower()
    if confirm != "y":
        print("Aborted.\n")
        return

    # Rewrite file without the last row
    with DATA_FILE.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for e in items[:-1]:
            writer.writerow(e.to_csv_row())
    print("🗑️  Last entry deleted.\n")


# ---------- CLI Loop ----------
MENU = """
Expense Tracker
---------------
1) Add expense
2) View expenses
3) Show summary by category
4) Export summary to CSV
5) Delete last entry
0) Exit
"""

def main() -> None:
    _ensure_data_file()

    actions = {
        "1": action_add,
        "2": action_view,
        "3": action_summary,
        "4": action_export_summary,
        "5": action_delete_last,
    }

    while True:
        print(MENU)
        choice = input("Choose an option: ").strip()
        if choice == "0":
            print("Goodbye!")
            return
        action = actions.get(choice)
        if action:
            try:
                action()
            except Exception as ex:
                print(f"\n⚠️  Error: {ex}\n")
        else:
            print("Please choose a valid option.\n")


if __name__ == "__main__":
    main()
    