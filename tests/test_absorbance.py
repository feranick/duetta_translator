"""absorbance.py against EzSpec's own run (Sample A_AbsTSpec_2026-12-16T10-47-13: Signals.ezspec_data, its result)."""
import pytest

from duetta_translator import absorbance

DARK = {"ref_ua": 0.0081390151754021645, "abs_ua": 0.006908908486366272}
# nm: sample ref, sample abs, blank ref, blank abs, EzSpec's A
EZSPEC = {300.0: (0.52483344078063965, 0.12853926420211792, 0.52690857648849487, 0.14365075528621674,
                  0.049118754330977843),
          440.0: (1.1156305074691772, 0.90196776390075684, 1.1208474636077881, 0.8255845308303833,
                  -0.0407807219077284),
          698.0: (0.42166420817375183, 0.40271848440170288, 0.42382019758224487, 0.3760170042514801,
                  -0.032591117905106645),
          800.0: (0.24463336169719696, 0.27455273270606995, 0.24627281725406647, 0.25517845153808594,
                  -0.035634064542386566)}


def test_as_ezspec_computes_it():
    sample = [{"nm": nm, "ref_ua": v[0], "abs_ua": v[1]} for nm, v in EZSPEC.items()]
    blank = [{"nm": nm, "ref_ua": v[2], "abs_ua": v[3]} for nm, v in EZSPEC.items()]
    out = absorbance.spectrum(sample, blank, DARK)
    assert [p["nm"] for p in out] == list(EZSPEC)
    for p in out:
        assert p["A"] == pytest.approx(EZSPEC[p["nm"]][4], abs=1e-12)


def test_a_reading_at_the_dark_gives_no_absorbance():
    out = absorbance.spectrum([{"nm": 300.0, "ref_ua": 0.5, "abs_ua": DARK["abs_ua"]}],
                              [{"nm": 300.0, "ref_ua": 0.5, "abs_ua": 0.1}], DARK)
    assert out[0]["A"] is None and "no absorbance" in out[0]["why"]


def test_only_wavelengths_in_both():
    out = absorbance.spectrum([{"nm": 300.0, "ref_ua": 0.5, "abs_ua": 0.1}, {"nm": 302.0, "ref_ua": 0.5, "abs_ua": 0.1}],
                              [{"nm": 302.0, "ref_ua": 0.5, "abs_ua": 0.1}], DARK)
    assert [p["nm"] for p in out] == [302.0] and out[0]["A"] == pytest.approx(0.0)


def test_dark_blank_reference_point_does_not_abort_spectrum():
    blank_dark = {"ref_ua": 0.01, "abs_ua": 0.005}
    sample = [{"nm": 260.0, "ref_ua": 0.5, "abs_ua": 0.2}, {"nm": 500.0, "ref_ua": 0.5, "abs_ua": 0.2}]
    blank = [{"nm": 260.0, "ref_ua": 0.01, "abs_ua": 0.2}, {"nm": 500.0, "ref_ua": 0.5, "abs_ua": 0.2}]
    out = absorbance.spectrum(sample, blank, DARK, blank_dark=blank_dark, keep_missing=True)
    assert out[0]["nm"] == 260.0 and out[0]["A"] is None and "no absorbance" in out[0]["why"]
    assert out[1]["nm"] == 500.0 and out[1]["A"] is not None
