import unittest
from unittest.mock import Mock, patch

from services.database import excluir_dados_usuario


class DatabaseDeletionTest(unittest.TestCase):
    @patch("services.database.get_supabase_client")
    def test_exclusao_invoca_rpc_com_identidade_da_sessao(self, get_client):
        client = Mock()
        rpc_builder = Mock()
        client.rpc.return_value = rpc_builder
        get_client.return_value = client

        deleted, message = excluir_dados_usuario({
            "id": "user-a",
            "access_token": "user-a-jwt",
        })

        self.assertTrue(deleted)
        self.assertIn("anonimizado", message)
        client.postgrest.auth.assert_called_once_with("user-a-jwt")
        client.rpc.assert_called_once_with(
            "delete_own_user_data",
            {"p_expected_user_id": "user-a"},
        )
        rpc_builder.execute.assert_called_once_with()
        client.table.assert_not_called()

    @patch("services.database.get_supabase_client")
    def test_exclusao_requer_sessao_autenticada(self, get_client):
        client = Mock()
        get_client.return_value = client

        deleted, message = excluir_dados_usuario({"id": "user-a"})

        self.assertFalse(deleted)
        self.assertIn("Sessão inválida", message)
        client.rpc.assert_not_called()
        client.table.assert_not_called()


if __name__ == "__main__":
    unittest.main()
