from ingestion.log_parser import VARIANTS, normalize_message, parse_log


def test_quoted_names_are_masked():
    assert normalize_message("No module named 'dali_ctl'") == normalize_message("No module named 'tests.common'")


def test_error_norm_makes_the_same_kind_of_failure_identical():
    a = parse_log("E   ModuleNotFoundError: No module named 'dali_ctl'").to_search_text("error_norm")
    b = parse_log("E   ModuleNotFoundError: No module named 'tests.common'").to_search_text("error_norm")
    assert a == b
    assert "ModuleNotFoundError" in a


def test_variant_is_registered():
    assert "error_norm" in VARIANTS