import { Suspense, lazy, useEffect, useState } from "react";
import { Activity, Clock, FlaskConical, ShieldAlert } from "lucide-react";
import { PanelFallback, SegmentedTabs } from "../components/ui";
import { useI18n } from "../i18n";

const RemediationStressPanel = lazy(() =>
  import("../components/RemediationStressPanel").then((m) => ({
    default: m.RemediationStressPanel,
  }))
);
const StochasticPanel = lazy(() =>
  import("../components/StochasticPanel").then((m) => ({
    default: m.StochasticPanel,
  }))
);
const ValidationPanel = lazy(() =>
  import("../components/ValidationPanel").then((m) => ({
    default: m.ValidationPanel,
  }))
);
const OnlineDecisionLab = lazy(() =>
  import("../components/OnlineDecisionLab").then((m) => ({
    default: m.OnlineDecisionLab,
  }))
);

export type SimulationSubTab = "cvar" | "saa" | "validation" | "online";

interface Props {
  activeSubTab?: SimulationSubTab;
  onSubTabChange?: (tab: SimulationSubTab) => void;
  matrixScenario?: string;
  onMatrixScenarioChange?: (scenario: string) => void;
}

export function SimulationLabPage({
  activeSubTab,
  onSubTabChange,
  matrixScenario,
  onMatrixScenarioChange,
}: Props) {
  const { lang } = useI18n();
  const isZhCN = lang === "zh-CN";
  const isZhTW = lang === "zh-TW";
  const zh = lang.startsWith("zh");
  const tx = (en: string, cn: string, tw: string) => (isZhTW ? tw : isZhCN ? cn : en);
  const [tab, setTab] = useState<SimulationSubTab>(activeSubTab ?? "cvar");

  useEffect(() => {
    if (activeSubTab) setTab(activeSubTab);
  }, [activeSubTab]);

  const selectTab = (next: SimulationSubTab) => {
    setTab(next);
    onSubTabChange?.(next);
  };

  return (
    <div className="space-y-4">
      <SegmentedTabs
        ariaLabel={tx("Simulation Lab modules", "仿真实验室模块", "模擬實驗室模組")}
        activeId={tab}
        onChange={selectTab}
        items={[
          {
            id: "cvar",
            domId: "sim-tab-cvar",
            panelId: "sim-tabpanel",
            testId: "sim-tab-cvar",
            label: tx("Isolated CVaR95 & Stress Lab", "严格隔离 CVaR95 与压力矩阵", "嚴格隔離 CVaR95 與壓力矩陣"),
            icon: <ShieldAlert className="h-4 w-4" aria-hidden="true" />,
          },
          {
            id: "saa",
            domId: "sim-tab-saa",
            panelId: "sim-tabpanel",
            testId: "sim-tab-saa",
            label: tx("Two-Stage SAA & Pareto Frontier", "两阶段 SAA 与 Pareto 前沿", "兩階段 SAA 與 Pareto 前沿"),
            icon: <FlaskConical className="h-4 w-4" aria-hidden="true" />,
          },
          {
            id: "validation",
            domId: "sim-tab-validation",
            panelId: "sim-tabpanel",
            testId: "sim-tab-validation",
            label: tx("Credibility, Drift & Convergence", "可信度、漂移与收敛检验", "可信度、漂移與收斂檢驗"),
            icon: <Activity className="h-4 w-4" aria-hidden="true" />,
          },
          {
            id: "online",
            domId: "sim-tab-online",
            panelId: "sim-tabpanel",
            testId: "sim-tab-online",
            label:
              lang === "ja"
                ? "オンライン意思決定ラボ"
                : lang === "es"
                  ? "Laboratorio de Decisión Online"
                  : tx("Online Decision Lab", "在线决策实验室", "線上決策實驗室"),
            icon: <Clock className="h-4 w-4" aria-hidden="true" />,
          },
        ]}
      />

      <div
        id="sim-tabpanel"
        role="tabpanel"
        aria-labelledby={
          tab === "cvar"
            ? "sim-tab-cvar"
            : tab === "saa"
              ? "sim-tab-saa"
              : tab === "online"
                ? "sim-tab-online"
                : "sim-tab-validation"
        }
      >
        {tab === "cvar" && (
          <Suspense
            fallback={
              <PanelFallback
                label={tx(
                  "Loading Isolated CVaR95 & Remediation Lab…",
                  "正在加载严格隔离 CVaR95 与补救模块…",
                  "正在載入嚴格隔離 CVaR95 與補救模組…"
                )}
                minHeightClass="min-h-[380px]"
              />
            }
          >
            <RemediationStressPanel
              zh={zh}
              selectedScenario={matrixScenario}
              onScenarioChange={onMatrixScenarioChange}
            />
          </Suspense>
        )}

        {tab === "saa" && (
          <Suspense
            fallback={
              <PanelFallback
                label={tx(
                  "Loading Two-Stage SAA & Pareto Frontier…",
                  "正在加载两阶段随机规划与 Pareto 前沿…",
                  "正在載入兩階段隨機規劃與 Pareto 前沿…"
                )}
                minHeightClass="min-h-[380px]"
              />
            }
          >
            <StochasticPanel zh={zh} />
          </Suspense>
        )}

        {tab === "validation" && (
          <Suspense
            fallback={
              <PanelFallback
                label={tx(
                  "Loading Credibility & Drift Validation…",
                  "正在加载实验可信度与漂移验证模块…",
                  "正在載入實驗可信度與漂移驗證模組…"
                )}
                minHeightClass="min-h-[380px]"
              />
            }
          >
            <ValidationPanel zh={zh} />
          </Suspense>
        )}

        {tab === "online" && (
          <Suspense
            fallback={
              <PanelFallback
                label={tx(
                  "Loading Online Decision Lab…",
                  "正在加载在线决策实验室…",
                  "正在載入線上決策實驗室…"
                )}
                minHeightClass="min-h-[380px]"
              />
            }
          >
            <OnlineDecisionLab />
          </Suspense>
        )}
      </div>
    </div>
  );
}
