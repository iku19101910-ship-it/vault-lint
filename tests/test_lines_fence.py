import pytest

from vault_lint.vault.lines import assert_fences_closed


def test_even_fences_pass():
    assert_fences_closed("a\n```\ncode\n```\nb\n")
    assert_fences_closed("no fences\n")


def test_odd_fences_raise():
    with pytest.raises(ValueError, match="閉じていません"):
        assert_fences_closed("a\n```\ncode\n")
