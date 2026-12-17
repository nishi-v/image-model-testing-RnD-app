import io
import unittest
from PIL import Image
from app.prompts.prompt_loader import fetch_prompt
from app.vto_backend import image_size, make_payload, estimate

class BackendTests(unittest.TestCase):
    def setUp(self):
        image = Image.new('RGB', (800, 1200))
        out = io.BytesIO(); image.save(out, format='PNG'); self.person = out.getvalue()

    def test_women_front_prompt_builds(self):
        result = fetch_prompt('women', 'front', ['front_1', 'back_1', 'side_1'])
        self.assertIn('IMAGE 1', result)
        self.assertIn('IMAGE 2', result)

    def test_seedream_minimum_area_and_cap(self):
        size = image_size(self.person, '1K', 'seedream')
        self.assertGreaterEqual(size['width'] * size['height'], 921600)
        self.assertLessEqual(max(size.values()), 2048)

    def test_payloads_use_original_prompt_and_order(self):
        prompt = 'EXACT prompt'; urls = ['person', 'front', 'back', 'side']
        size = image_size(self.person, '1K', 'gpt')
        gpt = make_payload('gpt', prompt, urls, '1K', size, {'quality':'medium','reasoning_effort':'high','output_format':'png'})
        self.assertEqual(gpt['prompt'], prompt); self.assertEqual(gpt['image_urls'], urls)

    def test_cost_is_not_invented(self):
        size = image_size(self.person, '2K', 'seedream')
        self.assertAlmostEqual(estimate('seedream', '2K', 4, size, {}), .1005)
        self.assertIsNone(estimate('gpt', '2K', 4, size, {}))

if __name__ == '__main__': unittest.main()

class WorkflowTests(unittest.TestCase):
    def test_generation_calls_fal_with_ordered_images_and_collects_result(self):
        from unittest.mock import patch
        from contextlib import closing
        from main import run_generation
        image = Image.new('RGB', (800, 1200), 'red')
        output = io.BytesIO(); image.save(output, format='PNG'); data = output.getvalue()
        class Handle:
            request_id = 'test-request'
            def get(self): return {'images': [{'url': 'https://example.test/image.png'}], 'usage': {'input_tokens': 42}}
            def status(self):
                from types import SimpleNamespace
                return SimpleNamespace(metrics={'inference_time': 1.2})
        options = {'quality':'medium', 'reasoning_effort':'high', 'output_format':'png'}
        with patch('main.fal_client.upload', side_effect=['person-url','front-url','back-url','side-url']), \
             patch('main.fal_client.submit', return_value=Handle()) as submit, \
             patch('main.urlopen', return_value=closing(io.BytesIO(data))):
            run = run_generation('GPT Image 2.6 Sunburst',
                                 ['front_1','back_1','side_1'], data, [data,data,data],
                                 'original prompt', '1K', options, 1)
        args = submit.call_args.kwargs['arguments']
        self.assertEqual(args['image_urls'], ['person-url','front-url','back-url','side-url'])
        self.assertEqual(args['prompt'], 'original prompt')
        self.assertEqual(run['usage'], {'input_tokens': 42})
        self.assertEqual(run['queue_metrics'], {'inference_time': 1.2})
        self.assertEqual(run['provider_response']['usage'], {'input_tokens': 42})
        self.assertEqual(run['request_id'], 'test-request')
        self.assertEqual(run['image'], data)

class CatalogTests(unittest.TestCase):
    def test_catalog_views_and_attributes(self):
        from app.catalog import load_catalog, user_images
        products = {item['name']: item for item in load_catalog()}
        self.assertEqual(len(user_images()), 16)
        self.assertIn('Aaliyah Lehenga Set', products)
        self.assertEqual(list(products['Aaliyah Lehenga Set']['images']), ['front_1', 'back_1', 'side_1', 'top_closeup'])
        self.assertTrue(products['Aaliyah Lehenga Set']['attributes']['components'])
        self.assertNotIn('components', products['Haritha Anarkali Set']['attributes'])

class TentativePriceTests(unittest.TestCase):
    def test_cost_includes_seedream_input_images(self):
        from app.pricing import tentative_price
        value, explanation = tentative_price('seedream', '2K', 5, {'width': 2048, 'height': 2048}, {})
        self.assertAlmostEqual(value, .1125)
        self.assertIn('5 input', explanation)

    def test_gpt_only_reports_published_exact_output_price(self):
        from app.pricing import tentative_price
        price, description = tentative_price('gpt', '1K', 4, {'width': 1024, 'height': 1024}, {'quality': 'medium'})
        self.assertEqual(price, .04347)
        self.assertIn('Output image only', description)
        price, _ = tentative_price('gpt', '1K', 4, {'width': 800, 'height': 1024}, {'quality': 'medium'})
        self.assertIsNone(price)

class ColourPromptTests(unittest.TestCase):
    def test_disabled_colour_change_does_not_send_selected_colour(self):
        from app.prompt_service import build_prompt
        slots = ['front_1', 'back_1', 'side_1']
        product = {'components': 'Lehenga, Blouse'}
        enabled = build_prompt(slots, [('Lehenga', '#123456')], product)
        disabled = build_prompt(slots, None, product)
        self.assertIn('#123456', enabled)
        self.assertNotIn('#123456', disabled)
        self.assertNotIn('COLOUR CHANGE (colour only', disabled)

class VertexWorkflowTests(unittest.TestCase):
    def test_vertex_uses_direct_provider_and_no_fal(self):
        from unittest.mock import patch
        from main import run_generation
        image = Image.new('RGB', (600, 900))
        output = io.BytesIO(); image.save(output, format='PNG'); data = output.getvalue()
        with patch('app.models.vertex.generate', return_value=(data, {'prompt_token_count': 123}, 'vertex-id', '2:3')) as generate, \
             patch('main.fal_client.submit') as submit, patch('main.fal_client.upload') as upload:
            run = run_generation('Nano Banana 3', ['front_1'], data, [data],
                                 'original prompt', '2K', {'thinking_level': 'minimal'}, 1,
                                 vertex_config={'credentials': {'project_id': 'test'}, 'project': 'test'})
        submit.assert_not_called(); upload.assert_not_called()
        self.assertEqual(generate.call_args.args[:3], ('original prompt', [data, data], '2K'))
        self.assertEqual(run['provider'], 'Vertex AI')
        self.assertEqual(run['usage']['prompt_token_count'], 123)
        self.assertEqual(run['settings']['thinking_level'], 'minimal')

class PromptExpansionTests(unittest.TestCase):
    def test_flux_adapters_force_expansion_off(self):
        from app.models import make_payload
        options = {'enable_prompt_expansion': True, 'safety_tolerance': 2, 'output_format': 'png'}
        for kind in ('flux31', 'flux3', 'klein'):
            payload = make_payload(kind, 'exact prompt', ['a', 'b'], '1K', {'width': 1024, 'height': 1024}, options)
            self.assertFalse(payload['enable_prompt_expansion'])
            self.assertEqual(payload['prompt'], 'exact prompt')

class GeminiCostTests(unittest.TestCase):
    def test_breakdown_uses_usage_and_cached_rates(self):
        from app.pricing import gemini_cost_breakdown
        result = gemini_cost_breakdown({'prompt_token_count': 1000, 'cached_content_token_count': 200,
            'candidates_token_count': 1120, 'thoughts_token_count': 100,
            'candidates_tokens_details': [{'modality': 'IMAGE', 'token_count': 1120}]})
        self.assertAlmostEqual(result['input_usd'], .00123)
        self.assertAlmostEqual(result['output_usd'], .0336)
        self.assertAlmostEqual(result['thinking_usd'], .00075)
        self.assertAlmostEqual(result['total_usd'], .03558)

    def test_missing_thinking_does_not_claim_total(self):
        from app.pricing import gemini_cost_breakdown
        result = gemini_cost_breakdown({'prompt_token_count': 100, 'candidates_token_count': 1120})
        self.assertIsNone(result['thinking_usd'])
        self.assertIsNone(result['total_usd'])
