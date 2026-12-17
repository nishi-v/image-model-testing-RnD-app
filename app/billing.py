"""Read actual fal billing events; never submit inference requests."""
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def fetch_request_billing(request_id, key, time_utc):
    checked = datetime.now(timezone.utc).isoformat()
    base = {'checked_at': checked, 'request_id': request_id, 'currency': 'USD'}
    if not key:
        return {**base, 'status': 'unavailable', 'message': 'Configure FAL_BILLING_KEY in server secrets.'}
    try:
        start = datetime.fromisoformat(time_utc.replace('Z', '+00:00')) - timedelta(hours=1)
        params = {'request_id': request_id, 'start': start.isoformat(), 'limit': 100}
        events = []
        cursors = set()
        for _ in range(20):
            request = Request('https://api.fal.ai/v1/models/billing-events?' + urlencode(params),
                              headers={'Authorization': 'Key ' + key})
            with urlopen(request, timeout=10) as response:
                data = json.load(response)
            events.extend(row for row in data.get('billing_events', []) if row.get('request_id') == request_id)
            if not data.get('has_more'):
                break
            cursor = data.get('next_cursor')
            if not cursor or cursor in cursors:
                raise ValueError('Incomplete pagination')
            cursors.add(cursor)
            params['cursor'] = cursor
        else:
            raise ValueError('Incomplete pagination')
        if not events:
            return {**base, 'status': 'pending', 'message': 'No billing event available yet. Refresh billing later.'}
        totals = {}
        for field in ('cost_subtotal', 'cost_discount', 'cost_total'):
            values = []
            for row in events:
                value = row.get(field)
                if value is None and field == 'cost_total' and row.get('cost_estimate_nano_usd') is not None:
                    value = Decimal(str(row['cost_estimate_nano_usd'])) / Decimal(1_000_000_000)
                if value is None:
                    break
                amount = Decimal(str(value))
                if not amount.is_finite():
                    raise ValueError('Invalid amount')
                values.append(amount)
            totals[field] = str(sum(values, Decimal(0))) if len(values) == len(events) else None
        fields = ('request_id', 'endpoint_id', 'timestamp', 'quantity', 'output_units', 'unit',
                  'unit_price', 'percent_discount', 'cost_subtotal', 'cost_discount', 'cost_total')
        return {**base, 'status': 'available' if totals['cost_total'] is not None else 'pending',
                **totals, 'events': [{k: row[k] for k in fields if k in row} for row in events]}
    except HTTPError as exc:
        message = ('Billing access denied. Set FAL_BILLING_KEY to a key with BILLING permissions.'
                   if exc.code in (401, 403) else f'Billing lookup unavailable (HTTP {exc.code}). Retry later.')
    except Exception:
        message = 'Billing lookup unavailable. Retry later.'
    return {**base, 'status': 'unavailable', 'message': message}
