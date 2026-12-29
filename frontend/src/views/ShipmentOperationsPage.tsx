import { Suspense, lazy, useEffect, useState } from "react";
import { Box, Radar } from "lucide-react";
import { PanelFallback, SegmentedTabs } from "../components/ui";
import { useI18n } from "../i18n";

const CarrierSlotRadarPanel = lazy(() =>
  import("../components/CarrierSlotRadarPanel").then((m) => ({
    default: m.CarrierSlotRadarPanel,
  }))
);
const LclConsolidationStudio = lazy(() =>
  import("../components/LclConsolidationStudio").then((m) => ({
    default: m.LclConsolidationStudio,
  }))
);

export type OperationsSubTab = "radar" | "lcl";

interface Props {
  activeSubTab?: OperationsSubTab;
  onSubTabChange?: (tab: OperationsSubTab) => void;
}

export function ShipmentOperationsPage({ activeSubTab, onSubTabChange }: Props) {
  const { lang } = useI18n();
  const isZhCN = lang === "zh-CN";
  const isZhTW = lang === "zh-TW";
  const tx = (en: string, cn: string, tw: string) => (isZhTW ? tw : isZhCN ? cn : en);
  const [tab, setTab] = useState<OperationsSubTab>(activeSubTab ?? "radar");

  useEffect(() => {
    if (activeSubTab) setTab(activeSubTab);
  }, [activeSubTab]);

  const selectTab = (next: OperationsSubTab) => {
    setTab(next);
    onSubTabChange?.(next);
  };

  return (
    <div className="space-y-4">
      <SegmentedTabs
        fitOnMobile
        ariaLabel={tx("Shipment Operations workbenches", "货代运营子工作台", "貨代營運子工作台")}
        activeId={tab}
        onChange={selectTab}
        items={[
          {
            id: "radar",
            domId: "ops-tab-radar",
            panelId: "ops-tabpanel",
            testId: "ops-tab-radar",
            label: tx("Carrier Slot Radar", "承运人放舱监控雷达", "承運人放艙監控雷達"),
            icon: <Radar className="h-4 w-4" aria-hidden="true" />,
          },
          {
            id: "lcl",
            domId: "ops-tab-lcl",
            panelId: "ops-tabpanel",
            testId: "ops-tab-lcl",
            label: tx("LCL 3D Consolidation Studio", "LCL 3D 智能排箱工作台", "LCL 3D 智慧排箱工作台"),
            icon: <Box className="h-4 w-4" aria-hidden="true" />,
          },
        ]}
      />

      <div
        id="ops-tabpanel"
        role="tabpanel"
        aria-labelledby={tab === "radar" ? "ops-tab-radar" : "ops-tab-lcl"}
      >
        {tab === "radar" ? (
          <Suspense
            fallback={
              <PanelFallback
                label={tx("Loading Carrier Slot Radar…", "正在加载承运人放舱雷达…", "正在載入承運人放艙雷達…")}
                minHeightClass="min-h-[420px]"
              />
            }
          >
            <CarrierSlotRadarPanel viewMode="radar" />
          </Suspense>
        ) : (
          <Suspense
            fallback={
              <PanelFallback
                label={tx(
                  "Loading LCL 3D Consolidation Studio…",
                  "正在加载 LCL 3D 智能排箱工作台…",
                  "正在載入 LCL 3D 智慧排箱工作台…"
                )}
                minHeightClass="min-h-[480px]"
              />
            }
          >
            <LclConsolidationStudio />
          </Suspense>
        )}
      </div>
    </div>
  );
}
