import os
import unittest
from unittest.mock import patch

from services.supabase_client import get_supabase_client


class SupabaseClientTests(unittest.TestCase):
    def setUp(self):
        _clear_client_cache()

    def tearDown(self):
        _clear_client_cache()

    @patch("services.supabase_client.create_client")
    @patch("services.supabase_client._streamlit_secrets", return_value={})
    def test_prefers_injected_credentials_and_normalizes_url(self, _secrets, create_client_mock):
        expected_client = object()
        create_client_mock.return_value = expected_client
        with patch.dict(os.environ, {}, clear=True):
            client = get_supabase_client(
                " https://example.supabase.co/rest/v1 ",
                " injected-key ",
            )

        self.assertIs(client, expected_client)
        create_client_mock.assert_called_once_with(
            "https://example.supabase.co", "injected-key"
        )

    @patch("services.supabase_client.create_client")
    @patch("services.supabase_client._streamlit_secrets", return_value={})
    def test_falls_back_to_environment_credentials(self, _secrets, create_client_mock):
        expected_client = object()
        create_client_mock.return_value = expected_client
        environment = {
            "SUPABASE_URL": "https://environment.supabase.co/project",
            "SUPABASE_ANON_KEY": "environment-key",
        }
        with patch.dict(os.environ, environment, clear=True):
            client = get_supabase_client()

        self.assertIs(client, expected_client)
        create_client_mock.assert_called_once_with(
            "https://environment.supabase.co", "environment-key"
        )


def _clear_client_cache():
    clear = getattr(get_supabase_client, "clear", None)
    if clear:
        clear()


if __name__ == "__main__":
    unittest.main()