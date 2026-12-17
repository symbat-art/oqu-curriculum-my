import { useState } from "react";
import {
  AlertOctagon,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Scale,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ErrorBar,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { CompareEditionsResponse, GoalSummary, LangCode, TrafficLight } from "../types/api";
import { formatEdition, formatEditionShort, formatHours, formatPValue } from "../utils/format";

interface FairMatchArenaProps {
  comparison: CompareEditionsResponse;
  goals: GoalSummary[];
  selectedGoal: string;
  onSelectGoal: (code: string) => void;
  onSelectEditions?: (editionA: string, editionB: string) => void;
  uiLang: LangCode;
}

function trafficBadge(light: TrafficLight, isKz: boolean) {
  if (light === "green") {
    return (
      <span className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-full bg-emerald-50 px-3 py-1 text-xs font-bold text-emerald-800 ring-1 ring-emerald-200">
        <span className="h-2 w-2 shrink-0 rounded-full bg-emerald-600" />
        {isKz ? "Сенімділік жоғары" : "Высокая надёжность"}
      </span>
    );
  }
  if (light === "yellow") {
    return (
      <span className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-full bg-amber-50 px-3 py-1 text-xs font-bold text-amber-800 ring-1 ring-amber-300">
        <span className="h-2 w-2 shrink-0 rounded-full bg-amber-500" />
        {isKz ? "Шектеулі сенім" : "Ограниченное доверие"}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-full bg-rose-50 px-3 py-1 text-xs font-bold text-rose-800 ring-1 ring-rose-200">
      <span className="h-2 w-2 shrink-0 rounded-full bg-rose-600" />
      {isKz ? "Дерек жеткіліксіз" : "Данных недостаточно"}
    </span>
  );
}

export function FairMatchArena({
  comparison,
  goals,
  selectedGoal,
  onSelectGoal,
  onSelectEditions,
  uiLang,
}: FairMatchArenaProps) {
  const [mode, setMode] = useState<"naive" | "fair">("fair");
  const [showLoco, setShowLoco] = useState(false);
  const isKz = uiLang === "kz";

  const naiveChartData = comparison.naive_comparison.map((n) => ({
    name: formatEdition(n.textbook_edition, uiLang),
    mean_post: n.mean_post,
    mastery_rate: n.mastery_rate,
    edition: n.textbook_edition,
  }));

  const fairChartData = comparison.class_metrics.map((c) => {
    const errMinus = Number((c.mean_gain - c.gain_ci_low).toFixed(2));
    const errPlus = Number((c.gain_ci_high - c.mean_gain).toFixed(2));
    return {
      name: `${c.class_name} (${formatEditionShort(c.textbook_edition, uiLang)})`,
      mean_gain: c.mean_gain,
      errorY: [Math.max(0, errMinus), Math.max(0, errPlus)],
      edition: c.textbook_edition,
      isSmall: c.is_small_sample,
      class_name: c.class_name,
    };
  });

  const mainPair = comparison.fair_match_pairs[0];
  const naivePostWinnerLabel = formatEdition(comparison.naive_post_winner, uiLang);
  const fairWinnerLabel = formatEdition(comparison.fair_match_winner, uiLang);
  const fairPostWinnerLabel = formatEdition(comparison.fair_match_post_winner, uiLang);
  const naiveEd1 = comparison.naive_comparison[0];
  const naiveEd2 = comparison.naive_comparison[1];
  const sortedEditions = Array.from(
    new Set(comparison.class_metrics.map((c) => c.textbook_edition))
  ).sort();
  const secondEdition = sortedEditions[1] ?? "Edition_2";

  return (
    <section id="step-2" className="scroll-mt-32 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
      {/* Header & Mode Switch */}
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-100 pb-4">
        <div>
          <span className="text-xs font-bold uppercase tracking-wider text-brand-700">
            {isKz
              ? "2-қадам • Басылымдарды әділ салыстыру"
              : "Шаг 2 • Честное сравнение изданий учебников"}
          </span>
          <h2 className="mt-0.5 text-xl font-extrabold text-ink">
            {isKz
              ? "Оқулық басылымдары: Шикі орташа ↔ FairMatch"
              : "Арена сравнения: Наивный Excel ↔ FairMatch"}
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            <span className="code-chip font-semibold text-ink">{comparison.goal_code}</span>:{" "}
            {isKz ? comparison.goal_title_kz : comparison.goal_title_ru}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <select
            value={selectedGoal}
            onChange={(e) => onSelectGoal(e.target.value)}
            className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm font-semibold text-ink outline-none focus:border-brand-700"
          >
            {goals.map((g) => (
              <option key={g.goal_code} value={g.goal_code}>
                {g.goal_code} ({g.mastery_rate}%)
              </option>
            ))}
          </select>

          <div className="inline-flex max-w-full flex-wrap rounded-xl border border-slate-200 bg-slate-100 p-1 text-xs font-bold">
            <button
              type="button"
              onClick={() => setMode("naive")}
              className={`rounded-lg px-3 py-2 transition sm:whitespace-nowrap ${
                mode === "naive"
                  ? "bg-rose-700 text-white shadow-sm"
                  : "text-slate-700 hover:text-ink"
              }`}
            >
              {isKz ? "Шикі салыстыру (қате)" : "Наивное сравнение (ошибка)"}
            </button>
            <button
              type="button"
              onClick={() => setMode("fair")}
              className={`rounded-lg px-3 py-2 transition sm:whitespace-nowrap ${
                mode === "fair"
                  ? "bg-brand-700 text-white shadow-sm"
                  : "text-slate-700 hover:text-ink"
              }`}
            >
              {isKz ? "FairMatch (әділ)" : "Сопоставимые классы (FairMatch)"}
            </button>
          </div>
        </div>
      </div>

      {mode === "naive" ? (
        <div className="mt-5 space-y-5">
          <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-rose-950">
            <div className="flex items-start gap-3">
              <AlertOctagon className="mt-0.5 h-5 w-5 shrink-0 text-rose-700" />
              <div>
                <h3 className="text-base font-bold">
                  {isKz
                    ? `Әдіснамалық қате: шикі орташа қорытынды балл бойынша ${naivePostWinnerLabel} алда көрінеді!`
                    : `Методологическая ловушка: по сырому итоговому баллу кажется, что ${naivePostWinnerLabel} лучше!`}
                </h3>
                <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-rose-900">
                  {(isKz ? comparison.naive_warnings_kz : comparison.naive_warnings_ru).map(
                    (w, idx) => (
                      <li key={idx}>{w}</li>
                    )
                  )}
                </ul>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            {comparison.naive_comparison.map((ed) => (
              <div
                key={ed.textbook_edition}
                className={`rounded-xl border p-4 ${
                  ed.textbook_edition === comparison.naive_winner
                    ? "border-brand-200 bg-brand-50/40"
                    : "border-slate-200 bg-slate-50/40"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-base font-bold text-ink">
                    {formatEdition(ed.textbook_edition, uiLang)}
                  </span>
                  <span className="num-tabular whitespace-nowrap rounded-md bg-white px-2.5 py-0.5 text-xs font-semibold text-slate-700 ring-1 ring-slate-200">
                    n={ed.n} ({ed.classes_included.join(", ")})
                  </span>
                </div>
                <div className="mt-3 grid grid-cols-3 gap-2">
                  <div className="rounded-lg bg-white p-2.5 ring-1 ring-slate-200/80">
                    <div className="text-xs text-slate-500">
                      {isKz ? "Қорытынды" : "Средний итог"}
                    </div>
                    <div className="num-tabular mt-0.5 text-lg font-extrabold text-ink">
                      {ed.mean_post}
                    </div>
                  </div>
                  <div className="rounded-lg bg-white p-2.5 ring-1 ring-slate-200/80">
                    <div className="text-xs text-slate-500">
                      {isKz ? "Өсім (Δ)" : "Прирост (Δ)"}
                    </div>
                    <div className="num-tabular mt-0.5 text-lg font-extrabold text-brand-700">
                      +{ed.mean_gain}
                    </div>
                  </div>
                  <div className="rounded-lg bg-white p-2.5 ring-1 ring-slate-200/80">
                    <div className="text-xs text-slate-500">
                      {isKz ? "Меңгеру" : "Освоение"}
                    </div>
                    <div className="num-tabular mt-0.5 text-lg font-extrabold text-ink">
                      {ed.mastery_rate}%
                    </div>
                  </div>
                </div>
                <div className="mt-3 text-xs text-slate-600">
                  {isKz ? "Тілдер:" : "Языки:"} <b>{ed.languages_included.join(" + ")}</b> •{" "}
                  {isKz ? "Кіріс:" : "Вход:"} <b className="num-tabular">{ed.mean_pre}</b> •{" "}
                  {isKz ? "Сағат:" : "Часы:"}{" "}
                  <b>{isKz ? ed.actual_hours_range.replace(" ч", " сағ") : ed.actual_hours_range}</b>
                </div>
              </div>
            ))}

            <div className="h-60 rounded-xl border border-slate-200 bg-white p-4">
              <div className="mb-2 text-xs font-semibold text-slate-600">
                {isKz
                  ? "Шикі орташа балл (бастапқы деңгей ескерілмеген)"
                  : "Сырой итоговый балл (без учёта входного уровня)"}
              </div>
              <ResponsiveContainer width="100%" height="88%">
                <BarChart data={naiveChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="name" tick={{ fontSize: 12, fill: "#475569" }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 12, fill: "#475569" }} />
                  <Tooltip
                    contentStyle={{
                      borderRadius: "10px",
                      borderColor: "#cbd5e1",
                      fontSize: "13px",
                    }}
                    formatter={(value: number) => [
                      `${value} ${isKz ? "балл" : "б."}`,
                      isKz ? "Шикі орташа" : "Средний итог",
                    ]}
                  />
                  <Bar dataKey="mean_post" isAnimationActive={false} radius={[6, 6, 0, 0]}>
                    {naiveChartData.map((entry) => (
                      <Cell
                        key={entry.edition}
                        fill={entry.edition === secondEdition ? "#0f766e" : "#64748b"}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      ) : (
        <div className="mt-5 space-y-5">
          {comparison.available_editions.length > 2 && onSelectEditions && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-sm text-amber-950">
              <div className="flex items-start gap-2">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                <span>{isKz ? comparison.editions_warning_kz : comparison.editions_warning_ru}</span>
              </div>
              <div className="flex items-center gap-2 text-xs font-semibold">
                <select
                  value={comparison.selected_editions[0] ?? comparison.available_editions[0]}
                  onChange={(e) => {
                    const nextA = e.target.value;
                    const curB = comparison.selected_editions[1] ?? comparison.available_editions[1];
                    const nextB =
                      nextA === curB
                        ? comparison.available_editions.find((ed) => ed !== nextA) ?? curB
                        : curB;
                    onSelectEditions(nextA, nextB);
                  }}
                  className="rounded-lg border border-amber-300 bg-white px-2.5 py-1.5 text-xs font-semibold text-ink"
                >
                  {comparison.available_editions.map((ed) => (
                    <option key={ed} value={ed}>
                      {formatEdition(ed, uiLang)}
                    </option>
                  ))}
                </select>
                <span>vs</span>
                <select
                  value={comparison.selected_editions[1] ?? comparison.available_editions[1]}
                  onChange={(e) => {
                    const nextB = e.target.value;
                    const curA = comparison.selected_editions[0] ?? comparison.available_editions[0];
                    const nextA =
                      nextB === curA
                        ? comparison.available_editions.find((ed) => ed !== nextB) ?? curA
                        : curA;
                    onSelectEditions(nextA, nextB);
                  }}
                  className="rounded-lg border border-amber-300 bg-white px-2.5 py-1.5 text-xs font-semibold text-ink"
                >
                  {comparison.available_editions.map((ed) => (
                    <option key={ed} value={ed}>
                      {formatEdition(ed, uiLang)}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          )}

          {/* Same-metric contrast banner: raw post-score vs matched pair */}
          {comparison.post_score_reversal_detected && mainPair && (
            <div className="rounded-xl border border-emerald-200 bg-emerald-50/80 p-4">
              <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
                <div className="flex items-start gap-3">
                  <Sparkles className="mt-0.5 h-5 w-5 shrink-0 text-emerald-700" />
                  <div>
                    <h3 className="text-base font-extrabold text-emerald-950">
                      {isKz
                        ? `Шикі қорытынды балл жаңылыстырады: FairMatch жұбында ${fairPostWinnerLabel} жоғары`
                        : `Сырой итоговый балл вводит в заблуждение: в паре FairMatch выше ${fairPostWinnerLabel}`}
                    </h3>
                    <p className="mt-1 text-sm text-emerald-900">
                      {isKz
                        ? `Қорытынды балл бойынша шикі деректе ${naivePostWinnerLabel} алда болғанымен (${naiveEd1?.mean_post ?? "—"} vs ${naiveEd2?.mean_post ?? "—"}), ${mainPair.edition_1_class.class_name} пен ${mainPair.edition_2_class.class_name} 1-ге-1 жұбында ${fairWinnerLabel} қорытынды баллда да (${mainPair.edition_2_class.mean_post} vs ${mainPair.edition_1_class.mean_post}), өсімде де (+${Math.abs(mainPair.diff_gain)} б.) жоғары.`
                        : `По среднему итогу в сырых данных выше ${naivePostWinnerLabel} (${naiveEd1?.mean_post ?? "—"} vs ${naiveEd2?.mean_post ?? "—"}), но в паре 1-к-1 ${mainPair.edition_1_class.class_name} vs ${mainPair.edition_2_class.class_name} (${mainPair.language}, ${formatHours(mainPair.edition_1_class.actual_hours, uiLang)}) выше ${fairWinnerLabel}: и по итогу (${mainPair.edition_2_class.mean_post} vs ${mainPair.edition_1_class.mean_post}), и по приросту Δ (+${Math.abs(mainPair.diff_gain)} б.).`}
                    </p>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2 text-xs font-semibold">
                  <span className="num-tabular whitespace-nowrap rounded-lg bg-rose-100/90 px-2.5 py-1.5 text-rose-900">
                    {isKz ? "Шикі итог:" : "Сырой итог:"} {naivePostWinnerLabel} ({naiveEd1?.mean_post} vs {naiveEd2?.mean_post})
                  </span>
                  <span className="text-emerald-700">→</span>
                  <span className="num-tabular whitespace-nowrap rounded-lg bg-white px-2.5 py-1.5 text-emerald-900 ring-1 ring-emerald-300">
                    FairMatch: {fairPostWinnerLabel} ({mainPair.edition_2_class.mean_post} vs {mainPair.edition_1_class.mean_post})
                  </span>
                </div>
              </div>
            </div>
          )}

          {/* FairMatch Pair + Chart */}
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
            <div className="space-y-4 lg:col-span-6">
              {mainPair ? (
                <div className="rounded-xl border border-brand-200 bg-brand-50/30 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Scale className="h-4 w-4 shrink-0 text-brand-700" />
                      <span className="text-sm font-bold text-ink">
                        {isKz ? "1-ге-1 жұп:" : "Пара 1-к-1:"}{" "}
                        <span className="num-tabular text-brand-800">
                          {mainPair.edition_1_class.class_name} vs {mainPair.edition_2_class.class_name}
                        </span>
                        <span className="ml-2 text-xs font-medium text-slate-500">
                          ({comparison.independent_classes_count}{" "}
                          {isKz ? "тәуелсіз сынып" : "независимых класса"})
                        </span>
                      </span>
                    </div>
                    {trafficBadge(mainPair.traffic_light, isKz)}
                  </div>

                  <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
                    {[mainPair.edition_1_class, mainPair.edition_2_class].map((cls) => {
                      const isWinner = cls.textbook_edition === mainPair.winner_edition;
                      return (
                        <div
                          key={cls.class_name}
                          className={`rounded-xl border p-3.5 ${
                            isWinner
                              ? "border-emerald-300 bg-white shadow-sm ring-1 ring-emerald-200"
                              : "border-slate-200 bg-white"
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-sm font-extrabold text-ink">
                              {cls.class_name} • {formatEdition(cls.textbook_edition, uiLang)}
                            </span>
                            {isWinner && (
                              <span className="rounded-md bg-emerald-100 px-2 py-0.5 text-xs font-bold text-emerald-900">
                                {isKz ? "Жұпта жоғары" : "Выше в паре"}
                              </span>
                            )}
                          </div>
                          <div className="mt-3 space-y-2 text-xs">
                            <div className="flex items-center justify-between gap-2">
                              <span className="text-slate-500">
                                {isKz ? "Тіл / Сағат:" : "Параметры:"}
                              </span>
                              <span className="num-tabular whitespace-nowrap font-semibold text-ink">
                                {cls.language} • {formatHours(cls.actual_hours, uiLang)} • n={cls.n}
                              </span>
                            </div>
                            <div className="flex items-center justify-between gap-2">
                              <span className="text-slate-500">
                                {isKz ? "Кіріс → Қорытынды:" : "Вход → Итог:"}
                              </span>
                              <span className="num-tabular whitespace-nowrap font-semibold text-ink">
                                {cls.mean_pre} → {cls.mean_post}
                              </span>
                            </div>
                            <div className="flex items-baseline justify-between gap-2">
                              <span className="text-slate-500">
                                {isKz ? "Өсім (Δ):" : "Прирост (Δ):"}
                              </span>
                              <div className="text-right">
                                <span className="num-tabular text-sm font-extrabold text-brand-700">
                                  +{cls.mean_gain} {isKz ? "б." : "б."}
                                </span>
                                <div className="num-tabular text-xs text-slate-500">
                                  95% {isKz ? "СА" : "ДИ"} [{cls.gain_ci_low}..{cls.gain_ci_high}]
                                </div>
                              </div>
                            </div>
                            <div className="flex items-center justify-between gap-2 border-t border-slate-100 pt-1.5">
                              <span className="text-slate-500">
                                {isKz ? "Сағат ПӘК:" : "КПД часа:"}
                              </span>
                              <span className="num-tabular whitespace-nowrap font-bold text-emerald-700">
                                +{cls.efficiency_per_hour} {isKz ? "б./сағ" : "б./ч"}
                              </span>
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>

                  <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-lg bg-white px-3.5 py-2.5 text-sm ring-1 ring-slate-200">
                    <span className="text-slate-600">
                      {isKz ? "Бутстрап 95% СА (B=2000):" : "Bootstrap 95% ДИ разницы (B=2000):"}
                    </span>
                    <span className="num-tabular font-bold text-emerald-700">
                      {mainPair.diff_gain > 0 ? `+${mainPair.diff_gain}` : mainPair.diff_gain}{" "}
                      {isKz ? "балл" : "б."} [{mainPair.diff_gain_ci_low > 0 ? `+${mainPair.diff_gain_ci_low}` : mainPair.diff_gain_ci_low} ..{" "}
                      {mainPair.diff_gain_ci_high > 0 ? `+${mainPair.diff_gain_ci_high}` : mainPair.diff_gain_ci_high}] •{" "}
                      {formatPValue(mainPair.p_value)}
                    </span>
                  </div>
                  <div className="mt-2 rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600">
                    <span className="font-semibold text-slate-700">
                      {isKz ? "Талдау бірлігі:" : "Единица анализа:"}
                    </span>{" "}
                    {isKz ? comparison.analysis_unit_kz : comparison.analysis_unit_ru}
                  </div>
                  {comparison.fair_match_pairs.length < 2 && (
                    <div className="mt-2.5 flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50/80 px-3 py-2 text-xs text-amber-900">
                      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                      <span>
                        {isKz
                          ? "Бір басылымға 1 сынып: жұптағы айырма статистикалық маңызды, бірақ мұғалім/сынып әсерін бөлу үшін ≥ 2 параллель қажет."
                          : "1 класс на издание: разница значима в паре, но эффект учебника нельзя отделить от эффекта учителя/класса без ≥ 2 параллелей."}
                      </span>
                    </div>
                  )}
                </div>
              ) : (
                <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
                  {isKz
                    ? "Бұл мақсат бойынша бір тілде және жақын кіріс баллда жұп табылмады."
                    : "По выбранному допуску сопоставимая пара классов не найдена."}
                </div>
              )}

              {/* Isolated Classes */}
              <div className="space-y-2.5">
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500">
                  {isKz
                    ? "Оқшауланған сыныптар (неге араластыруға болмайды)"
                    : "Изолированные классы (почему нельзя смешивать)"}
                </h4>
                {comparison.isolated_classes.map((iso) => (
                  <div
                    key={iso.class_name}
                    className={`rounded-xl border p-3.5 ${
                      iso.is_small_sample
                        ? "border-amber-300 bg-amber-50/70"
                        : "border-slate-200 bg-slate-50"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-base font-extrabold text-ink">
                          {iso.class_name}
                        </span>
                        <span className="rounded-md bg-white px-2.5 py-0.5 text-xs font-semibold text-slate-700 ring-1 ring-slate-200">
                          {iso.language} • {formatEdition(iso.textbook_edition, uiLang)}
                        </span>
                        {iso.is_small_sample && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-amber-200 px-2.5 py-0.5 text-xs font-bold text-amber-950">
                            <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                            {isKz ? `Аз таңдама (n=${iso.n} < 15)` : `Малая выборка (n=${iso.n} < 15)`}
                          </span>
                        )}
                        {iso.reason_codes.includes("unequal_hours") && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-slate-200 px-2.5 py-0.5 text-xs font-semibold text-slate-800">
                            <Clock className="h-3.5 w-3.5 shrink-0" />
                            {formatHours(iso.actual_hours, uiLang)}
                          </span>
                        )}
                      </div>
                      <span className="num-tabular text-sm font-semibold text-slate-700">
                        {iso.mean_pre} → {iso.mean_post} (Δ={iso.mean_gain > 0 ? `+${iso.mean_gain}` : iso.mean_gain})
                      </span>
                    </div>
                    <p className="mt-1.5 text-sm text-slate-700">
                      {isKz ? iso.reason_kz : iso.reason_ru}
                    </p>
                  </div>
                ))}
              </div>
            </div>

            {/* Right: ErrorBar Chart & Language Strata Trust */}
            <div className="space-y-4 lg:col-span-6">
              <div className="h-72 rounded-xl border border-slate-200 bg-white p-4">
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                  <span className="text-sm font-bold text-ink">
                    {isKz
                      ? "Сыныптар бойынша өсім (Δ) және 95% сенім аралығы"
                      : "Прирост по классам (Δ балла) с 95% Bootstrap ДИ"}
                  </span>
                  <span className="text-xs text-slate-500">
                    {isKz ? "Қызғылт сары = аз таңдама" : "Янтарный = малая выборка"}
                  </span>
                </div>
                <ResponsiveContainer width="100%" height="86%">
                  <BarChart data={fairChartData} margin={{ top: 14, right: 16, left: 0, bottom: 5 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="name" interval={0} tick={{ fontSize: 12, fill: "#475569" }} />
                    <YAxis domain={[0, (dataMax: number) => Math.max(20, Math.ceil(dataMax + 5))]} tick={{ fontSize: 12, fill: "#475569" }} />
                    <Tooltip
                      contentStyle={{
                        borderRadius: "10px",
                        borderColor: "#cbd5e1",
                        fontSize: "13px",
                      }}
                      formatter={(value: number) => [
                        `+${value} ${isKz ? "балл" : "б."}`,
                        isKz ? "Орташа өсім (Δ)" : "Средний прирост (Δ)",
                      ]}
                    />
                    <Bar dataKey="mean_gain" isAnimationActive={false} radius={[6, 6, 0, 0]}>
                      <ErrorBar dataKey="errorY" width={6} strokeWidth={2} stroke="#111827" />
                      {fairChartData.map((entry) => (
                        <Cell
                          key={entry.class_name}
                          fill={
                            entry.isSmall
                              ? "#d97706"
                              : entry.edition === secondEdition
                              ? "#0f766e"
                              : "#64748b"
                          }
                        />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>

              {/* Language Strata Traffic Lights */}
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                {comparison.language_strata.map((st) => (
                  <div key={st.language} className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-sm font-extrabold text-ink">
                        {isKz ? `${st.language} тілдік стратасы` : `Языковая страта ${st.language}`}
                      </span>
                      {trafficBadge(st.traffic_light, isKz)}
                    </div>
                    <p className="mt-2 text-sm leading-snug text-slate-600">
                      {isKz ? st.summary_kz : st.summary_ru}
                    </p>
                  </div>
                ))}
              </div>

              {/* Stress-test Toggle */}
              <div>
                <button
                  type="button"
                  onClick={() => setShowLoco((v) => !v)}
                  className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2 text-xs font-semibold text-slate-700 transition hover:bg-slate-100"
                >
                  <ShieldCheck className="h-4 w-4 shrink-0 text-brand-700" />
                  {showLoco
                    ? isKz
                      ? "Leave-One-Class-Out стресс-тестін жасыру"
                      : "Скрыть стресс-тест вывода (Leave-One-Class-Out)"
                    : isKz
                    ? "Қорытындының тұрақтылығын тексеру (Leave-One-Class-Out)"
                    : "Стресс-тест вывода (Leave-One-Class-Out)"}
                </button>

                {showLoco && (
                  <div className="mt-3 overflow-x-auto rounded-xl border border-slate-200">
                    <table className="w-full text-left text-sm">
                      <thead className="bg-slate-50 text-xs font-semibold text-slate-500">
                        <tr>
                          <th className="px-3.5 py-2.5">{isKz ? "Алынған сынып" : "Исключён класс"}</th>
                          <th className="px-3.5 py-2.5">FairMatch</th>
                          <th className="px-3.5 py-2.5">{isKz ? "Δ (95% СА)" : "Δ (95% ДИ)"}</th>
                          <th className="px-3.5 py-2.5">{isKz ? "Тұрақтылық" : "Устойчивость"}</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {comparison.loco_stress_test.map((row) => (
                          <tr key={row.dropped_class}>
                            <td className="num-tabular whitespace-nowrap px-3.5 py-2.5 font-bold text-ink">
                              -{row.dropped_class} (n={row.remaining_n})
                            </td>
                            <td className="whitespace-nowrap px-3.5 py-2.5 font-semibold">
                              {row.fair_match_winner ? formatEdition(row.fair_match_winner, uiLang) : "—"}
                            </td>
                            <td className="num-tabular whitespace-nowrap px-3.5 py-2.5">
                              {row.diff_gain !== null
                                ? `${row.diff_gain > 0 ? "+" : ""}${row.diff_gain} [${row.ci_low}..${row.ci_high}]`
                                : "—"}
                            </td>
                            <td className="px-3.5 py-2.5">
                              {row.verdict_stable ? (
                                <span className="inline-flex items-center gap-1 whitespace-nowrap font-semibold text-emerald-700">
                                  <CheckCircle2 className="h-4 w-4 shrink-0" />
                                  {isKz ? "Тұрақты" : "Устойчив"}
                                </span>
                              ) : (
                                <span className="text-slate-600">
                                  {isKz ? row.note_kz : row.note_ru}
                                </span>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
