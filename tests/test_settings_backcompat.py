"""#102 — config back-compat after retiring the exporter dialog's DUT-filter
settings. Old config files on disk still carry the retired keys; the
settings model must ignore them (pydantic extra-ignore) and load defaults
for everything else, so an upgrade never breaks startup."""

import pytest

from deps.SharedSrc import GeneralConfig, SettingParams

# the six keys the retired exporter-dialog writers used to produce,
# by their config-file aliases (SharedSrc GeneralConfig Field aliases)
RETIRED_KEYS = {
    "Hide Remeasured": False,
    "Keep All Runs": True,
    "Match Wafer XY": True,
    "DUT Result Filter": "pass_only",
    "Exclude Aborted": True,
    "Export Manual Exclusions": False,
}


def test_model_ignores_retired_keys_and_keeps_the_rest():
    params = SettingParams(gen={"Language": "English", **RETIRED_KEYS})
    # retired keys neither load nor leak
    for name in (
        "hide_remeasured",
        "keep_all_runs",
        "match_wafer_xy",
        "result_filter",
        "exclude_aborted",
        "export_manual_exclusions",
    ):
        assert not hasattr(params.gen, name)
    assert params.gen.language == "English"


def test_retired_fields_no_longer_exist_on_the_model():
    for name in (
        "hide_remeasured",
        "keep_all_runs",
        "match_wafer_xy",
        "result_filter",
        "exclude_aborted",
        "export_manual_exclusions",
    ):
        assert name not in GeneralConfig.model_fields


@pytest.mark.parametrize(
    "name,alias",
    [
        ("modern_export", "Modern Export"),
        ("split_temperature", "Split Temperature"),
        ("part_id_temp_regex", "Part-ID Temp Regex"),
    ],
)
def test_kept_fields_survive(name, alias):
    assert alias in SettingParams().gen.model_dump(by_alias=True)
