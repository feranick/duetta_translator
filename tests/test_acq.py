"""acq.py: duettat's sets are EzSpec's own (EzSpec.log of the absorbance run, 2026-12-16 10:47, 300-800 nm, 2 nm,
0.05 s, 5 nm; planning.md section 1)."""
import pytest

from duetta_translator import acq

EZSPEC_SAMPLE = [   # method index 0, as EzSpec.log printed it
    ["ACQ_PID_METHOD_INDEX(0x0),0", "ACQ_PID_EXC_MONO(0x1),800", "ACQ_PID_EXC_SLIT(0x2),5", "ACQ_PID_EXC_POL(0x5),Open",
     "ACQ_PID_EMI_POL_1(0x6),Open", "ACQ_PID_EMI_FW_1(0x9),Open", "ACQ_PID_SCAN_COUNT(0xf),51",
     "ACQ_PID_WL_STEP(0x11),2", "ACQ_PID_INTG_TIME(0x12),50000", "ACQ_PID_ORDERSORT_ZONE(0x13),0",
     "ACQ_PID_COL_CCD(0x80),0", "ACQ_PID_COL_REF(0x81),1", "ACQ_PID_COL_TRANS(0x82),1", "ACQ_PID_COL_AUX(0x83),0",
     "ACQ_PID_COL_TEMP(0x84),0", "ACQ_PID_COL_PROBE(0x85),0", "ACQ_PID_COL_SETPOINT(0x86),0",
     "ACQ_PID_ENABLE_TRIGIN(0x87),1", "ACQ_PID_TEMP_TYPE(0x89),5", "ACQ_PID_ACQ_STARTMODE(0x9a),1",
     "ACQ_PID_ACQ_AVG_MODE(0x9b),0", "ACQ_PID_ACQ_AVG_COUNT(0x9c),1", "ACQ_PID_REPEAT_TIME(0x9d),0",
     "ACQ_PID_REPEAT_COUNT(0x9e),1", "ACQ_PID_INTERVAL_TIME(0x9f),0", "ACQ_PID_STIRRER_ON(0xa1),0",
     "ACQ_PID_SHUTTER_MODE(0xa3),Auto", "ACQ_PID_AUX_MODE(0xa4),1", "ACQ_PID_ENABLE_EVENTS(0xa7),0"],
    ["ACQ_PID_METHOD_INDEX(0x0),0", "ACQ_PID_EXC_MONO(0x1),698", "ACQ_PID_SCAN_COUNT(0xf),130",
     "ACQ_PID_WL_STEP(0x11),2", "ACQ_PID_INTG_TIME(0x12),50000", "ACQ_PID_ORDERSORT_ZONE(0x13),1",
     "ACQ_PID_REPEAT_TIME(0x9d),0", "ACQ_PID_REPEAT_COUNT(0x9e),1", "ACQ_PID_INTERVAL_TIME(0x9f),0"],
    ["ACQ_PID_METHOD_INDEX(0x0),0", "ACQ_PID_EXC_MONO(0x1),438", "ACQ_PID_SCAN_COUNT(0xf),70",
     "ACQ_PID_WL_STEP(0x11),2", "ACQ_PID_INTG_TIME(0x12),50000", "ACQ_PID_ORDERSORT_ZONE(0x13),2",
     "ACQ_PID_REPEAT_TIME(0x9d),0", "ACQ_PID_REPEAT_COUNT(0x9e),1", "ACQ_PID_INTERVAL_TIME(0x9f),0"],
]
EZSPEC_DARK = ["ACQ_PID_METHOD_INDEX(0x0),1", "ACQ_PID_EXC_MONO(0x1),180", "ACQ_PID_EXC_SLIT(0x2),5",
               "ACQ_PID_EXC_POL(0x5),Open", "ACQ_PID_EMI_POL_1(0x6),Open", "ACQ_PID_EMI_FW_1(0x9),Open",
               "ACQ_PID_EXC_SHUTTER(0xb),Open", "ACQ_PID_EMI_SHUTTER_1(0xc),Closed", "ACQ_PID_SCAN_COUNT(0xf),1",
               "ACQ_PID_WL_STEP(0x11),1", "ACQ_PID_INTG_TIME(0x12),50000", "ACQ_PID_ORDERSORT_ZONE(0x13),2",
               "ACQ_PID_COL_CCD(0x80),0", "ACQ_PID_COL_REF(0x81),1", "ACQ_PID_COL_TRANS(0x82),1",
               "ACQ_PID_COL_AUX(0x83),0", "ACQ_PID_COL_TEMP(0x84),0", "ACQ_PID_COL_PROBE(0x85),0",
               "ACQ_PID_COL_SETPOINT(0x86),0", "ACQ_PID_ENABLE_TRIGIN(0x87),1", "ACQ_PID_TEMP_TYPE(0x89),5",
               "ACQ_PID_ACQ_STARTMODE(0x9a),1", "ACQ_PID_ACQ_AVG_MODE(0x9b),0", "ACQ_PID_ACQ_AVG_COUNT(0x9c),1",
               "ACQ_PID_REPEAT_TIME(0x9d),0", "ACQ_PID_REPEAT_COUNT(0x9e),1", "ACQ_PID_INTERVAL_TIME(0x9f),0",
               "ACQ_PID_STIRRER_ON(0xa1),0", "ACQ_PID_SHUTTER_MODE(0xa3),Manual", "ACQ_PID_AUX_MODE(0xa4),1",
               "ACQ_PID_ENABLE_EVENTS(0xa7),0"]


def test_the_sample_phase_is_ezspec_s_own():
    sets = acq.absorbance_sets(300, 800, 2, 0.05, 5, method_index=0)
    assert [acq.ezspec_lines(s) for s in sets] == EZSPEC_SAMPLE


def test_the_blank_phase_differs_only_by_its_index():
    blank = acq.absorbance_sets(300, 800, 2, 0.05, 5, method_index=2)
    assert [[ln.replace("METHOD_INDEX(0x0),2", "METHOD_INDEX(0x0),0") for ln in acq.ezspec_lines(s)] for s in blank] \
        == EZSPEC_SAMPLE


def test_the_dark_phase_is_ezspec_s_own():
    assert acq.ezspec_lines(acq.dark_set(0.05, 5)) == EZSPEC_DARK


def test_the_slide_runs_zones():
    # 2026-03-06, 250-1000 nm, 2 nm, 1 nm band pass: 151, 130, 95 points, from 1000, 698, 438 nm
    sets = acq.absorbance_sets(250, 1000, 2, 0.05, 1)
    assert [(s["EXC_MONO"], s["SCAN_COUNT"], s["ORDERSORT_ZONE"]) for s in sets] == [(1000, 151, 0), (698, 130, 1),
                                                                                      (438, 95, 2)]


def test_a_range_within_one_zone_is_one_set():
    sets = acq.absorbance_sets(450, 650, 1, 0.1, 2)
    assert len(sets) == 1 and sets[0]["ORDERSORT_ZONE"] == 1 and sets[0]["SCAN_COUNT"] == 201


def test_the_command_line_is_ibl_s_format():
    line = acq.command(acq.absorbance_sets(300, 800, 2, 0.05, 5)[1])
    assert line == "inst_appendAcqSet 0,0,1,698,15,130,17,2,18,50000,19,1,157,0,158,1,159,0,"


@pytest.mark.parametrize("bad", [dict(start=800, end=300), dict(bandpass=4), dict(bandpass=True), dict(step=0)])
def test_refusals(bad):
    args = dict(start=300, end=800, step=2, integration_s=0.05, bandpass=5) | bad
    with pytest.raises(ValueError):
        acq.absorbance_sets(**args)


def test_bandpass_rejects_booleans_and_dark_set_checks():
    for bad in (True, False, 4):
        with pytest.raises(ValueError):
            acq.fluorescence_sets(500, 500, 1, 0.05, bad, 5)
        with pytest.raises(ValueError):
            acq.dark_set(0.05, bad)
        with pytest.raises(ValueError):
            acq.dark_set(0.05, 5, em_bandpass=bad)
    assert acq.dark_set(0.05, 5.0, em_bandpass=5.0)["EXC_SLIT"] == 5
