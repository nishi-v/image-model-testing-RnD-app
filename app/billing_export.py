"""Export session generation billing without credentials, prompts or images."""
import csv
import io
import json

from app.response_details import cost_rows


def billing_csv(runs):
    fields = ['time_utc', 'request_id', 'provider', 'model', 'product', 'user',
              'resolution', 'settings', 'total_seconds', 'billing_status', 'cost_source',
              'billable_units', 'input_tokens', 'output_tokens', 'thinking_tokens',
              'total_tokens', 'input_usd', 'output_usd', 'thinking_usd', 'total_usd',
              'subtotal_usd', 'discount_usd', 'billing_checked_at']
    output = io.StringIO(newline='')
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    for run in runs:
        billing = run.get('billing') or {}
        vertex = run.get('provider') == 'Vertex AI'
        row = dict(time_utc=run.get('time_utc'), request_id=run.get('request_id'),
                   provider=run.get('provider', 'fal'), model=run.get('model'),
                   product=run.get('product_name'), user=run.get('user_name'),
                   resolution=run.get('resolution') or run.get('requested_size'),
                   settings=json.dumps(run.get('settings', {}), sort_keys=True),
                   total_seconds=run.get('total_seconds'),
                   billing_status='calculated' if vertex else billing.get('status', 'not_checked'),
                   cost_source='token-rate calculation' if vertex else
                       ('fal billing event' if billing.get('cost_total') is not None else 'provider response, if available'),
                   billable_units=run.get('fal_billable_units'),
                   subtotal_usd=billing.get('cost_subtotal'),
                   discount_usd=billing.get('cost_discount'),
                   billing_checked_at=billing.get('checked_at'))
        for component in cost_rows(run):
            name = component['Component'].lower()
            for suffix, column in [('tokens', 'Tokens'), ('usd', 'Cost (USD)')]:
                value = component[column]
                row[f'{name}_{suffix}'] = '' if value == 'Not returned' else value
        # Prevent spreadsheet formula execution in user-supplied labels.
        row = {key: "'" + value if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@'))
               else value for key, value in row.items()}
        writer.writerow(row)
    return output.getvalue().encode('utf-8-sig')
