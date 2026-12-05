import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, MagicMock
from dingdong.qwen_dialogue import QwenDialogue
from dingdong.knowledge import UNAVAILABLE


class QwenTests(unittest.TestCase):
    def make_client(self, directory):
        root = Path(directory)
        (root / 'prompt.md').write_text('用上海话回答', encoding='utf-8')
        (root / 'config.json').write_text(json.dumps(dict(model='qwen-plus',
            base_url='https://example.com/v1', api_key_env='TEST_QWEN_KEY',
            key_file=str(root / 'missing.key'), prompt_file='prompt.md')))
        return QwenDialogue(root, root / 'config.json')

    @patch.dict('os.environ', {'TEST_QWEN_KEY': 'test-only'})
    @patch('dingdong.qwen_dialogue.urlopen')
    def test_payload_history_and_failure(self, call):
        with tempfile.TemporaryDirectory() as directory:
            client = self.make_client(directory)
            response = MagicMock()
            response.read.return_value = json.dumps({'choices': [{'finish_reason': 'stop',
                'message': {'content': '哈喽呀！'}}]}).encode()
            call.return_value.__enter__.return_value = response
            for _ in range(8):
                self.assertEqual(client.answer(None, '逛动物园')[0], '哈喽呀！')
            self.assertEqual(len(client.history), 12)
            payload = json.loads(call.call_args.args[0].data)
            self.assertFalse(payload['enable_thinking'])
            self.assertEqual(payload['messages'][0]['content'], '用上海话回答')
            response.read.return_value = b'{}'
            self.assertEqual(client.answer(None, '你好'), (UNAVAILABLE, ''))
            self.assertEqual(len(client.history), 12)

    @patch.dict('os.environ', {'TEST_QWEN_KEY': ''})
    @patch('dingdong.qwen_dialogue.urlopen')
    def test_missing_key_does_not_request(self, call):
        with tempfile.TemporaryDirectory() as directory:
            self.assertIn('API Key', self.make_client(directory).answer(None, '你好')[0])
            call.assert_not_called()
