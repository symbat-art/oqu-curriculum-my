import { useEffect, useState } from "react";
import { Lightbulb } from "lucide-react";
import { fetchDatasetPreview } from "../api/client";
import type { LangCode } from "../types/api";

const GOAL = "5.1.2.16";
const NEAR_BAND = 5;

interface TeachingGuideProps {
  uiLang: LangCode;
  threshold: number;
  datasetVersion: number;
}

function Strip({ label, filled, parts }: { label: string; filled: number; parts: number }) {
  return (
    <div className="flex items-center gap-3">
      <span className="num-tabular w-10 shrink-0 text-sm font-bold text-ink">{label}</span>
      <div className="flex h-7 flex-1 overflow-hidden rounded-md border border-slate-300">
        {Array.from({ length: parts }, (_, i) => (
          <div
            key={i}
            className={`flex-1 border-r border-white last:border-r-0 ${i < filled ? "bg-brand-700" : "bg-slate-100"}`}
          />
        ))}
      </div>
    </div>
  );
}

const TEXT = {
  ru: {
    kicker: "Как обучать сложную тему",
    title: "Сравнение обыкновенных дробей и смешанных чисел",
    mistakesTitle: "Частые ошибки",
    mistakes: [
      "«8 больше 7, значит 3/8 больше 3/7»: сравнивают только знаменатели.",
      "Сравнивают только числители при разных знаменателях.",
      "У смешанных чисел сразу сравнивают дроби и забывают про целую часть.",
    ],
    stepsTitle: "Объяснение в 3 шага",
    steps: [
      "Увидеть: две одинаковые полоски. Какая закрашенная часть длиннее: 3/7 или 5/8?",
      "Посчитать: общий знаменатель 56. 3/7 = 24/56, 5/8 = 35/56.",
      "Сделать вывод: 24 < 35, значит 3/7 < 5/8. Для смешанных чисел сначала сравнить целые части.",
    ],
    tasksTitle: "Задания и ответы",
    tasks: [
      "A. Сравните 3/7 и 5/7. Ответ: 3/7 < 5/7.",
      "B. Сравните 7/12 и 5/8. Ответ: 14/24 < 15/24.",
      "C. Первый мастер делает 5 деталей за 3/4 ч, второй 6 деталей за 5/6 ч. Кто быстрее? Ответ: второй (5/36 ч на деталь против 3/20 ч).",
    ],
    groupsTitle: "Три группы учеников",
    mastered: "Освоили",
    near: "Чуть ниже порога",
    rest: "Нужен разбор с нуля",
    masteredDo: "Задания уровня C, объясняют соседу.",
    nearDo: "Алгоритм из 3 шагов и короткая практика.",
    restDo: "Полоски дробей и разбор в малой группе с учителем.",
    exitTitle: "Проверка в конце урока",
    exit: ["A. 4/9 и 7/9", "B. 2/3 и 3/5", "C. Асхат прочитал 5/6 книги, Айгерим 7/8 такой же книги. Кто больше?"],
    exitAnswers: "Ответы: 4/9 < 7/9; 2/3 > 3/5; Айгерим.",
    note: "Ошибки и приёмы взяты из общей практики обучения дробям, а не из диагностических данных: ответов по отдельным заданиям в таблице нет.",
  },
  kz: {
    kicker: "Күрделі тақырыпты қалай оқыту керек",
    title: "Жай бөлшектер мен аралас сандарды салыстыру",
    mistakesTitle: "Жиі кездесетін қателер",
    mistakes: [
      "«8 саны 7-ден үлкен, демек 3/8 бөлшегі 3/7-ден үлкен»: тек бөлімдерін салыстырады.",
      "Бөлімдері әртүрлі болса да тек алымдарын салыстырады.",
      "Аралас сандарда бүтін бөлігін ұмытып, бірден бөлшектерін салыстырады.",
    ],
    stepsTitle: "3 қадаммен түсіндіру",
    steps: [
      "Көру: бірдей екі жолақ. Қайсысының боялған бөлігі ұзын: 3/7 пе, 5/8 бе?",
      "Есептеу: ортақ бөлім 56. 3/7 = 24/56, 5/8 = 35/56.",
      "Қорыту: 24 < 35, демек 3/7 < 5/8. Аралас сандарда алдымен бүтін бөліктерін салыстыру.",
    ],
    tasksTitle: "Тапсырмалар мен жауаптар",
    tasks: [
      "A. 3/7 және 5/7 бөлшектерін салыстырыңыз. Жауабы: 3/7 < 5/7.",
      "B. 7/12 және 5/8 бөлшектерін салыстырыңыз. Жауабы: 14/24 < 15/24.",
      "C. Бірінші шебер 3/4 сағатта 5 бөлшек, екіншісі 5/6 сағатта 6 бөлшек жасайды. Қайсысы жылдам? Жауабы: екіншісі (бір бөлшекке 5/36 сағ, біріншісінде 3/20 сағ).",
    ],
    groupsTitle: "Оқушылардың үш тобы",
    mastered: "Меңгерген",
    near: "Шектен сәл төмен",
    rest: "Басынан түсіндіру қажет",
    masteredDo: "C деңгейінің тапсырмалары, көршісіне түсіндіреді.",
    nearDo: "3 қадамдық алгоритм және қысқа жаттығу.",
    restDo: "Бөлшек жолақтары және мұғаліммен шағын топта талдау.",
    exitTitle: "Сабақ соңындағы тексеру",
    exit: ["A. 4/9 және 7/9", "B. 2/3 және 3/5", "C. Асхат кітаптың 5/6 бөлігін, Әйгерім дәл сондай кітаптың 7/8 бөлігін оқыды. Кім көп оқыды?"],
    exitAnswers: "Жауаптары: 4/9 < 7/9; 2/3 > 3/5; Әйгерім.",
    note: "Қателер мен тәсілдер бөлшекті оқытудың жалпы тәжірибесінен алынған, диагностика деректерінен емес: кестеде жеке тапсырмалар бойынша жауаптар жоқ.",
  },
};

export function TeachingGuide({ uiLang, threshold, datasetVersion }: TeachingGuideProps) {
  const t = TEXT[uiLang];
  const [scores, setScores] = useState<number[]>([]);

  useEffect(() => {
    let stale = false;
    fetchDatasetPreview({ goal_code: GOAL, limit: 500 })
      .then((res) => {
        // show group sizes only when every student of this goal was returned
        const complete = res.total_matching_rows === res.rows.length;
        if (!stale) setScores(complete ? res.rows.map((r) => Number(r.post_score)) : []);
      })
      .catch(() => {
        if (!stale) setScores([]);
      });
    return () => {
      stale = true;
    };
  }, [datasetVersion]);

  const mastered = scores.filter((s) => s >= threshold).length;
  const near = scores.filter((s) => s < threshold && s >= threshold - NEAR_BAND).length;
  const groups = [
    { name: t.mastered, range: `≥ ${threshold}`, count: mastered, action: t.masteredDo },
    { name: t.near, range: `${threshold - NEAR_BAND}–${threshold}`, count: near, action: t.nearDo },
    { name: t.rest, range: `< ${threshold - NEAR_BAND}`, count: scores.length - mastered - near, action: t.restDo },
  ];

  return (
    <section id="teaching" className="scroll-mt-32 space-y-5 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
      <div>
        <span className="text-xs font-bold uppercase tracking-wider text-brand-700">
          {t.kicker} • <span className="code-chip">{GOAL}</span>
        </span>
        <h2 className="mt-0.5 flex items-center gap-2 text-xl font-extrabold text-ink">
          <Lightbulb className="h-5 w-5 shrink-0 text-brand-700" />
          {t.title}
        </h2>
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <div>
          <h3 className="text-sm font-bold text-ink">{t.mistakesTitle}</h3>
          <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm text-slate-700">
            {t.mistakes.map((m) => (
              <li key={m}>{m}</li>
            ))}
          </ul>
        </div>
        <div>
          <h3 className="text-sm font-bold text-ink">{t.stepsTitle}</h3>
          <ol className="mt-2 list-decimal space-y-1.5 pl-5 text-sm text-slate-700">
            {t.steps.map((s) => (
              <li key={s}>{s}</li>
            ))}
          </ol>
          <div className="mt-3 space-y-2">
            <Strip label="3/7" filled={3} parts={7} />
            <Strip label="5/8" filled={5} parts={8} />
          </div>
        </div>
      </div>

      {scores.length > 0 && (
        <div>
          <h3 className="text-sm font-bold text-ink">{t.groupsTitle}</h3>
          <div className="mt-2 grid grid-cols-1 gap-3 sm:grid-cols-3">
            {groups.map((g) => (
              <div key={g.name} className="rounded-xl border border-slate-200 bg-slate-50 p-3.5">
                <div className="num-tabular text-2xl font-extrabold text-ink">{g.count}</div>
                <div className="text-sm font-bold text-ink">
                  {g.name} <span className="font-normal text-slate-500">({g.range})</span>
                </div>
                <p className="mt-1 text-sm text-slate-600">{g.action}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <div>
          <h3 className="text-sm font-bold text-ink">{t.tasksTitle}</h3>
          <ul className="mt-2 space-y-1.5 text-sm text-slate-700">
            {t.tasks.map((x) => (
              <li key={x}>{x}</li>
            ))}
          </ul>
        </div>
        <div className="rounded-xl border border-brand-200 bg-brand-50/50 p-3.5">
          <h3 className="text-sm font-bold text-ink">{t.exitTitle}</h3>
          <ul className="mt-2 space-y-1 text-sm text-slate-700">
            {t.exit.map((x) => (
              <li key={x}>{x}</li>
            ))}
          </ul>
          <p className="mt-2 text-xs text-slate-500">{t.exitAnswers}</p>
        </div>
      </div>

      <p className="text-xs text-slate-500">{t.note}</p>
    </section>
  );
}
