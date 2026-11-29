"""
MegaMart Data Validation Module
================================
Provides validation functions to detect and report data quality issues
in the raw CSV data before loading into the database.

Each validator returns a list of issue dictionaries with:
  - table: which table/file the issue is in
  - row: the row number (1-based, excluding header)
  - field: which column has the issue
  - issue_type: category of the issue
  - description: human-readable explanation
  - action: what was done to fix it (or 'rejected')
"""

from datetime import datetime


# ============================================================================
# Issue Types (constants)
# ============================================================================
DUPLICATE = "DUPLICATE"
MISSING_VALUE = "MISSING_VALUE"
INVALID_PRICE = "INVALID_PRICE"
INVALID_QUANTITY = "INVALID_QUANTITY"
FUTURE_DATE = "FUTURE_DATE"
INVALID_REFERENCE = "INVALID_REFERENCE"
FORMAT_INCONSISTENCY = "FORMAT_INCONSISTENCY"
INVALID_TOTAL = "INVALID_TOTAL"


# ============================================================================
# Validation Functions
# ============================================================================

def check_duplicates(rows, key_fields, table_name):
    """
    Detect duplicate rows based on a combination of key fields.

    For sales_transactions: duplicates are rows with the same
    (store_id, product_id, quantity_sold, sale_date) but different transaction_ids.

    Args:
        rows: list of dicts (parsed CSV rows)
        key_fields: list of column names to use as the duplicate key
        table_name: name of the table for reporting

    Returns:
        tuple: (clean_rows, duplicate_rows, issues)
    """
    seen = {}
    clean_rows = []
    duplicate_rows = []
    issues = []

    for i, row in enumerate(rows):
        key = tuple(row[f] for f in key_fields)

        if key in seen:
            issues.append({
                'table': table_name,
                'row': i + 1,
                'field': ', '.join(key_fields),
                'issue_type': DUPLICATE,
                'description': f"Duplicate of row {seen[key] + 1}: {dict((f, row[f]) for f in key_fields)}",
                'action': 'removed'
            })
            duplicate_rows.append(row)
        else:
            seen[key] = i
            clean_rows.append(row)

    return clean_rows, duplicate_rows, issues


def check_missing_values(rows, field, table_name, required=True, default_value=None):
    """
    Check for missing/empty values in a specific field.

    Args:
        rows: list of dicts
        field: column name to check
        table_name: table name for reporting
        required: if True, missing values are flagged as issues
        default_value: value to fill in for missing data (None = keep as-is)

    Returns:
        tuple: (rows_with_fixes, issues)
    """
    issues = []

    for i, row in enumerate(rows):
        value = row.get(field, '').strip() if row.get(field) else ''

        if not value:
            action = 'kept as NULL'
            if default_value is not None:
                row[field] = default_value
                action = f'filled with default: {default_value}'

            issues.append({
                'table': table_name,
                'row': i + 1,
                'field': field,
                'issue_type': MISSING_VALUE,
                'description': f"Missing value for '{field}'",
                'action': action
            })

    return rows, issues


def check_positive_number(rows, field, table_name, fix_strategy='absolute'):
    """
    Validate that a numeric field contains positive values.
    Catches negative and zero values.

    Args:
        rows: list of dicts
        field: column name to validate
        table_name: table name for reporting
        fix_strategy: 'absolute' (take abs value), 'reject' (remove row),
                      or a numeric default value

    Returns:
        tuple: (valid_rows, rejected_rows, issues)
    """
    valid_rows = []
    rejected_rows = []
    issues = []

    for i, row in enumerate(rows):
        try:
            value = float(row[field])
        except (ValueError, TypeError):
            issues.append({
                'table': table_name,
                'row': i + 1,
                'field': field,
                'issue_type': INVALID_PRICE,
                'description': f"Non-numeric value: '{row[field]}'",
                'action': 'rejected'
            })
            rejected_rows.append(row)
            continue

        if value <= 0:
            if fix_strategy == 'reject':
                issues.append({
                    'table': table_name,
                    'row': i + 1,
                    'field': field,
                    'issue_type': INVALID_PRICE if 'price' in field else INVALID_QUANTITY,
                    'description': f"Invalid value: {value} (must be > 0)",
                    'action': 'rejected'
                })
                rejected_rows.append(row)
                continue
            elif fix_strategy == 'absolute':
                fixed = abs(value) if value != 0 else None
                if fixed and fixed > 0:
                    issues.append({
                        'table': table_name,
                        'row': i + 1,
                        'field': field,
                        'issue_type': INVALID_PRICE if 'price' in field else INVALID_QUANTITY,
                        'description': f"Invalid value: {value}",
                        'action': f'corrected to absolute value: {fixed}'
                    })
                    row[field] = str(fixed)
                    valid_rows.append(row)
                else:
                    issues.append({
                        'table': table_name,
                        'row': i + 1,
                        'field': field,
                        'issue_type': INVALID_PRICE if 'price' in field else INVALID_QUANTITY,
                        'description': f"Zero value cannot be fixed with absolute",
                        'action': 'rejected'
                    })
                    rejected_rows.append(row)
                continue
            else:
                # Use provided default
                issues.append({
                    'table': table_name,
                    'row': i + 1,
                    'field': field,
                    'issue_type': INVALID_PRICE if 'price' in field else INVALID_QUANTITY,
                    'description': f"Invalid value: {value}",
                    'action': f'replaced with default: {fix_strategy}'
                })
                row[field] = str(fix_strategy)
                valid_rows.append(row)
                continue

        valid_rows.append(row)

    return valid_rows, rejected_rows, issues


def check_date_range(rows, date_field, table_name, min_date='2024-01-01', max_date='2024-12-31'):
    """
    Validate that dates fall within the expected range.
    Catches future dates and out-of-range historical dates.

    Args:
        rows: list of dicts
        date_field: column name containing dates
        table_name: table name for reporting
        min_date: earliest valid date (string YYYY-MM-DD)
        max_date: latest valid date (string YYYY-MM-DD)

    Returns:
        tuple: (valid_rows, rejected_rows, issues)
    """
    valid_rows = []
    rejected_rows = []
    issues = []

    min_dt = datetime.strptime(min_date, '%Y-%m-%d')
    max_dt = datetime.strptime(max_date, '%Y-%m-%d')

    for i, row in enumerate(rows):
        date_str = row.get(date_field, '').strip()

        if not date_str:
            # Empty dates are allowed for some tables (e.g., delivery_date)
            valid_rows.append(row)
            continue

        try:
            dt = datetime.strptime(date_str, '%Y-%m-%d')
        except ValueError:
            issues.append({
                'table': table_name,
                'row': i + 1,
                'field': date_field,
                'issue_type': FUTURE_DATE,
                'description': f"Invalid date format: '{date_str}'",
                'action': 'rejected'
            })
            rejected_rows.append(row)
            continue

        if dt > max_dt:
            issues.append({
                'table': table_name,
                'row': i + 1,
                'field': date_field,
                'issue_type': FUTURE_DATE,
                'description': f"Future date detected: {date_str} (max allowed: {max_date})",
                'action': 'rejected'
            })
            rejected_rows.append(row)
        elif dt < min_dt:
            issues.append({
                'table': table_name,
                'row': i + 1,
                'field': date_field,
                'issue_type': FUTURE_DATE,
                'description': f"Date before valid range: {date_str} (min: {min_date})",
                'action': 'rejected'
            })
            rejected_rows.append(row)
        else:
            valid_rows.append(row)

    return valid_rows, rejected_rows, issues


def check_referential_integrity(rows, fk_field, valid_ids, table_name):
    """
    Validate that foreign key references point to existing records.

    Args:
        rows: list of dicts
        fk_field: column name of the foreign key
        valid_ids: set of valid IDs to check against
        table_name: table name for reporting

    Returns:
        tuple: (valid_rows, rejected_rows, issues)
    """
    valid_rows = []
    rejected_rows = []
    issues = []

    for i, row in enumerate(rows):
        try:
            fk_value = int(row[fk_field])
        except (ValueError, TypeError):
            issues.append({
                'table': table_name,
                'row': i + 1,
                'field': fk_field,
                'issue_type': INVALID_REFERENCE,
                'description': f"Non-integer FK value: '{row[fk_field]}'",
                'action': 'rejected'
            })
            rejected_rows.append(row)
            continue

        if fk_value not in valid_ids:
            issues.append({
                'table': table_name,
                'row': i + 1,
                'field': fk_field,
                'issue_type': INVALID_REFERENCE,
                'description': f"References non-existent {fk_field}={fk_value}",
                'action': 'rejected'
            })
            rejected_rows.append(row)
        else:
            valid_rows.append(row)

    return valid_rows, rejected_rows, issues


def normalize_phone(rows, phone_field, table_name):
    """
    Normalize phone numbers to a consistent 10-digit format.
    Strips prefixes like '+91-', '91', '0', etc.

    Args:
        rows: list of dicts
        phone_field: column name for phone numbers
        table_name: table name for reporting

    Returns:
        tuple: (rows_with_fixes, issues)
    """
    issues = []

    for i, row in enumerate(rows):
        original = row.get(phone_field, '').strip()
        if not original:
            continue

        # Remove common prefixes and separators
        cleaned = original.replace('+91-', '').replace('+91', '')
        cleaned = cleaned.replace('-', '').replace(' ', '')

        # Remove leading '91' if number becomes > 10 digits
        if len(cleaned) == 12 and cleaned.startswith('91'):
            cleaned = cleaned[2:]
        # Remove leading '0'
        elif len(cleaned) == 11 and cleaned.startswith('0'):
            cleaned = cleaned[1:]

        if cleaned != original:
            issues.append({
                'table': table_name,
                'row': i + 1,
                'field': phone_field,
                'issue_type': FORMAT_INCONSISTENCY,
                'description': f"Inconsistent phone format: '{original}'",
                'action': f"normalized to: '{cleaned}'"
            })
            row[phone_field] = cleaned

    return rows, issues


def validate_total_amount(rows, qty_field, price_field, total_field, table_name):
    """
    Verify that total_amount = quantity_sold * unit_price.
    Recalculates if mismatched.

    Args:
        rows: list of dicts
        qty_field, price_field, total_field: column names
        table_name: table name for reporting

    Returns:
        tuple: (rows_with_fixes, issues)
    """
    issues = []

    for i, row in enumerate(rows):
        try:
            qty = int(row[qty_field])
            price = float(row[price_field])
            total = float(row[total_field])
            expected = round(qty * price, 2)

            if abs(total - expected) > 0.01:
                issues.append({
                    'table': table_name,
                    'row': i + 1,
                    'field': total_field,
                    'issue_type': INVALID_TOTAL,
                    'description': f"total_amount={total} != qty({qty}) x price({price}) = {expected}",
                    'action': f'recalculated to {expected}'
                })
                row[total_field] = str(expected)
        except (ValueError, TypeError):
            pass  # Other validators handle non-numeric issues

    return rows, issues


# ============================================================================
# Summary Helper
# ============================================================================

def summarize_issues(issues):
    """
    Generate a summary of all issues by type and table.

    Returns:
        dict with counts by issue_type and by table
    """
    by_type = {}
    by_table = {}

    for issue in issues:
        t = issue['issue_type']
        tbl = issue['table']

        by_type[t] = by_type.get(t, 0) + 1
        by_table[tbl] = by_table.get(tbl, 0) + 1

    return {
        'total': len(issues),
        'by_type': by_type,
        'by_table': by_table
    }
