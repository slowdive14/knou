

def test_window_modes():
    import recon
    assert recon.window_mode(True, visible=True) == "visible"
    assert recon.window_mode(False, visible=False) == "headless"
    assert recon.window_mode(True, visible=False) == "offscreen"
    assert recon.launch_args("headless")["headless"] is True
    off = recon.launch_args("offscreen")
    assert off["headless"] is False and recon.OFFSCREEN_POS in off["args"]
    assert "--start-maximized" not in off["args"]
