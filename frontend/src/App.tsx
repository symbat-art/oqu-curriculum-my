import { useCallback, useEffect, useRef, useState } from "react";
import { AlertCircle } from "lucide-react";
import {
  fetchCompareEditions,
  fetchOverview,
  fetchSampleTasks,
  generateMethodologistPack,
  postRebalance,
} from "./api/client";
import { CsvInspectorModal } from "./components/CsvInspectorModal";
import { FairMatchArena } from "./components/FairMatchArena";
import { GoalRadarGrid } from "./components/GoalRadarGrid";
import { HeaderBar } from "./components/HeaderBar";
import { KtpRebalancer } from "./components/KtpRebalancer";
import { MethodologistMemo } from "./components/MethodologistMemo";
import { TaskMapperDrawer } from "./components/TaskMapperDrawer";
import { TeachingGuide } from "./components/TeachingGuide";
import type {
  CompareEditionsResponse,
  LangCode,
  MethodologistPackResponse,
  OverviewResponse,
  RebalanceResponse,
  TaskItem,
} from "./types/api";

export function App() {
  const [uiLang, setUiLang] = useState<LangCode>("ru");
  const [memoLang, setMemoLang] = useState<LangCode>("ru");
  const [threshold, setThreshold] = useState<number>(60);
  const [selectedGoal, setSelectedGoal] = useState<string>("5.1.2.16");
  const [editionPair, setEditionPair] = useState<[string, string] | null>(null);
  const [activeStep, setActiveStep] = useState<1 | 2 | 3>(1);
  const [datasetVersion, setDatasetVersion] = useState<number>(0);

  const [overview, setOverview] = useState<OverviewResponse | null>(null);
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [comparison, setComparison] = useState<CompareEditionsResponse | null>(null);
  const [rebalance, setRebalance] = useState<RebalanceResponse | null>(null);
  const [isOptimized, setIsOptimized] = useState<boolean>(true);
  const [memoPack, setMemoPack] = useState<MethodologistPackResponse | null>(null);

  const [tasksOpen, setTasksOpen] = useState(false);
  const [csvOpen, setCsvOpen] = useState(false);
  const [rebalanceLoading, setRebalanceLoading] = useState(false);
  const [memoLoading, setMemoLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Hours chosen by the methodologist; kept across goal and threshold changes
  const allocationsRef = useRef<Record<string, number> | null>(null);

  const applyRebalance = useCallback((reb: RebalanceResponse) => {
    allocationsRef.current = Object.fromEntries(
      reb.goals_plan.map((g) => [g.goal_code, g.hours_after])
    );
    setRebalance(reb);
    setIsOptimized(reb.goals_plan.some((g) => g.hours_diff !== 0));
    setMemoPack(null); // a memo built for another plan would be stale
  }, []);

  useEffect(() => {
    fetchSampleTasks().then(setTasks).catch(() => {});
  }, []);

  const loadMainData = useCallback(async () => {
    try {
      setError(null);
      const [ov, cmp] = await Promise.all([
        fetchOverview(threshold),
        fetchCompareEditions(
          selectedGoal,
          5.0,
          threshold,
          editionPair?.[0],
          editionPair?.[1]
        ),
      ]);
      setOverview(ov);
      setComparison(cmp);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка загрузки данных с сервера FastAPI");
    }
  }, [threshold, selectedGoal, editionPair, datasetVersion]);

  useEffect(() => {
    loadMainData();
  }, [loadMainData]);

  useEffect(() => {
    let stale = false;
    const saved = allocationsRef.current;
    postRebalance(
      saved
        ? { custom_allocations: saved, threshold }
        : { donor_goal: "5.1.2.17", target_goal: "5.1.2.16", hours_delta: 1, threshold }
    )
      .then((reb) => {
        if (!stale) applyRebalance(reb);
      })
      .catch((err) => {
        if (!stale) setError(err instanceof Error ? err.message : "Ошибка расчёта часов");
      });
    return () => {
      stale = true;
    };
  }, [threshold, datasetVersion, applyRebalance]);

  function handleJumpStep(step: 1 | 2 | 3) {
    setActiveStep(step);
    const el = document.getElementById(`step-${step}`);
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }

  function handleJumpToCompare(code: string) {
    setSelectedGoal(code);
    handleJumpStep(2);
  }

  async function handleAutoOptimize() {
    setRebalanceLoading(true);
    try {
      const reb = await postRebalance({
        donor_goal: "5.1.2.17",
        target_goal: "5.1.2.16",
        hours_delta: 1,
        threshold,
      });
      applyRebalance(reb);
    } finally {
      setRebalanceLoading(false);
    }
  }

  async function handleResetRebalance() {
    setRebalanceLoading(true);
    try {
      const reb = await postRebalance({
        donor_goal: "5.1.2.17",
        target_goal: "5.1.2.16",
        hours_delta: 0,
        threshold,
      });
      applyRebalance(reb);
    } finally {
      setRebalanceLoading(false);
    }
  }

  async function handleAdjustHour(goalCode: string, delta: number) {
    if (!rebalance) return;
    const allocations: Record<string, number> = {};
    for (const g of rebalance.goals_plan) {
      allocations[g.goal_code] = g.hours_after;
    }

    if (delta > 0) {
      const candidates = rebalance.goals_plan
        .filter((g) => g.goal_code !== goalCode && g.hours_after > 0)
        .sort((a, b) => (a.goal_code === "5.1.2.17" ? -1 : b.hours_after - a.hours_after));
      if (candidates.length === 0) return;
      allocations[goalCode] += 1;
      allocations[candidates[0].goal_code] -= 1;
    } else {
      if (allocations[goalCode] <= 0) return;
      const receiver =
        goalCode !== "5.1.2.16" && allocations["5.1.2.16"] !== undefined
          ? "5.1.2.16"
          : rebalance.goals_plan.find((g) => g.goal_code !== goalCode)?.goal_code;
      if (!receiver) return;
      allocations[goalCode] -= 1;
      allocations[receiver] += 1;
    }

    setRebalanceLoading(true);
    try {
      const reb = await postRebalance({
        custom_allocations: allocations,
        threshold,
      });
      applyRebalance(reb);
    } finally {
      setRebalanceLoading(false);
    }
  }

  async function handleGenerateMemo(lang: LangCode) {
    setMemoLang(lang);
    setMemoLoading(true);
    try {
      const targetCode = rebalance?.target_goal ?? "5.1.2.16";
      const targetRow = rebalance?.goals_plan.find((g) => g.goal_code === targetCode);
      const activeDelta = Math.max(targetRow?.hours_diff ?? 1, 1);
      const pack = await generateMethodologistPack({
        lang,
        donor_goal: rebalance?.donor_goal ?? "5.1.2.17",
        target_goal: targetCode,
        hours_delta: activeDelta,
        threshold,
        baseline_tol: 5.0,
        custom_allocations: allocationsRef.current ?? undefined,
      });
      setMemoPack(pack);
    } finally {
      setMemoLoading(false);
    }
  }

  function handleMemoLangChange(lang: LangCode) {
    setMemoLang(lang);
    if (memoPack) {
      handleGenerateMemo(lang);
    }
  }

  return (
    <div className="min-h-screen bg-canvas pb-20">
      <HeaderBar
        uiLang={uiLang}
        onLangChange={setUiLang}
        threshold={threshold}
        onThresholdChange={setThreshold}
        datasetSource={overview?.dataset_source ?? "synthetic_modo_5grade.csv"}
        totalStudents={overview?.total_students ?? 92}
        onOpenTasks={() => setTasksOpen(true)}
        onOpenCsv={() => setCsvOpen(true)}
        activeStep={activeStep}
        onJumpStep={handleJumpStep}
      />

      <main className="mx-auto mt-6 max-w-6xl space-y-8 px-4 sm:px-6">
        {error && (
          <div className="flex items-center gap-3 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm font-medium text-rose-800">
            <AlertCircle className="h-5 w-5 shrink-0 text-rose-600" />
            <div>
              <div>{error}</div>
              <div className="text-xs text-rose-600">
                Убедитесь, что FastAPI-бэкенд запущен на порту 8000.
              </div>
            </div>
          </div>
        )}

        {overview && (
          <GoalRadarGrid
            overview={overview}
            tasks={tasks}
            uiLang={uiLang}
            selectedGoal={selectedGoal}
            onSelectGoal={setSelectedGoal}
            onJumpToCompare={handleJumpToCompare}
            onOpenTasks={() => setTasksOpen(true)}
          />
        )}

        {overview && (
          <TeachingGuide uiLang={uiLang} threshold={threshold} datasetVersion={datasetVersion} />
        )}

        {overview && comparison && (
          <FairMatchArena
            comparison={comparison}
            goals={overview.goals}
            selectedGoal={selectedGoal}
            onSelectGoal={setSelectedGoal}
            onSelectEditions={(edA, edB) => setEditionPair([edA, edB])}
            uiLang={uiLang}
          />
        )}

        {rebalance && (
          <KtpRebalancer
            rebalance={rebalance}
            uiLang={uiLang}
            isOptimized={isOptimized}
            onAutoOptimize={handleAutoOptimize}
            onReset={handleResetRebalance}
            onAdjustHour={handleAdjustHour}
            loading={rebalanceLoading}
          />
        )}

        <MethodologistMemo
          pack={memoPack}
          uiLang={uiLang}
          memoLang={memoLang}
          loading={memoLoading}
          onMemoLangChange={handleMemoLangChange}
          onGenerate={handleGenerateMemo}
        />
      </main>

      <footer className="no-print mx-auto mt-10 max-w-6xl border-t border-slate-200 px-4 pt-5 text-xs text-slate-500 sm:px-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span>
            {uiLang === "kz"
              ? "Дереккөздер: "
              : "Нормативные источники: "}
            <a
              href="https://adilet.zan.kz/rus/docs/V2200029767"
              target="_blank"
              rel="noreferrer"
              className="font-semibold text-brand-700 underline-offset-2 hover:underline"
            >
              {uiLang === "kz"
                ? "ҚР ОАМ № 399 бұйрығы (Әділет)"
                : "Приказ МП РК № 399 (ИПС «Әділет»)"}
            </a>
            {" • "}
            <span>
              {uiLang === "kz"
                ? "ББЖМ-2024 талдамалық есебі (ҚР ОАМ / А. Байтұрсынұлы атындағы «Талдау» ҰБТЗО, «Математикалық сауаттылық» бөлімі)"
                : "Аналитический отчёт МОДО-2024 (МП РК / НЦОИ «Талдау» им. А. Байтурсынова, разд. «Математическая грамотность»)"}
            </span>
          </span>
          <span className="font-medium text-slate-400">OquPulse • EdTech Case 02</span>
        </div>
      </footer>

      <TaskMapperDrawer
        open={tasksOpen}
        onClose={() => setTasksOpen(false)}
        uiLang={uiLang}
      />

      <CsvInspectorModal
        open={csvOpen}
        onClose={() => setCsvOpen(false)}
        uiLang={uiLang}
        onDatasetChanged={() => {
          setMemoPack(null);
          setEditionPair(null);
          allocationsRef.current = null;
          setRebalance(null);
          setDatasetVersion((v) => v + 1);
        }}
      />
    </div>
  );
}

export default App;
