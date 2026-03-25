from app.indicators import annualized_yield, pct_change, zscore


def test_pct_change() -> None:
    assert pct_change(0.30, 0.20) == 50.0


def test_annualized_yield() -> None:
    assert round(annualized_yield(0.02, 30), 4) == 0.2433


def test_zscore() -> None:
    result = zscore(0.4, [0.2, 0.22, 0.23, 0.25])
    assert result is not None
    assert result > 2.0
