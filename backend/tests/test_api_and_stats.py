"""Comprehensive pytest suite for OquPulse deterministic engine and FastAPI endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient
import pytest

from app.main import app


@pytest.fixture(scope="module")
def _shared_client():
    with TestClient(app) as client:
        yield client


@pytest.fixture(autouse=True)
def reset_store_after_test(_shared_client: TestClient):
    _shared_client.post("/api/v1/dataset/reset")
    yield _shared_client
    _shared_client.post("/api/v1/dataset/reset")


def test_health_and_overview(reset_store_after_test: TestClient) -> None:
    client = reset_store_after_test
    h = client.get("/api/v1/health")
    assert h.status_code == 200
    h_data = h.json()
    assert h_data["status"] == "ok"
    assert h_data["students"] == 92
    assert h_data["rows"] == 460

    ov = client.get("/api/v1/overview?threshold=60")
    assert ov.status_code == 200
    data = ov.json()
    assert data["total_students"] == 92
    assert data["total_classes"] == 4
    assert data["total_review_hours"] == 10
    assert len(data["goals"]) == 5

    by_code = {g["goal_code"]: g for g in data["goals"]}
    assert by_code["5.1.2.16"]["status"] == "critical"
    assert 41.0 <= by_code["5.1.2.16"]["mastery_rate"] <= 47.0
    assert by_code["5.1.2.16"]["sample_size"] == 92
    assert by_code["5.1.2.17"]["status"] == "strong"
    assert by_code["5.1.2.17"]["mastery_rate"] >= 90.0
    assert by_code["5.1.2.18"]["at_risk_due_to_prereq"] is True


def test_compare_editions_simpson_and_fairmatch(reset_store_after_test: TestClient) -> None:
    client = reset_store_after_test
    res = client.get("/api/v1/compare-editions?goal_code=5.1.2.16&baseline_tol=5.0&threshold=60")
    assert res.status_code == 200
    data = res.json()

    # Unified primary metric (mean_gain): Edition_2 leads in both Naive and FairMatch
    assert data["naive_winner"] == "Edition_2"
    assert data["fair_match_winner"] == "Edition_2"
    # Same-metric mean_post reversal (Simpson's paradox): Naive Edition_1 (66.5 vs 62.4) -> FairMatch Edition_2 (65.5 vs 56.9)
    assert data["naive_post_winner"] == "Edition_1"
    assert data["fair_match_post_winner"] == "Edition_2"
    assert data["post_score_reversal_detected"] is True
    assert data["simpson_reversal_detected"] is True
    assert data["independent_classes_count"] == 2
    assert len(data["fair_match_pairs"]) == 1

    pair = data["fair_match_pairs"][0]
    assert pair["pair_id"] == "5Б_vs_5В"
    assert pair["language"] == "RU"
    assert pair["hours_equal"] is True
    assert pair["diff_gain"] > 5.0
    assert pair["diff_gain_ci_low"] > 0.0
    assert pair["p_value"] < 0.001
    assert "p < 0.001" in pair["explanation_ru"]
    assert "p=0.0000" not in pair["explanation_ru"]
    # Honest causal caveat: 1 class per edition cannot be "green" (teacher/class confounder)
    assert pair["traffic_light"] == "yellow"
    assert "эффект учителя" in pair["explanation_ru"]

    isolated = {c["class_name"]: c for c in data["isolated_classes"]}
    assert "5А" in isolated
    assert "no_baseline_pair" in isolated["5А"]["reason_codes"]
    assert "5Ә" in isolated
    assert isolated["5Ә"]["is_small_sample"] is True
    assert isolated["5Ә"]["n"] == 11
    assert isolated["5Ә"]["actual_hours"] == 3
    assert "small_sample" in isolated["5Ә"]["reason_codes"]

    assert len(data["loco_stress_test"]) == 4
    loco_by_drop = {r["dropped_class"]: r for r in data["loco_stress_test"]}
    assert loco_by_drop["5А"]["verdict_stable"] is True
    assert loco_by_drop["5Ә"]["verdict_stable"] is True


def test_rebalance_invariant_and_projection(reset_store_after_test: TestClient) -> None:
    client = reset_store_after_test
    res = client.post(
        "/api/v1/rebalance",
        json={"donor_goal": "5.1.2.17", "target_goal": "5.1.2.16", "hours_delta": 1, "threshold": 60},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["total_hours_before"] == 10
    assert data["total_hours_after"] == 10
    assert data["budget_invariant_ok"] is True

    by_code = {g["goal_code"]: g for g in data["goals_plan"]}
    assert by_code["5.1.2.16"]["hours_before"] == 1
    assert by_code["5.1.2.16"]["hours_after"] == 2
    assert by_code["5.1.2.16"]["mastery_diff"] >= 15.0
    assert by_code["5.1.2.16"]["students_gained"] >= 14
    assert by_code["5.1.2.17"]["hours_before"] == 3
    assert by_code["5.1.2.17"]["hours_after"] == 2
    assert by_code["5.1.2.17"]["mastery_after"] >= 85.0
    assert len(data["borderline_students"]) == by_code["5.1.2.16"]["students_gained"]
    assert data["deep_gap_count"] > 0
    sens = data["sensitivity"]
    assert sens is not None
    assert sens["alpha_low"] < sens["alpha_base"] < sens["alpha_high"]
    assert sens["mastery_low"] <= sens["mastery_base"] <= sens["mastery_high"]
    assert sens["students_low"] <= sens["students_base"] <= sens["students_high"]
    proj_by_cls = {c["class_name"]: c for c in data["target_class_projections"]}
    assert proj_by_cls["5В"]["mastery_after"] < 95.0

    # Budget violation must be rejected with HTTP 400
    bad = client.post(
        "/api/v1/rebalance",
        json={
            "custom_allocations": {
                "5.1.2.14": 2,
                "5.1.2.15": 2,
                "5.1.2.16": 3,
                "5.1.2.17": 3,
                "5.1.2.18": 2,
            },
            "threshold": 60,
        },
    )
    assert bad.status_code == 400


def test_ai_task_mapping_and_bilingual_pack(reset_store_after_test: TestClient) -> None:
    client = reset_store_after_test
    tasks = client.get("/api/v1/tasks")
    assert tasks.status_code == 200
    assert len(tasks.json()) == 10

    mapped = client.post(
        "/api/v1/ai/map-task",
        json={
            "task_text": "Сравните 7/12 и 5/8, предварительно приведя к НОЗ, а также смешанные числа 2 3/4 и 2 5/6.",
            "lang": "ru",
        },
    )
    assert mapped.status_code == 200
    m_data = mapped.json()
    assert m_data["goal_code"] == "5.1.2.16"
    assert m_data["modo_level"] in ("B", "C")

    # Regression: bare "и" must not match inside "вида"
    basic_reduce = client.post(
        "/api/v1/ai/map-task",
        json={"task_text": "Сократите дробь 12/18 до несократимого вида.", "lang": "ru"},
    )
    assert basic_reduce.status_code == 200
    assert basic_reduce.json()["goal_code"] == "5.1.2.14"
    assert basic_reduce.json()["modo_level"] == "A"

    for lang in ("ru", "kz"):
        pack = client.post(
            "/api/v1/ai/methodologist-pack",
            json={"lang": lang, "donor_goal": "5.1.2.17", "target_goal": "5.1.2.16", "hours_delta": 1},
        )
        assert pack.status_code == 200
        p_data = pack.json()
        assert p_data["lang"] == lang
        assert "399" in p_data["normative_header"]
        assert ("МОДО" in p_data["normative_header"]) or ("ББЖМ" in p_data["normative_header"])
        assert "5.1.2.16" in p_data["memo_summary"]
        assert len(p_data["lesson_stages"]) == 4
        assert p_data["verified_numbers"]["total_hours_after"] == 10
        if lang == "kz":
            assert all("Уровень" not in st["modo_level"] for st in p_data["lesson_stages"])


def test_dataset_preview_upload_and_reset(reset_store_after_test: TestClient) -> None:
    client = reset_store_after_test
    prev = client.get("/api/v1/dataset/preview?class_name=5Ә&goal_code=5.1.2.16")
    assert prev.status_code == 200
    assert prev.json()["total_matching_rows"] == 11

    dl = client.get("/api/v1/dataset/download")
    assert dl.status_code == 200
    assert "student_id,class_name" in dl.text

    # Reject malformed CSV
    bad_csv = b"col1,col2\n1,2\n"
    bad_up = client.post("/api/v1/dataset/upload", files={"file": ("bad.csv", bad_csv, "text/csv")})
    assert bad_up.status_code == 400

    # Upload modified valid CSV and verify recalculation
    valid_csv = dl.content.decode("utf-8-sig")
    up = client.post(
        "/api/v1/dataset/upload",
        files={"file": ("custom_modo.csv", valid_csv.encode("utf-8"), "text/csv")},
    )
    assert up.status_code == 200
    assert up.json()["rows"] == 460

    rst = client.post("/api/v1/dataset/reset")
    assert rst.status_code == 200
    assert client.get("/api/v1/health").json()["dataset_source"] == "synthetic_modo_5grade.csv"


def test_duplicate_student_goal_rejected(reset_store_after_test: TestClient) -> None:
    client = reset_store_after_test
    dup_csv = (
        "student_id,class_name,language,goal_code,textbook_edition,actual_hours,review_hours_plan,pre_score,post_score\n"
        "S1,5А,RU,5.1.2.16,Edition_1,4,1,50,60\n"
        "S1,5А,RU,5.1.2.16,Edition_1,4,1,52,62\n"
    ).encode("utf-8")
    res = client.post("/api/v1/dataset/upload", files={"file": ("dup.csv", dup_csv, "text/csv")})
    assert res.status_code == 400
    assert "Duplicate" in res.json()["detail"]


def test_off_topic_task_rejected_as_out_of_scope(reset_store_after_test: TestClient) -> None:
    client = reset_store_after_test
    res = client.post(
        "/api/v1/ai/map-task",
        json={"task_text": "Сколько ног у кошки и какая столица Франции?", "lang": "ru"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["goal_code"] == "OUT_OF_SCOPE"
    assert data["modo_level"] == "N/A"
    assert data["confidence"] == 0.0


def test_custom_kazakh_publishers_and_edition_1_winner_memo(reset_store_after_test: TestClient) -> None:
    client = reset_store_after_test
    # Build a valid 2-class RU dataset where publisher "Атамұра" (first alphabetically) clearly beats "Мектеп"
    # on goal 5.1.2.15 (no Simpson reversal), with 16 students per class.
    rows = [
        "student_id,class_name,language,goal_code,textbook_edition,actual_hours,review_hours_plan,pre_score,post_score"
    ]
    for i in range(1, 17):
        # Атамұра: pre ~48 -> post ~70 (gain ~+22 with realistic per-student variance)
        var_a = (i % 3) - 1
        var_m = ((i + 1) % 3) - 1
        rows.append(f"A_{i:02d},5А,RU,5.1.2.15,Атамұра,3,2,{46.0 + (i % 5)},{68.0 + (i % 5) + var_a}")
        rows.append(f"A_{i:02d},5А,RU,5.1.2.17,Атамұра,3,3,75,{90 + var_a}")
        # Мектеп: pre ~48 -> post ~55 (gain ~+7 with realistic per-student variance)
        rows.append(f"M_{i:02d},5Б,RU,5.1.2.15,Мектеп,3,2,{46.0 + (i % 5)},{53.0 + (i % 5) + var_m}")
        rows.append(f"M_{i:02d},5Б,RU,5.1.2.17,Мектеп,3,3,75,{90 + var_m}")

    csv_bytes = "\n".join(rows).encode("utf-8")
    up = client.post("/api/v1/dataset/upload", files={"file": ("kz_publishers.csv", csv_bytes, "text/csv")})
    assert up.status_code == 200

    cmp = client.get("/api/v1/compare-editions?goal_code=5.1.2.15&baseline_tol=5.0&threshold=60")
    assert cmp.status_code == 200
    c_data = cmp.json()
    assert len(c_data["fair_match_pairs"]) == 1
    assert c_data["fair_match_winner"] == "Атамұра"
    assert c_data["simpson_reversal_detected"] is False
    assert c_data["fair_match_pairs"][0]["traffic_light"] == "yellow"

    # Generate memo for 5.1.2.15 (non-default goal) and verify no false Simpson claim or 5.1.2.16 leak
    for lang in ("ru", "kz"):
        pack = client.post(
            "/api/v1/ai/methodologist-pack",
            json={"lang": lang, "donor_goal": "5.1.2.17", "target_goal": "5.1.2.15", "hours_delta": 1},
        )
        assert pack.status_code == 200
        p = pack.json()
        assert "5.1.2.15" in p["memo_title"]
        assert "5.1.2.15" in p["lesson_title"]
        assert "Атамұра" in p["fairmatch_verdict"]
        assert "Симпсон" not in p["fairmatch_verdict"]
        assert "5.1.2.15" in p["lesson_stages"][3]["activity"]


def test_csv_consistency_and_fractional_hours_rejected(reset_store_after_test: TestClient) -> None:
    client = reset_store_after_test
    header = "student_id,class_name,language,goal_code,textbook_edition,actual_hours,review_hours_plan,pre_score,post_score\n"

    # 1. Fractional actual_hours
    frac_csv = (header + "S1,5А,RU,5.1.2.16,Edition_1,3.5,1,50,60\n").encode("utf-8")
    r1 = client.post("/api/v1/dataset/upload", files={"file": ("frac.csv", frac_csv, "text/csv")})
    assert r1.status_code == 400
    assert "whole integers" in r1.json()["detail"]

    # 2. Same student in two different classes
    bad_student_csv = (
        header
        + "S1,5А,RU,5.1.2.16,Edition_1,4,1,50,60\n"
        + "S1,5Б,RU,5.1.2.17,Edition_1,4,3,70,85\n"
    ).encode("utf-8")
    r2 = client.post("/api/v1/dataset/upload", files={"file": ("bad_s.csv", bad_student_csv, "text/csv")})
    assert r2.status_code == 400
    assert "Inconsistent class/language/edition" in r2.json()["detail"]

    # 3. Same class with mixed textbook editions
    bad_class_csv = (
        header
        + "S1,5А,RU,5.1.2.16,Edition_1,4,1,50,60\n"
        + "S2,5А,RU,5.1.2.16,Edition_2,4,1,50,65\n"
    ).encode("utf-8")
    r3 = client.post("/api/v1/dataset/upload", files={"file": ("bad_c.csv", bad_class_csv, "text/csv")})
    assert r3.status_code == 400
    assert "Inconsistent language or textbook_edition" in r3.json()["detail"]

    # 4. Same (class, goal) with different actual_hours
    bad_hours_csv = (
        header
        + "S1,5А,RU,5.1.2.16,Edition_1,4,1,50,60\n"
        + "S2,5А,RU,5.1.2.16,Edition_1,3,1,52,62\n"
    ).encode("utf-8")
    r4 = client.post("/api/v1/dataset/upload", files={"file": ("bad_h.csv", bad_hours_csv, "text/csv")})
    assert r4.status_code == 400
    assert "actual_hours" in r4.json()["detail"]

    # 5. Same goal with different review_hours_plan
    bad_plan_csv = (
        header
        + "S1,5А,RU,5.1.2.16,Edition_1,4,1,50,60\n"
        + "S2,5Б,RU,5.1.2.16,Edition_2,4,2,52,62\n"
    ).encode("utf-8")
    r5 = client.post("/api/v1/dataset/upload", files={"file": ("bad_p.csv", bad_plan_csv, "text/csv")})
    assert r5.status_code == 400
    assert "review_hours_plan" in r5.json()["detail"]


def test_fairmatch_strict_1_to_1_and_three_editions_warning(reset_store_after_test: TestClient) -> None:
    client = reset_store_after_test
    # 2 classes of Edition_1 (5А pre~48, 5Г pre~49) + 1 class of Edition_2 (5Б pre~48) + 1 class of Edition_3 (5Д pre~48)
    rows = [
        "student_id,class_name,language,goal_code,textbook_edition,actual_hours,review_hours_plan,pre_score,post_score"
    ]
    for i in range(1, 17):
        v = (i % 3) - 1
        rows.append(f"E1A_{i:02d},5А,RU,5.1.2.16,Edition_1,4,1,{47.0 + (i % 3)},{56.0 + (i % 3) + v}")
        rows.append(f"E1G_{i:02d},5Г,RU,5.1.2.16,Edition_1,4,1,{48.5 + (i % 3)},{57.5 + (i % 3) + v}")
        rows.append(f"E2B_{i:02d},5Б,RU,5.1.2.16,Edition_2,4,1,{47.0 + (i % 3)},{65.0 + (i % 3) + v}")
        rows.append(f"E3D_{i:02d},5Д,RU,5.1.2.16,Edition_3,4,1,{47.0 + (i % 3)},{62.0 + (i % 3) + v}")

    up = client.post(
        "/api/v1/dataset/upload",
        files={"file": ("three_ed.csv", "\n".join(rows).encode("utf-8"), "text/csv")},
    )
    assert up.status_code == 200

    cmp = client.get("/api/v1/compare-editions?goal_code=5.1.2.16&baseline_tol=5.0&threshold=60")
    assert cmp.status_code == 200
    data = cmp.json()
    # Strict 1-to-1: 5Б cannot be matched twice (only closest partner 5А is paired)
    assert len(data["fair_match_pairs"]) == 1
    assert data["fair_match_pairs"][0]["pair_id"] == "5А_vs_5Б"
    assert data["independent_classes_count"] == 2
    assert data["editions_warning_ru"] is not None
    assert "Edition_3" in data["editions_warning_ru"]
    assert data["available_editions"] == ["Edition_1", "Edition_2", "Edition_3"]

    # Explicit 3+ edition pair selection: compare Edition_1 vs Edition_3
    cmp_13 = client.get(
        "/api/v1/compare-editions?goal_code=5.1.2.16&baseline_tol=5.0&threshold=60&edition_a=Edition_1&edition_b=Edition_3"
    )
    assert cmp_13.status_code == 200
    d13 = cmp_13.json()
    assert d13["selected_editions"] == ["Edition_1", "Edition_3"]
    assert len(d13["fair_match_pairs"]) == 1
    assert d13["fair_match_pairs"][0]["edition_2_class"]["textbook_edition"] == "Edition_3"


def test_rebalance_rejects_negative_and_float_hours(reset_store_after_test: TestClient) -> None:
    client = reset_store_after_test
    # Negative hours_delta must fail with 422
    neg = client.post(
        "/api/v1/rebalance",
        json={"donor_goal": "5.1.2.17", "target_goal": "5.1.2.16", "hours_delta": -1, "threshold": 60},
    )
    assert neg.status_code == 422

    # Fractional custom_allocations must fail with 422 (StrictInt)
    frac = client.post(
        "/api/v1/rebalance",
        json={
            "custom_allocations": {
                "5.1.2.14": 2,
                "5.1.2.15": 2,
                "5.1.2.16": 1.5,
                "5.1.2.17": 2.5,
                "5.1.2.18": 2,
            },
            "threshold": 60,
        },
    )
    assert frac.status_code == 422


def test_hungarian_optimal_matching_and_multipair_loco(reset_store_after_test: TestClient) -> None:
    client = reset_store_after_test
    # Textbook counterexample where greedy fails (gets 1 pair) while Hungarian gets 2 pairs:
    # Ed1: 5А (pre=45.0), 5Б (pre=48.0)
    # Ed2: 5В (pre=47.5), 5Г (pre=52.0), baseline_tol=5.0
    # Greedy picks (5Б 48.0, 5В 47.5) leaving |45.0 - 52.0| = 7.0 > 5.0 (only 1 pair).
    # Hungarian picks (5А 45.0, 5В 47.5) AND (5Б 48.0, 5Г 52.0) -> 2 pairs!
    # Add a 3rd pair (5Д 60.0 vs 5Е 60.5) so LOCO also tests multi-pair aggregation (2 remaining pairs).
    rows = [
        "student_id,class_name,language,goal_code,textbook_edition,actual_hours,review_hours_plan,pre_score,post_score"
    ]
    specs = [
        ("5А", "Edition_1", 45.0, 53.0),
        ("5Б", "Edition_1", 48.0, 56.0),
        ("5В", "Edition_2", 47.5, 65.5),
        ("5Г", "Edition_2", 52.0, 69.0),
        ("5Д", "Edition_1", 60.0, 68.0),
        ("5Е", "Edition_2", 60.5, 77.5),
    ]
    for cls_name, ed, pre_base, post_base in specs:
        for i in range(1, 17):
            v = (i % 3) - 1
            rows.append(
                f"{cls_name}_{i:02d},{cls_name},RU,5.1.2.16,{ed},4,1,{pre_base + v},{post_base + (2 * v)}"
            )

    up = client.post(
        "/api/v1/dataset/upload",
        files={"file": ("hungarian.csv", "\n".join(rows).encode("utf-8"), "text/csv")},
    )
    assert up.status_code == 200

    cmp = client.get("/api/v1/compare-editions?goal_code=5.1.2.16&baseline_tol=5.0&threshold=60")
    assert cmp.status_code == 200
    data = cmp.json()
    assert data["matching_method"] == "hungarian_1to1"
    assert len(data["fair_match_pairs"]) == 3
    assert data["independent_classes_count"] == 6
    assert "Кластерный уровень" in data["analysis_unit_ru"]
    # Dropping 5Е leaves 2 matched pairs (5А vs 5В, 5Б vs 5Г) and LOCO aggregates across both
    loco_by_drop = {r["dropped_class"]: r for r in data["loco_stress_test"]}
    assert loco_by_drop["5Е"]["fair_match_pairs_count"] == 2
    assert loco_by_drop["5Е"]["verdict_stable"] is True
    assert loco_by_drop["5Е"]["diff_gain"] is not None
    assert loco_by_drop["5Е"]["ci_low"] > 0.0


def test_memo_follows_plan_on_screen(reset_store_after_test: TestClient) -> None:
    client = reset_store_after_test
    base = {"5.1.2.14": 2, "5.1.2.15": 2, "5.1.2.16": 1, "5.1.2.17": 3, "5.1.2.18": 2}
    res = client.post("/api/v1/ai/methodologist-pack", json={"lang": "ru", "custom_allocations": base})
    assert res.status_code == 200
    assert "Часы не переносились" in res.json()["ktp_decision"]

    manual = {**base, "5.1.2.14": 3, "5.1.2.17": 2}
    res = client.post(
        "/api/v1/ai/methodologist-pack",
        json={"lang": "ru", "target_goal": "5.1.2.14", "custom_allocations": manual},
    )
    assert "5.1.2.14 (2 ч → 3 ч)" in res.json()["ktp_decision"]
    for stage in res.json()["lesson_stages"]:
        assert "методик" not in stage["title"]

    two_moves = {**base, "5.1.2.14": 3, "5.1.2.16": 2, "5.1.2.17": 1}
    res = client.post("/api/v1/ai/methodologist-pack", json={"lang": "ru", "custom_allocations": two_moves})
    assert "5.1.2.17: 3 ч → 1 ч" in res.json()["ktp_decision"]
    assert "5.1.2.14: 2 ч → 3 ч" in res.json()["ktp_decision"]


def test_offline_classifier_on_sample_tasks(reset_store_after_test: TestClient) -> None:
    client = reset_store_after_test
    for task in client.get("/api/v1/tasks").json():
        for lang in ("ru", "kz"):
            res = client.post("/api/v1/ai/map-task", json={"task_text": task[f"task_text_{lang}"], "lang": lang})
            assert res.json()["goal_code"] == task["goal_code"], (task["id"], lang)
    res = client.post(
        "/api/v1/ai/map-task",
        json={"task_text": "Из-за дождя турист прошёл 3/4 пути. Приведите дробь 3/4 к знаменателю 12.", "lang": "ru"},
    )
    assert res.json()["goal_code"] == "5.1.2.15"


def test_download_with_cyrillic_filename(reset_store_after_test: TestClient) -> None:
    client = reset_store_after_test
    body = client.get("/api/v1/dataset/download").content
    assert client.post("/api/v1/dataset/upload", files={"file": ("данные.csv", body, "text/csv")}).status_code == 200
    res = client.get("/api/v1/dataset/download")
    assert res.status_code == 200
    assert "filename*=UTF-8''" in res.headers["content-disposition"]
