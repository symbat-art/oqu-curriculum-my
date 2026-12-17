"""AI Copilot service with Gemini 2.5 Flash Structured Outputs and Offline Demo Shield."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import json
import re
from typing import Literal

from pydantic import BaseModel, Field

from app.config import FALLBACK_MODE, GEMINI_API_KEY, GEMINI_MODEL, LLM_TIMEOUT_SEC
from app.schemas import (
    CompareEditionsResponse,
    LangCode,
    LessonStage,
    MethodologistPackResponse,
    ModoLevel,
    OverviewResponse,
    RebalanceResponse,
    TaskMapResponse,
)


class _LlmTaskClassification(BaseModel):
    goal_code: Literal["5.1.2.14", "5.1.2.15", "5.1.2.16", "5.1.2.17", "5.1.2.18", "OUT_OF_SCOPE"]
    modo_level: Literal["A", "B", "C", "N/A"]
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str


class _LlmLessonStage(BaseModel):
    time_range: str
    title: str
    modo_level: str
    activity: str


class _LlmMethodologistPack(BaseModel):
    memo_title: str
    memo_summary: str
    key_findings: list[str]
    fairmatch_verdict: str
    ktp_decision: str
    lesson_title: str
    lesson_goal: str
    lesson_stages: list[_LlmLessonStage]


def _has_live_gemini() -> bool:
    if FALLBACK_MODE == "always_offline":
        return False
    if not GEMINI_API_KEY or GEMINI_API_KEY == "your_gemini_api_key_here":
        return False
    return True


def _is_fraction_math_domain(txt: str) -> bool:
    """Return True only if text has concrete 5th-grade fraction/math signals."""
    if re.search(r"\d+\s*/\s*\d+", txt):
        return True
    domain_roots = (
        "дроб",
        "бөлшек",
        "знаменател",
        "бөлім",
        "числител",
        "алым",
        "ноз",
        "нок",
        "екоб",
        "смешан",
        "аралас",
        "сократ",
        "қысқарт",
        "несократим",
        "қысқартылмайтын",
    )
    return any(root in txt for root in domain_roots)


def _offline_classify_task(task_text: str, lang: LangCode, goals_meta: dict) -> TaskMapResponse:
    txt = task_text.lower()
    goals_by_code = {g["code"]: g for g in goals_meta.get("goals", [])}

    if not _is_fraction_math_domain(txt):
        rationale = (
            "Мәтін 5-сыныптың «Жай бөлшектер» (5.1.2.14–5.1.2.18) бөліміне қатысты емес. "
            "Бөлшектермен байланысты нақты математикалық тапсырманы енгізіңіз."
            if lang == "kz"
            else "Текст не относится к разделу «Обыкновенные дроби» 5 класса (цели 5.1.2.14–5.1.2.18). "
            "Введите учебное задание по обыкновенным дробям."
        )
        return TaskMapResponse(
            goal_code="OUT_OF_SCOPE",
            goal_title_ru="Вне раздела «Обыкновенные дроби» (5 класс)",
            goal_title_kz="«Жай бөлшектер» (5-сынып) бөлімінен тыс",
            modo_level="N/A",
            confidence=0.0,
            rationale=rationale,
            source="offline_shield",
        )

    # Heuristic classification aligned with RK TUP 5.1.2.14 - 5.1.2.18 & MODO A/B/C
    denominators = set(re.findall(r"/\s*(\d+)", txt))
    has_operator = bool(re.search(r"\d\s*[+\-−–]\s*\d", txt))  # a hyphen in "из-за" is not subtraction
    if len(denominators) > 1 and any(k in txt for k in ("осталось", "қалды")):
        goal_code = "5.1.2.18"
        conf = 0.9
    elif re.search(r"сравн|салыстыр|[<>]|\bбольше\b|\bменьше\b|смешан|аралас|кто быстрее|қайсысы (жылдам|үлкен|кіші)", txt):
        goal_code = "5.1.2.16"
        conf = 0.96
    elif any(k in txt for k in ("одинаков", "бірдей")):
        goal_code = "5.1.2.17"
        conf = 0.95
    elif has_operator or any(k in txt for k in ("слож", "вычит", "сумм", "разност", "қосу", "азайту", "қосынды", "айырма")):
        if any(k in txt for k in ("разн", "әртүрлі", "осталось", "қалды", "маршрут", "пути", "жол")):
            goal_code = "5.1.2.18"
            conf = 0.94
        else:
            denoms = set(re.findall(r"/\s*(\d+)", txt))
            goal_code = "5.1.2.18" if len(denoms) > 1 else "5.1.2.17"
            conf = 0.92
    elif any(k in txt for k in ("сократ", "қысқарт", "основное свойство", "негізгі қасиет", "равна дроби")) or re.search(r"\bтең\b", txt):
        goal_code = "5.1.2.14"
        conf = 0.95
    elif any(k in txt for k in ("ноз", "нок", "общ", "знаменател", "ортақ бөлім", "жаңа", "екоб")) or re.search(r"бөлім\w* келтір", txt):
        goal_code = "5.1.2.15"
        conf = 0.93
    else:
        goal_code = "5.1.2.16"
        conf = 0.85

    word_count = len(txt.split())
    if any(k in txt for k in ("токар", "турист", "мастер", "шебер", "детал", "маршрут", "задач", "есеп", "осталось", "қалды")) or word_count >= 18:
        modo_level: ModoLevel = "C"
    elif any(
        k in txt
        for k in (
            "предварительно",
            "алдымен",
            "объясните",
            "түсіндір",
            "смешан",
            "аралас",
            "минут",
            "несколько",
            "а также",
            "және",
            "сондай-ақ",
        )
    ):
        modo_level = "B"
    else:
        modo_level = "A"

    g_info = goals_by_code.get(goal_code, {"title_ru": goal_code, "title_kz": goal_code})
    if lang == "kz":
        rationale = (
            f"Мәтін талдауы бойынша тапсырма {goal_code} мақсатына («{g_info['title_kz']}») "
            f"және ББЖМ-2024 ерекшелігінің {modo_level} күрделілік деңгейіне сәйкес келеді."
        )
    else:
        rationale = (
            f"По содержанию и математическим операциям задание соответствует цели {goal_code} "
            f"(«{g_info['title_ru']}») и уровню сложности {modo_level} спецификации МОДО-2024."
        )

    return TaskMapResponse(
        goal_code=goal_code,
        goal_title_ru=g_info["title_ru"],
        goal_title_kz=g_info["title_kz"],
        modo_level=modo_level,
        confidence=conf,
        rationale=rationale,
        source="offline_shield",
    )


async def map_task_to_tup(task_text: str, lang: LangCode, goals_meta: dict) -> TaskMapResponse:
    goals_by_code = {g["code"]: g for g in goals_meta.get("goals", [])}
    if not _has_live_gemini():
        return _offline_classify_task(task_text, lang, goals_meta)

    goals_catalog = "\n".join(
        f"- {g['code']}: {g['title_ru']} / {g['title_kz']}"
        for g in goals_meta.get("goals", [])
    )
    prompt = (
        f"Classify this task into one official Kazakhstan 5th-grade math TUP goal code (fractions) "
        f"and MODO-2024 difficulty level (A=basic, B=application, C=word problem). "
        f"If the text is NOT a math task about fractions, return goal_code='OUT_OF_SCOPE', modo_level='N/A', confidence=0.0.\n"
        f"Response language for rationale: {'Kazakh' if lang == 'kz' else 'Russian'}.\n"
        f"Goals:\n{goals_catalog}\n\n"
        f"Task text:\n{task_text}"
    )

    def _call_sync() -> _LlmTaskClassification:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=GEMINI_API_KEY)
        resp = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=_LlmTaskClassification,
                temperature=0.1,
            ),
        )
        return _LlmTaskClassification.model_validate_json(resp.text)

    try:
        parsed = await asyncio.wait_for(asyncio.to_thread(_call_sync), timeout=LLM_TIMEOUT_SEC)
        if parsed.goal_code == "OUT_OF_SCOPE":
            return TaskMapResponse(
                goal_code="OUT_OF_SCOPE",
                goal_title_ru="Вне раздела «Обыкновенные дроби» (5 класс)",
                goal_title_kz="«Жай бөлшектер» (5-сынып) бөлімінен тыс",
                modo_level="N/A",
                confidence=0.0,
                rationale=parsed.rationale,
                source="gemini",
            )
        g_info = goals_by_code[parsed.goal_code]
        return TaskMapResponse(
            goal_code=parsed.goal_code,
            goal_title_ru=g_info["title_ru"],
            goal_title_kz=g_info["title_kz"],
            modo_level=parsed.modo_level,
            confidence=round(float(parsed.confidence), 2),
            rationale=parsed.rationale,
            source="gemini",
        )
    except Exception:
        return _offline_classify_task(task_text, lang, goals_meta)


def _format_edition(edition: str | None, lang: LangCode) -> str:
    if edition == "Edition_1":
        return "1-басылым" if lang == "kz" else "Издание 1"
    if edition == "Edition_2":
        return "2-басылым" if lang == "kz" else "Издание 2"
    return str(edition or "—")


def _format_hours_ru(hours: int) -> str:
    if hours % 10 == 1 and hours % 100 != 11:
        return f"{hours} час"
    if hours % 10 in (2, 3, 4) and hours % 100 not in (12, 13, 14):
        return f"{hours} часа"
    return f"{hours} часов"


def _extract_verified_numbers(
    overview: OverviewResponse,
    comparison: CompareEditionsResponse,
    rebalance: RebalanceResponse,
) -> dict:
    target_row = next(
        (g for g in rebalance.goals_plan if g.goal_code == rebalance.target_goal),
        rebalance.goals_plan[0],
    )
    donor_row = next(
        (g for g in rebalance.goals_plan if g.goal_code == rebalance.donor_goal),
        rebalance.goals_plan[0],
    )
    target_overview = next(
        (g for g in overview.goals if g.goal_code == target_row.goal_code),
        overview.goals[0],
    )
    pair = comparison.fair_match_pairs[0] if comparison.fair_match_pairs else None
    small_classes = [c for c in comparison.isolated_classes if c.is_small_sample]

    return {
        "dataset_source": overview.dataset_source,
        "is_synthetic_demo": overview.dataset_source == "synthetic_modo_5grade.csv",
        "total_students": overview.total_students,
        "total_classes": overview.total_classes,
        "threshold": overview.threshold,
        "target_goal": target_row.goal_code,
        "target_title_ru": target_row.title_ru,
        "target_title_kz": target_row.title_kz,
        "target_unlocks": list(target_overview.unlocks),
        "target_mastery_before": target_row.mastery_before,
        "target_mastery_after": target_row.mastery_after,
        "target_hours_before": target_row.hours_before,
        "target_hours_after": target_row.hours_after,
        "target_students_gained": target_row.students_gained,
        "donor_goal": donor_row.goal_code,
        "donor_title_ru": donor_row.title_ru,
        "donor_title_kz": donor_row.title_kz,
        "donor_mastery_before": donor_row.mastery_before,
        "donor_mastery_after": donor_row.mastery_after,
        "donor_hours_before": donor_row.hours_before,
        "donor_hours_after": donor_row.hours_after,
        "total_hours_before": rebalance.total_hours_before,
        "total_hours_after": rebalance.total_hours_after,
        "sensitivity_mastery_low": rebalance.sensitivity.mastery_low if rebalance.sensitivity else target_row.mastery_after,
        "sensitivity_mastery_high": rebalance.sensitivity.mastery_high if rebalance.sensitivity else target_row.mastery_after,
        "sensitivity_students_low": rebalance.sensitivity.students_low if rebalance.sensitivity else target_row.students_gained,
        "sensitivity_students_high": rebalance.sensitivity.students_high if rebalance.sensitivity else target_row.students_gained,
        "plan_changes": [
            {"goal": g.goal_code, "before": g.hours_before, "after": g.hours_after}
            for g in rebalance.goals_plan
            if g.hours_diff != 0
        ],
        "naive_winner": comparison.naive_winner,
        "naive_post_winner": comparison.naive_post_winner,
        "fair_match_winner": comparison.fair_match_winner,
        "fair_match_post_winner": comparison.fair_match_post_winner,
        "post_score_reversal": comparison.post_score_reversal_detected,
        "simpson_reversal": comparison.simpson_reversal_detected,
        "independent_classes_count": comparison.independent_classes_count,
        "pair_count": len(comparison.fair_match_pairs),
        "pair_id": pair.pair_id if pair else None,
        "pair_language": pair.language if pair else None,
        "pair_ed1_name": pair.edition_1_class.textbook_edition if pair else None,
        "pair_ed2_name": pair.edition_2_class.textbook_edition if pair else None,
        "pair_ed1_class": pair.edition_1_class.class_name if pair else None,
        "pair_ed1_pre": pair.edition_1_class.mean_pre if pair else None,
        "pair_ed1_gain": pair.edition_1_class.mean_gain if pair else None,
        "pair_ed1_hours": pair.edition_1_class.actual_hours if pair else None,
        "pair_ed2_class": pair.edition_2_class.class_name if pair else None,
        "pair_ed2_pre": pair.edition_2_class.mean_pre if pair else None,
        "pair_ed2_gain": pair.edition_2_class.mean_gain if pair else None,
        "pair_ed2_hours": pair.edition_2_class.actual_hours if pair else None,
        "pair_diff_gain": pair.diff_gain if pair else None,
        "pair_ci_low": pair.diff_gain_ci_low if pair else None,
        "pair_ci_high": pair.diff_gain_ci_high if pair else None,
        "small_sample_classes": [
            {"class_name": c.class_name, "n": c.n, "hours": c.actual_hours}
            for c in small_classes
        ],
    }


def _build_lesson_stages(goal_code: str, lang: LangCode) -> list[LessonStage]:
    """Goal-specific 45-minute lesson plans (RU/KZ) aligned to MODO A -> B -> C progression."""
    if lang == "kz":
        plans_kz: dict[str, list[LessonStage]] = {
            "5.1.2.14": [
                LessonStage(time_range="0–10 мин", title="Бөлшектің негізгі қасиетін еске түсіру", modo_level="A деңгейі (ББЖМ)", activity="ЕҮОБ табу және қарапайым бөлшектерді (12/18, 24/36) қысқарту бойынша экспресс-тексеру."),
                LessonStage(time_range="10–30 мин", title=f"Қысқартылмайтын бөлшек алгоритмі", modo_level="B деңгейі (ББЖМ)", activity="Тең бөлшектер тізбегін құру және берілген эталонмен (2/3, 3/4) сәйкестікті дәлелдеу."),
                LessonStage(time_range="30–40 мин", title="Мәтіндік практикалық есеп", modo_level="C деңгейі (ББЖМ)", activity="Бөліктерді қысқартып, салыстырмалы үлесті анықтау (оқу сауаттылығымен байланыс)."),
                LessonStage(time_range="40–45 мин", title="Шығыс микро-кесінді", modo_level="Бақылау (A/B)", activity="5.1.2.14 мақсатын бекітуге арналған 3 тапсырма және рефлексия."),
            ],
            "5.1.2.15": [
                LessonStage(time_range="0–10 мин", title="ЕКОЕ және толықтауыш көбейткіш диагностикасы", modo_level="A деңгейі (ББЖМ)", activity="3/4 пен 5/6 бөлшектерін ортақ бөлімге келтірудегі типтік қателерді талдау."),
                LessonStage(time_range="10–30 мин", title=f"Жаңа бөлімге келтіру алгоритмі", modo_level="B деңгейі (ББЖМ)", activity="Уақыт пен өлшем бірліктерін (сағат → минут, бөлімі 60) қолданып ортақ бөлімге келтіру."),
                LessonStage(time_range="30–40 мин", title="Қолданбалы модельдеу есебі", modo_level="C деңгейі (ББЖМ)", activity="Әртүрлі масштабтағы үлестерді ортақ бөлім арқылы бір жүйеге келтіру."),
                LessonStage(time_range="40–45 мин", title="Шығыс микро-кесінді", modo_level="Бақылау (A/B)", activity="5.1.2.15 мақсаты бойынша 3 жылдам тапсырма және кері байланыс."),
            ],
            "5.1.2.16": [
                LessonStage(time_range="0–10 мин", title="Типтік қателерді экспресс-диагностикалау", modo_level="A деңгейі (ББЖМ)", activity="Ортақ бөлімге келтірмей тек бөлімдеріне қарап салыстыру қатесін анықтау (3/7 және 5/8)."),
                LessonStage(time_range="10–30 мин", title=f"ЕКОБ алгоритмі және визуалды модельдеу", modo_level="B деңгейі (ББЖМ)", activity="Жай бөлшектер мен аралас сандарды (2 3/4 және 2 5/6) салыстырудың 3 қадамдық алгоритмі."),
                LessonStage(time_range="30–40 мин", title="Мәтіндік қолданбалы есеп (оқу сауаттылығы фокус)", modo_level="C деңгейі (ББЖМ)", activity="Екі шебердің өнімділігін бөлшектер арқылы салыстыру (ББЖМ-2024 ұсынымы)."),
                LessonStage(time_range="40–45 мин", title="Шығыс микро-кесінді", modo_level="Бақылау (A/B)", activity="5.1.2.16 мақсатын жабуға арналған 3 тапсырма және рефлексия."),
            ],
            "5.1.2.17": [
                LessonStage(time_range="0–10 мин", title="Бірдей бөлімді бөлшектермен жылдам жаттығу", modo_level="A деңгейі (ББЖМ)", activity="4/15 + 7/15 − 2/15 түріндегі есептерде бөлімді қоспау ережесін бекіту."),
                LessonStage(time_range="10–30 мин", title=f"Нәтижені қысқарту және аралас санға айналдыру", modo_level="B деңгейі (ББЖМ)", activity="Қосынды мен айырманы қысқартылмайтын түрге дейін жеткізу."),
                LessonStage(time_range="30–40 мин", title="Мәтіндік есеп", modo_level="C деңгейі (ББЖМ)", activity="Бір бүтіннің үлестерін қосу және қалдығын табу."),
                LessonStage(time_range="40–45 мин", title="Шығыс микро-кесінді", modo_level="Бақылау (A/B)", activity="5.1.2.17 бойынша 3 бақылау тапсырмасы."),
            ],
            "5.1.2.18": [
                LessonStage(time_range="0–10 мин", title="Ортақ бөлім табудағы олқылықты тексеру", modo_level="A деңгейі (ББЖМ)", activity="5/6 + 3/8 есебінде ЕКОБ және толықтауыш көбейткіштерді тексеру."),
                LessonStage(time_range="10–30 мин", title=f"Әртүрлі бөлімді қосу/азайту алгоритмі", modo_level="B деңгейі (ББЖМ)", activity="Қадамдық алгоритм: ЕКОБ → жаңа алымдар → амал → қысқарту."),
                LessonStage(time_range="30–40 мин", title="2 амалдан тұратын мәтіндік есеп", modo_level="C деңгейі (ББЖМ)", activity="Жолдың 2/5 және 3/8 бөлігін қосып, қалған бөлігін анықтау."),
                LessonStage(time_range="40–45 мин", title="Шығыс микро-кесінді", modo_level="Бақылау (A/B)", activity="5.1.2.18 мақсаты бойынша 3 қорытынды тапсырма."),
            ],
        }
        return plans_kz.get(goal_code, plans_kz["5.1.2.16"])

    plans_ru: dict[str, list[LessonStage]] = {
        "5.1.2.14": [
            LessonStage(time_range="0–10 мин", title="Экспресс-диагностика основного свойства дроби", modo_level="Уровень A (МОДО)", activity="Разбор типичных ошибок при поиске НОД и сокращении дробей (12/18, 24/36)."),
            LessonStage(time_range="10–30 мин", title=f"Алгоритм приведения к несократимому виду", modo_level="Уровень B (МОДО)", activity="Определение равных дробей в серии (18/27, 14/21, 16/28 vs 2/3) с обоснованием."),
            LessonStage(time_range="30–40 мин", title="Прикладная текстовая задача на доли", modo_level="Уровень C (МОДО)", activity="Моделирование части от целого и сокращение результата с разбором формулировки условия."),
            LessonStage(time_range="40–45 мин", title="Выходной микро-срез из 3 заданий", modo_level="Контроль (A/B)", activity="Быстрая самопроверка закрытия цели 5.1.2.14 и фиксация прогресса."),
        ],
        "5.1.2.15": [
            LessonStage(time_range="0–10 мин", title="Экспресс-диагностика НОК и дополнительных множителей", modo_level="Уровень A (МОДО)", activity="Разбор ошибок при приведении 3/4 и 5/6 к наименьшему общему знаменателю."),
            LessonStage(time_range="10–30 мин", title=f"Отработка приведения к новому знаменателю", modo_level="Уровень B (МОДО)", activity="Практический перевод долей часа (3/5 ч, 7/12 ч) к знаменателю 60 (минуты)."),
            LessonStage(time_range="30–40 мин", title="Прикладная задача на единый масштаб", modo_level="Уровень C (МОДО)", activity="Сведение разнородных долей в текстовой задаче к общему знаменателю."),
            LessonStage(time_range="40–45 мин", title="Выходной микро-срез из 3 заданий", modo_level="Контроль (A/B)", activity="Контрольная проверка цели 5.1.2.15 перед переходом к сравнению дробей."),
        ],
        "5.1.2.16": [
            LessonStage(time_range="0–10 мин", title="Экспресс-диагностика типичной ошибки", modo_level="Уровень A (МОДО)", activity="Разбор когнитивной ловушки: почему нельзя сравнивать дроби по большему знаменателю без приведения к НОЗ (3/7 vs 5/8)."),
            LessonStage(time_range="10–30 мин", title=f"Алгоритм НОЗ и визуальные модели", modo_level="Уровень B (МОДО)", activity="Отработка 3-шагового алгоритма НОК знаменателей и сравнения смешанных чисел (2 3/4 vs 2 5/6) в парах."),
            LessonStage(time_range="30–40 мин", title="Прикладная текстовая задача (фокус на читательской грамотности)", modo_level="Уровень C (МОДО)", activity="Смысловое чтение условия и математическое моделирование (сравнение производительности мастеров, рекомендация МОДО-2024)."),
            LessonStage(time_range="40–45 мин", title="Выходной микро-срез из 3 заданий", modo_level="Контроль (A/B)", activity="Быстрая самопроверка закрытия цели 5.1.2.16 и фиксация индивидуального прогресса класса."),
        ],
        "5.1.2.17": [
            LessonStage(time_range="0–10 мин", title="Разминка на сложение/вычитание с одинаковым знаменателем", modo_level="Уровень A (МОДО)", activity="Проверка базового правила (знаменатель не складывается) на примере 4/15 + 7/15 − 2/15."),
            LessonStage(time_range="10–30 мин", title=f"Упрощение ответа и выделение целой части", modo_level="Уровень B (МОДО)", activity="Отработка сокращения итоговой дроби и перевода неправильной дроби в смешанное число."),
            LessonStage(time_range="30–40 мин", title="Текстовая задача на части целого", modo_level="Уровень C (МОДО)", activity="Решение практической задачи на суммирование долей и нахождение остатка."),
            LessonStage(time_range="40–45 мин", title="Выходной микро-срез из 3 заданий", modo_level="Контроль (A/B)", activity="Фиксация устойчивого освоения цели 5.1.2.17."),
        ],
        "5.1.2.18": [
            LessonStage(time_range="0–10 мин", title="Проверка пререквизита НОЗ", modo_level="Уровень A (МОДО)", activity="Экспресс-повторение нахождения НОЗ и дополнительных множителей на примере 5/6 + 3/8."),
            LessonStage(time_range="10–30 мин", title=f"Пошаговый алгоритм сложения и вычитания", modo_level="Уровень B (МОДО)", activity="Цепочка действий: НОЗ → новые числители → операция → сокращение результата (7/10 − 2/15)."),
            LessonStage(time_range="30–40 мин", title="Текстовая задача в 2 действия", modo_level="Уровень C (МОДО)", activity="Задача о маршруте туриста (2/5 и 3/8 пути): сложение с разными знаменателями и вычитание из единицы."),
            LessonStage(time_range="40–45 мин", title="Выходной микро-срез из 3 заданий", modo_level="Контроль (A/B)", activity="Самопроверка закрытия цели 5.1.2.18."),
        ],
    }
    return plans_ru.get(goal_code, plans_ru["5.1.2.16"])


def _offline_methodologist_pack(
    lang: LangCode,
    v: dict,
    generated_at: str,
) -> MethodologistPackResponse:
    delta_h = abs(int(v["target_hours_after"]) - int(v["target_hours_before"])) or 1
    naive_label = _format_edition(v.get("naive_winner"), lang)
    naive_post_label = _format_edition(v.get("naive_post_winner"), lang)
    fair_label = _format_edition(v.get("fair_match_winner"), lang)
    ed1_label = _format_edition(v.get("pair_ed1_name"), lang)
    ed2_label = _format_edition(v.get("pair_ed2_name"), lang)

    # Determine winner vs runner-up gain cleanly regardless of which edition won
    if v["pair_id"] and v["pair_diff_gain"] is not None:
        if v["fair_match_winner"] == v["pair_ed1_name"]:
            win_gain = v["pair_ed1_gain"]
            lose_gain = v["pair_ed2_gain"]
        else:
            win_gain = v["pair_ed2_gain"]
            lose_gain = v["pair_ed1_gain"]
        abs_diff = round(abs(float(v["pair_diff_gain"])), 2)
        hours_note_ru = (
            f"{v['pair_ed1_hours']} ч"
            if v["pair_ed1_hours"] == v["pair_ed2_hours"]
            else f"{v['pair_ed1_hours']} ч vs {v['pair_ed2_hours']} ч"
        )
        hours_note_kz = (
            f"{v['pair_ed1_hours']} сағ"
            if v["pair_ed1_hours"] == v["pair_ed2_hours"]
            else f"{v['pair_ed1_hours']} сағ vs {v['pair_ed2_hours']} сағ"
        )
    else:
        win_gain = lose_gain = abs_diff = 0.0
        hours_note_ru = hours_note_kz = ""

    single_pair_caveat_ru = (
        " Ограничение: при 1 классе на издание статистическая разница в паре не отделяет эффект учебника от эффекта учителя/класса."
        if v["pair_count"] == 1
        else ""
    )
    single_pair_caveat_kz = (
        " Шектеу: бір басылымға 1 сынып болғандықтан, жұптағы айырма оқулық әсерін мұғалім/сынып әсерінен толық бөлмейді."
        if v["pair_count"] == 1
        else ""
    )

    demo_notice_ru = (
        " [Демонстрационные синтетические данные; прогноз часов — сценарная оценка α=0.75, не калиброванная на реальных данных.]"
        if v["is_synthetic_demo"]
        else f" [Источник данных: {v['dataset_source']}; прогноз часов — сценарная оценка α=0.75.]"
    )
    demo_notice_kz = (
        " [Демонстрациялық синтетикалық деректер; сағат болжамы — α=0.75 сценарийлік бағасы.]"
        if v["is_synthetic_demo"]
        else f" [Дереккөз: {v['dataset_source']}; сағат болжамы — α=0.75 сценарийлік бағасы.]"
    )

    # The memo must describe the plan that is actually on screen
    changes = v["plan_changes"]
    moved = {c["goal"]: c["after"] - c["before"] for c in changes}
    is_simple_transfer = (
        len(moved) == 2
        and moved.get(v["target_goal"], 0) > 0
        and moved.get(v["donor_goal"], 0) == -moved.get(v["target_goal"], 0)
    )
    changes_ru = "; ".join(f"{c['goal']}: {c['before']} ч → {c['after']} ч" for c in changes)
    changes_kz = "; ".join(f"{c['goal']}: {c['before']} сағ → {c['after']} сағ" for c in changes)

    unlocks_list = v.get("target_unlocks") or []
    unlocks_ru = f" (влияет на зависимые цели: {', '.join(unlocks_list)})" if unlocks_list else ""
    unlocks_kz = f" (тәуелді мақсаттар: {', '.join(unlocks_list)})" if unlocks_list else ""

    small_note_ru = (
        f"Класс {v['small_sample_classes'][0]['class_name']} (n={v['small_sample_classes'][0]['n']} < 15, "
        f"{v['small_sample_classes'][0]['hours']} ч) выделен в отдельную страту с жёлтым светофором доверия."
        if v["small_sample_classes"]
        else "Все классы имеют достаточный размер выборки (n ≥ 15)."
    )
    small_note_kz = (
        f"{v['small_sample_classes'][0]['class_name']} сыныбы (n={v['small_sample_classes'][0]['n']} < 15, "
        f"{v['small_sample_classes'][0]['hours']} сағ) сары сенім бағдаршамымен бөлек стратаға шығарылды."
        if v["small_sample_classes"]
        else "Барлық сыныптарда таңдама көлемі жеткілікті (n ≥ 15)."
    )

    if lang == "kz":
        if v["pair_id"]:
            lead_kz = (
                f"Орташа қорытынды балл бойынша шикі деректерде {naive_post_label} жоғары көрінгенімен, ол бастапқы деңгей айырмасын ескермейді. "
                if v.get("post_score_reversal")
                else f"Өсім метрикасы (Δ) бойынша шикі деректер де, FairMatch те {fair_label} артықшылығын көрсетеді: "
            )
            fairmatch_text = (
                f"{lead_kz}FairMatch 1-ге-1 жұбында ({v['pair_ed1_class']} [{ed1_label}, кіріс {v['pair_ed1_pre']}] vs "
                f"{v['pair_ed2_class']} [{ed2_label}, кіріс {v['pair_ed2_pre']}], {v['pair_language']}, {hours_note_kz}) "
                f"{fair_label} +{abs_diff} балл артық өсім көрсетті (+{win_gain} қарсы +{lose_gain}, "
                f"95% СА: [{v['pair_ci_low']} .. {v['pair_ci_high']}]).{single_pair_caveat_kz} {small_note_kz}"
            )
        else:
            fairmatch_text = f"Салыстырмалы жұп табылмады. {small_note_kz}"

        advice_kz = (
            f"Жалпы сағат бюджетін бұзбай ({v['total_hours_before']} сағ = {v['total_hours_after']} сағ) "
            f"{delta_h} қайталау сағатын қайта бөлу ұсынылады."
        )
        decision_kz = (
            f"Шешім (МЖМБС сақталған): {v['donor_goal']} тақырыбынан {delta_h} сағат ({v['donor_hours_before']} → {v['donor_hours_after']} сағ; "
            f"сценарийлік сақталу {v['donor_mastery_after']}%) {v['target_goal']} мақсатына берілсін ({v['target_hours_before']} → {v['target_hours_after']} сағ). "
            f"Жалпы бөлім бюджеті өзгеріссіз: {v['total_hours_before']} сағ = {v['total_hours_after']} сағ. "
            f"{v['target_goal']} бойынша сценарийлік модель бағасы (α=0.75): {v['target_mastery_before']}% → {v['target_mastery_after']}% "
            f"(+{v['target_students_gained']} оқушы; α=0.50..1.00 ауқымы: {v['sensitivity_mastery_low']}%..{v['sensitivity_mastery_high']}%)."
        )
        if not changes:
            advice_kz = "Қайталау сағаттарының жоспары өзгертілмеген."
            decision_kz = f"Сағат ауыстырылған жоқ. Бюджет: {v['total_hours_before']} сағ = {v['total_hours_after']} сағ."
        elif not is_simple_transfer:
            advice_kz = "Қайталау сағаттары әдіскердің жоспары бойынша қайта бөлінді."
            decision_kz = (
                f"Жоспардағы өзгерістер: {changes_kz}. Бюджет: {v['total_hours_before']} сағ = {v['total_hours_after']} сағ. "
                f"{v['target_goal']} бойынша сценарийлік модель бағасы (α=0.75): {v['target_mastery_before']}% → {v['target_mastery_after']}%."
            )

        return MethodologistPackResponse(
            lang="kz",
            source="offline_shield",
            generated_at=generated_at,
            normative_header=(
                "ҚР Оқу-ағарту министрінің 16.09.2022 ж. № 399 бұйрығы (тіркеу № 29767, 52-қосымша — 5-сынып математика ҮОБ, "
                "аптасына 5 сағ / жылына 170 сағ) және ҚР ОАМ / А. Байтұрсынұлы атындағы «Талдау» ҰБТЗО «Орта білім беру "
                "ұйымдары білім алушыларының білім жетістіктерін мониторингілеу (ББЖМ) нәтижелерін кешенді талдау», 2024 ж. есебі негізінде"
            ),
            memo_title=f"Педкеңеске арналған талдамалық жазба: {v['target_goal']} мақсаты бойынша КТЖ түзету",
            memo_summary=(
                f"5-сыныптардағы (n={v['total_students']} оқушы, {v['total_classes']} сынып) диагностика қорытындысы бойынша "
                f"{v['target_goal']} («{v['target_title_kz']}») мақсатын меңгеру үлесі {v['target_mastery_before']}% құрады "
                f"(шекті мән ≥ {v['threshold']} балл){unlocks_kz}. {advice_kz}{demo_notice_kz}"
            ),
            key_findings=[
                f"Мақсатты тақырып: {v['target_goal']} — меңгеру {v['target_mastery_before']}% (n={v['total_students']}){unlocks_kz}.",
                f"Оқулықтарды салыстыру (FairMatch): {fairmatch_text}",
                f"Донор тақырып: {v['donor_goal']} («{v['donor_title_kz']}») — меңгеру {v['donor_mastery_before']}% ({v['donor_hours_before']} сағ қайталау).",
            ],
            fairmatch_verdict=fairmatch_text,
            ktp_decision=decision_kz,
            lesson_title=f"45 минуттық қайталау сабағының жоспары ({v['target_goal']})",
            lesson_goal=f"{v['target_title_kz']} (ББЖМ-2024: A → B → C деңгейлері және оқу сауаттылығымен байланыс)",
            lesson_stages=_build_lesson_stages(v["target_goal"], "kz"),
            verified_numbers=v,
        )

    # Russian dynamic template
    if v["pair_id"]:
        lead_ru = (
            f"По среднему итоговому баллу на сырых данных лидирует {naive_post_label}, но это не учитывает разный старт классов. По единой метрике прироста (Δ) и в паре FairMatch "
            if v.get("post_score_reversal")
            else f"По единой метрике прироста (Δ) и сырые данные, и FairMatch указывают на преимущество «{fair_label}»: "
        )
        fairmatch_text_ru = (
            f"{lead_ru}(пара 1-к-1 {v['pair_ed1_class']} [{ed1_label}, вход {v['pair_ed1_pre']}] vs "
            f"{v['pair_ed2_class']} [{ed2_label}, вход {v['pair_ed2_pre']}], язык {v['pair_language']}, {hours_note_ru}) "
            f"выше {fair_label}: прирост +{win_gain} против +{lose_gain} б. "
            f"(разница +{abs_diff} б., 95% ДИ [{v['pair_ci_low']} .. {v['pair_ci_high']}]).{single_pair_caveat_ru} {small_note_ru}"
        )
    else:
        fairmatch_text_ru = f"Сопоставимая пара классов не сформирована. {small_note_ru}"

    advice_ru = (
        f"Рекомендуется перераспределить {_format_hours_ru(delta_h)} повторения без нарушения общего бюджета "
        f"часов ТУП ({v['total_hours_before']} ч = {v['total_hours_after']} ч)."
    )
    decision_ru = (
        f"Управленческое решение (баланс ГОСО сохранён): перенести {_format_hours_ru(delta_h)} повторения с темы-донора {v['donor_goal']} "
        f"({v['donor_hours_before']} ч → {v['donor_hours_after']} ч; сценарное удержание {v['donor_mastery_after']}%) на цель "
        f"{v['target_goal']} ({v['target_hours_before']} ч → {v['target_hours_after']} ч). Суммарный бюджет часов повторения неизменен: "
        f"{v['total_hours_before']} ч = {v['total_hours_after']} ч. Сценарная оценка модели по {v['target_goal']} (α=0.75): "
        f"{v['target_mastery_before']}% → {v['target_mastery_after']}% (+{v['target_students_gained']} уч.; "
        f"диапазон чувствительности α=0.50..1.00: {v['sensitivity_mastery_low']}%..{v['sensitivity_mastery_high']}%)."
    )
    if not changes:
        advice_ru = "План часов повторения не изменён."
        decision_ru = f"Часы не переносились. Бюджет: {v['total_hours_before']} ч = {v['total_hours_after']} ч."
    elif not is_simple_transfer:
        advice_ru = "Часы повторения перераспределены по плану методиста."
        decision_ru = (
            f"Изменения плана: {changes_ru}. Бюджет: {v['total_hours_before']} ч = {v['total_hours_after']} ч. "
            f"Сценарная оценка по {v['target_goal']} (α=0.75): {v['target_mastery_before']}% → {v['target_mastery_after']}%."
        )

    return MethodologistPackResponse(
        lang="ru",
        source="offline_shield",
        generated_at=generated_at,
        normative_header=(
            "На основании Приказа Министра просвещения РК от 16.09.2022 № 399 (рег. № 29767, Приложение 52 — ТУП по математике "
            "для 5–6 классов, 5 ч/нед, 170 ч/год) и Аналитического отчёта МП РК / НЦОИ «Талдау» им. А. Байтурсынова "
            "«Комплексный анализ результатов МОДО организаций среднего образования», 2024 г. (ППЗ, уровни A/B/C, разрез ҚАЗ/РУС)"
        ),
        memo_title=f"Аналитическая записка методиста к педсовету: корректировка КТП по цели {v['target_goal']}",
        memo_summary=(
            f"По результатам внутришкольной диагностики в формате МОДО в 5-х классах (n={v['total_students']} учеников, "
            f"{v['total_classes']} класса) по цели {v['target_goal']} («{v['target_title_ru']}») порога освоения ≥ {v['threshold']} баллов "
            f"достигли {v['target_mastery_before']}% обучающихся{unlocks_ru}. {advice_ru}{demo_notice_ru}"
        ),
        key_findings=[
            f"Целевая тема: {v['target_goal']} — освоение {v['target_mastery_before']}% (n={v['total_students']}){unlocks_ru}.",
            f"Сравнение изданий (FairMatch): {fairmatch_text_ru}",
            f"Тема-донор: {v['donor_goal']} («{v['donor_title_ru']}») освоена на уровне {v['donor_mastery_before']}% при {v['donor_hours_before']} ч повторения.",
        ],
        fairmatch_verdict=fairmatch_text_ru,
        ktp_decision=decision_ru,
        lesson_title=f"Поминутный план 45-минутного урока повторения ({v['target_goal']})",
        lesson_goal=f"{v['target_title_ru']} (переход Уровень A → B → C по МОДО-2024 и связка с читательской грамотностью)",
        lesson_stages=_build_lesson_stages(v["target_goal"], "ru"),
        verified_numbers=v,
    )


def _passes_numeric_guard(pack: _LlmMethodologistPack, v: dict) -> bool:
    """Verify key deterministic numbers appear accurately in LLM-generated text."""
    combined = " ".join(
        [
            pack.memo_title,
            pack.memo_summary,
            *pack.key_findings,
            pack.fairmatch_verdict,
            pack.ktp_decision,
        ]
    )
    required_tokens = [
        str(v["target_goal"]),
        str(v["donor_goal"]),
        str(v["total_students"]),
        f"{v['target_mastery_before']}",
        f"{v['target_mastery_after']}",
    ]
    no_raw_keys = ("is_synthetic_demo" not in combined) and ("pair_count" not in combined)
    return (
        all(tok in combined for tok in required_tokens)
        and str(v["target_goal"]) in pack.memo_summary
        and no_raw_keys
        and len(pack.lesson_stages) >= 3
    )


async def generate_methodologist_pack(
    lang: LangCode,
    overview: OverviewResponse,
    comparison: CompareEditionsResponse,
    rebalance: RebalanceResponse,
) -> MethodologistPackResponse:
    verified = _extract_verified_numbers(overview, comparison, rebalance)
    kz_tz = timezone(timedelta(hours=5))
    generated_at = datetime.now(kz_tz).strftime("%d.%m.%Y %H:%M (UTC+5)")

    if not _has_live_gemini():
        return _offline_methodologist_pack(lang, verified, generated_at)

    lang_name = (
        "Kazakh (official pedagogical terminology: ББЖМ, Үлгілік оқу бағдарламасы, КТЖ, МЖМБС)"
        if lang == "kz"
        else "Russian (official Kazakhstan school methodologist style)"
    )
    prompt = (
        f"You are an expert Kazakhstan school methodologist assistant.\n"
        f"Write an official analytical memo for the pedagogical council and a 4-stage 45-minute remedial lesson plan "
        f"STRICTLY in {lang_name}.\n"
        f"CRITICAL RULE: Do NOT invent or alter ANY number. Use ONLY the exact verified JSON numbers below. "
        f"Always mention the target_goal code in memo_summary. Never output raw JSON field names (such as is_synthetic_demo or pair_count) in prose. "
        f"Describe the hours forecast strictly as a scenario model (α=0.75, sensitivity range α=0.50..1.00), NOT a guarantee. "
        f"When comparing editions, use the unified gain metric (Δ) and mention that the raw post-score ranking differs only if post_score_reversal is true; do not call it Simpson's paradox. "
        f"If is_synthetic_demo is true, explicitly note that data are synthetic demo data. "
        f"Describe only the hour changes listed in plan_changes; if it is empty, do not propose any transfer. "
        f"If pair_count == 1, note that 1 class per edition does not separate textbook effect from teacher/class effect.\n"
        f"Cite RK Order #399 (16.09.2022, reg #29767, Appendix 52, 5h/week, 170h/year) and MODO-2024 Analytical Report (levels A/B/C).\n\n"
        f"Verified JSON:\n{json.dumps(verified, ensure_ascii=False)}"
    )

    def _call_sync() -> _LlmMethodologistPack:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=GEMINI_API_KEY)
        resp = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=_LlmMethodologistPack,
                temperature=0.2,
            ),
        )
        return _LlmMethodologistPack.model_validate_json(resp.text)

    try:
        parsed = await asyncio.wait_for(asyncio.to_thread(_call_sync), timeout=LLM_TIMEOUT_SEC + 0.3)
        if not _passes_numeric_guard(parsed, verified):
            return _offline_methodologist_pack(lang, verified, generated_at)
        offline_ref = _offline_methodologist_pack(lang, verified, generated_at)
        return MethodologistPackResponse(
            lang=lang,
            source="gemini",
            generated_at=generated_at,
            normative_header=offline_ref.normative_header,
            memo_title=parsed.memo_title,
            memo_summary=parsed.memo_summary,
            key_findings=parsed.key_findings,
            fairmatch_verdict=parsed.fairmatch_verdict,
            ktp_decision=parsed.ktp_decision,
            lesson_title=parsed.lesson_title,
            lesson_goal=parsed.lesson_goal,
            lesson_stages=[
                LessonStage(
                    time_range=s.time_range,
                    title=s.title,
                    modo_level=s.modo_level,
                    activity=s.activity,
                )
                for s in parsed.lesson_stages
            ],
            verified_numbers=verified,
        )
    except Exception:
        return _offline_methodologist_pack(lang, verified, generated_at)
