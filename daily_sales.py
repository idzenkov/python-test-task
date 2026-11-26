import csv
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Dict, Optional, Tuple

BASE_DIR = Path(__file__).resolve().parent
INPUT_PATH = BASE_DIR / "sales.csv"
OUTPUT_PATH = BASE_DIR / "daily_by_sku.csv"
FIELDS = ["order_id", "order_date", "sku", "quantity", "price", "status"]
STATUS_ALIASES = {"canceled": "cancelled"}
VALID_STATUSES = {"delivered", "cancelled"}

Record = Tuple[str, str, str, Optional[int], Optional[Decimal], str]
Totals = Dict[Tuple[str, str], Tuple[int, Decimal]]


def parse_quantity(raw_value: str, required: bool, line_number: int) -> Optional[int]:
    if not raw_value:
        if required:
            raise ValueError(f"строка {line_number}: у доставленного заказа пустое quantity")
        return None
    try:
        quantity = int(raw_value)
    except ValueError as exc:
        raise ValueError(
            f"строка {line_number}: некорректное quantity {raw_value!r}"
        ) from exc
    if quantity <= 0:
        raise ValueError(f"строка {line_number}: quantity должно быть больше нуля")
    return quantity


def parse_price(raw_value: str, required: bool, line_number: int) -> Optional[Decimal]:
    if not raw_value:
        if required:
            raise ValueError(f"строка {line_number}: у доставленного заказа пустой price")
        return None
    try:
        price = Decimal(raw_value)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(
            f"строка {line_number}: некорректный price {raw_value!r}"
        ) from exc
    if not price.is_finite() or price < 0:
        raise ValueError(f"строка {line_number}: price должен быть конечным и неотрицательным")
    return price


def normalize_row(row: Dict[str, str], line_number: int) -> Record:
    values = {field: (row.get(field) or "").strip() for field in FIELDS}

    for field in ("order_id", "order_date", "sku", "status"):
        if not values[field]:
            raise ValueError(f"строка {line_number}: пустое обязательное поле {field}")

    order_date = values["order_date"]
    try:
        parsed_date = date.fromisoformat(order_date)
    except ValueError as exc:
        raise ValueError(
            f"строка {line_number}: некорректная order_date {order_date!r}"
        ) from exc
    if parsed_date.isoformat() != order_date:
        raise ValueError(
            f"строка {line_number}: order_date должна иметь формат YYYY-MM-DD"
        )

    status = values["status"].lower()
    status = STATUS_ALIASES.get(status, status)
    if status not in VALID_STATUSES:
        raise ValueError(f"строка {line_number}: неизвестный status {values['status']!r}")

    is_delivered = status == "delivered"
    quantity = parse_quantity(values["quantity"], is_delivered, line_number)
    price = parse_price(values["price"], is_delivered, line_number)

    return (
        values["order_id"],
        order_date,
        values["sku"],
        quantity,
        price,
        status,
    )


def calculate_totals(input_path: Path) -> Totals:
    totals: Totals = {}
    seen_orders: Dict[str, Tuple[Record, int]] = {}

    with input_path.open(encoding="utf-8-sig", newline="") as input_file:
        reader = csv.DictReader(input_file)
        if reader.fieldnames != FIELDS:
            raise ValueError(
                f"ожидались заголовки {','.join(FIELDS)}, получены {reader.fieldnames}"
            )

        for line_number, row in enumerate(reader, start=2):
            record = normalize_row(row, line_number)
            order_id, order_date, sku, quantity, price, status = record

            if order_id in seen_orders:
                previous_record, previous_line = seen_orders[order_id]
                if record != previous_record:
                    raise ValueError(
                        f"заказ {order_id} имеет разные данные в строках "
                        f"{previous_line} и {line_number}"
                    )
                continue
            seen_orders[order_id] = (record, line_number)

            key = (sku, order_date)
            orders, revenue = totals.get(key, (0, Decimal("0")))
            if status == "delivered":
                revenue += quantity * price
            totals[key] = (orders + 1, revenue)

    return totals


def format_decimal(value: Decimal) -> str:
    formatted = format(value, "f")
    if "." in formatted:
        formatted = formatted.rstrip("0").rstrip(".")
    return formatted


def write_totals(output_path: Path, totals: Totals) -> None:
    with output_path.open("w", encoding="utf-8", newline="") as output_file:
        writer = csv.writer(output_file, lineterminator="\n")
        writer.writerow(["sku", "order_date", "orders", "revenue"])
        for (sku, order_date), (orders, revenue) in sorted(totals.items()):
            writer.writerow([sku, order_date, orders, format_decimal(revenue)])


def main() -> None:
    try:
        totals = calculate_totals(INPUT_PATH)
        write_totals(OUTPUT_PATH, totals)
    except (OSError, csv.Error, ValueError) as exc:
        raise SystemExit(f"Ошибка: {exc}") from exc
    print(f"Сохранено {len(totals)} строк в {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
