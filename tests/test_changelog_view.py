from unittest.mock import MagicMock, patch

from services.changelog_data import CHANGELOG_ENTRIES, obter_novidades, tem_novidades_recentes
from ui import changelog_view, shared_ui


def test_changelog_data_entries_and_filters():
    assert len(CHANGELOG_ENTRIES) >= 3
    assert tem_novidades_recentes() is True
    filtrados = obter_novidades("Elos & Ranking PvM")
    assert len(filtrados) >= 1
    assert all(item["categoria"] == "Elos & Ranking PvM" for item in filtrados)


def test_top_header_renders_novidades_first_with_new_balloon():
    html_capturado = []
    with patch.object(shared_ui, "render_html", side_effect=html_capturado.append):
        shared_ui.renderizar_barra_topo_destaque("inicio")

    assert len(html_capturado) == 1
    topo = html_capturado[0]
    assert "?page=novidades" in topo
    assert "tt-new-balloon" in topo
    assert "NEW" in topo
    assert topo.index("Novidades") < topo.index("Ranking de Classes") < topo.index("Calabouços")


def test_home_summary_renders_before_and_after_highlights():
    html_capturado = []
    col_a, col_b = MagicMock(), MagicMock()
    with (
        patch.object(changelog_view, "render_html", side_effect=html_capturado.append),
        patch.object(changelog_view.st, "divider"),
        patch.object(changelog_view.st, "columns", return_value=[col_a, col_b]),
        patch.object(changelog_view.st, "button", return_value=False),
    ):
        changelog_view.renderizar_resumo_novidades_home()

    junto = "\n".join(html_capturado)
    assert "Novidades" in junto
    assert "Antes:" in junto
    assert "Hoje:" in junto