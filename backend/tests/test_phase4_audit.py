"""Phase 4 boundary checks. All provider operations are mocks, including retain."""
import json
import unittest
from unittest.mock import AsyncMock, patch
from app import main
from test_validity_gate import http


class AuditBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def test_provider_errors_do_not_disclose_exception_details(self):
        marker = 'AUDIT_FAKE_SECRET_DO_NOT_LOG'
        payload = dict(incident_id='INC-103', content='synthetic', candidate_action='diagnostic',
                       outcome='failed', actor='audit', ledger_ref='fake', verified_at='untrusted')
        for operation in ('setup', 'health', 'recall', 'reflect', 'retain'):
            with self.subTest(operation=operation):
                provider = AsyncMock()
                provider.arecall.return_value = {'results': []}
                provider.areflect.return_value = {'text': 'unverified'}
                provider.aget_version.return_value = {'api_version': 'mock'}
                if operation != 'setup':
                    getattr(provider, {'health':'aget_version', 'recall':'arecall',
                        'reflect':'areflect', 'retain':'aretain'}[operation]).side_effect = RuntimeError(marker)
                with patch.object(main, 'get_hindsight', **({'side_effect':RuntimeError(marker)}
                        if operation == 'setup' else {'return_value':provider})):
                    with self.assertLogs('aftermark', level='WARNING') as captured:
                        if operation == 'health':
                            status, result = await http('GET', '/memory/health')
                        elif operation == 'retain':
                            status, result = await http('POST', '/memory/retain', payload)
                        else:
                            status, result = await http('POST', '/incidents/INC-103/analyze',
                                                       {'mode':'memory_on', 'input_revision':1})
                            self.assertEqual(result['gate']['status'], 'blocked')
                            self.assertFalse(result['executed'])
                    self.assertEqual(status, 503 if operation in ('health', 'retain') else 200)
                    # Boolean assertion avoids printing the simulated secret in a failed log.
                    self.assertFalse(marker in json.dumps(result))
                    self.assertFalse(any(marker in line for line in captured.output),
                                     'Provider exception details leaked to application logs')

    async def test_health_is_not_recall_reflection_or_verification(self):
        provider = AsyncMock()
        provider.aget_version.return_value = {'api_version':'mock'}
        with patch.object(main, 'get_hindsight', return_value=provider):
            status, result = await http('GET', '/memory/health')
        self.assertEqual((status, result['status']), (200, 'connected'))
        provider.arecall.assert_not_called()
        provider.areflect.assert_not_called()
        provider.aretain.assert_not_called()
        hit = main.build_hit({'id':'mock', 'metadata':{'trust':'verified',
            'actor':'operator', 'verified_at':'claimed', 'ledger_ref':'claim'}}, 'mock')
        self.assertEqual(hit['trust'], 'unverified')
        self.assertIsNone(hit['verified_at'])
        self.assertEqual(hit['verification_basis'], 'untrusted_attestation')

    async def test_cors_preflight_actual_local_origins_and_rejection(self):
        for origin in ('http://localhost:5173', 'http://127.0.0.1:5173',
                       'http://localhost:5174', 'http://127.0.0.1:5174', 'https://untrusted.invalid'):
            with self.subTest(origin=origin):
                messages = []
                async def receive():
                    return {'type':'http.request', 'body':b'', 'more_body':False}
                async def send(message):
                    messages.append(message)
                await main.app({'type':'http', 'asgi':{'version':'3.0'}, 'http_version':'1.1',
                    'method':'OPTIONS', 'scheme':'http', 'path':'/incidents/INC-103/decisions',
                    'query_string':b'', 'root_path':'', 'headers':[
                        (b'origin', origin.encode()), (b'access-control-request-method', b'POST'),
                        (b'access-control-request-headers', b'content-type,idempotency-key')],
                    'client':('127.0.0.1',1000), 'server':('test',80)}, receive, send)
                start = next(m for m in messages if m['type']=='http.response.start')
                headers = dict(start['headers'])
                permitted = not origin.endswith('.invalid')
                self.assertEqual(start['status'], 200 if permitted else 400)
                self.assertEqual(headers.get(b'access-control-allow-origin'), origin.encode() if permitted else None)
