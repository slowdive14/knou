

def test_sheet_header_is_not_a_continuation():
    """과목 첫 쪽 오른쪽 단 위의 학과·학번 표를 앞 문항에 붙였다(알고리즘 2019-1 9번)."""
    import exam_regrade as rg
    w, h = 729.0, 1032.0
    left = {1: (30, 215, 350, 260), 9: (30, 900, 350, 980)}
    page2 = {"q": {16: (30, 55, 350, 120), 17: (30, 130, 350, 200)}, "shared": []}
    head = {0: {"q": {**left, 10: (370, 125, 700, 200)}, "shared": []}, 1: page2}
    assert rg.continuation(9, head, 0, w, h) is None
    real = {0: {"q": {**left, 10: (370, 300, 700, 380)}, "shared": []}, 1: page2}
    pg, box = rg.continuation(9, real, 0, w, h)          # 정말 넘어온 것은 머리글 아래만
    assert pg == 0 and box[1] > 0.1 * h and box[3] < 300
