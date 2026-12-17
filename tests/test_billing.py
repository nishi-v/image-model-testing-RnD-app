import io
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from app.billing import fetch_request_billing


class BillingTests(unittest.TestCase):
    def fetch(self):
        return fetch_request_billing('req-1', 'secret-test', '2026-12-17T00:00:00+00:00')

    @patch('app.billing.urlopen')
    def test_pages_and_exact_request_match(self, open_url):
        open_url.side_effect = [
            io.BytesIO(json.dumps({'billing_events': [
                {'request_id': 'req-1', 'cost_total': '0.03'},
                {'request_id': 'other', 'cost_total': '99'}],
                'has_more': True, 'next_cursor': 'next'}).encode()),
            io.BytesIO(json.dumps({'billing_events': [
                {'request_id': 'req-1', 'cost_total': '0.02'}]}).encode())]
        result = self.fetch()
        self.assertEqual(result['cost_total'], '0.05')
        self.assertEqual(result['status'], 'available')
        self.assertIn('request_id=req-1', open_url.call_args.args[0].full_url)
        self.assertNotIn('secret-test', json.dumps(result))

    @patch('app.billing.urlopen')
    def test_pending_is_not_zero(self, open_url):
        open_url.return_value = io.BytesIO(b'{"billing_events": []}')
        result = self.fetch()
        self.assertEqual(result['status'], 'pending')
        self.assertNotIn('cost_total', result)

    @patch('app.billing.urlopen')
    def test_permission_error_is_safe(self, open_url):
        open_url.side_effect = HTTPError('url', 403, 'secret-test', {}, None)
        result = self.fetch()
        self.assertEqual(result['status'], 'unavailable')
        self.assertNotIn('secret-test', json.dumps(result))

    @patch('app.billing.urlopen')
    def test_missing_key_makes_no_request(self, open_url):
        result = fetch_request_billing('id', '', 'unused')
        open_url.assert_not_called()
        self.assertEqual(result['status'], 'unavailable')
