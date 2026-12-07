import { useCallback, useEffect, useState } from "react";
import { apiClient } from "@/api/client";
import { AICopilotDrawer } from "@/components/ai/AICopilotDrawer";
import { Sidebar } from "@/components/layout/Sidebar";
import { Topbar } from "@/components/layout/Topbar";
import { AIAnalystPage } from "@/pages/AIAnalystPage";
import { DataManagementPage } from "@/pages/DataManagementPage";
import { HeatMapPage } from "@/pages/HeatMapPage";
import { HistoricalTrendsPage } from "@/pages/HistoricalTrendsPage";
import { OverviewPage } from "@/pages/OverviewPage";
import { ReportsPage } from "@/pages/ReportsPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { WardAnalysisPage } from "@/pages/WardAnalysisPage";
import type { CityOut, DashboardResponse, NavPageId, SystemStatusResponse } from "@/types/api";

export function App() {
  const [activePage, setActivePage] = useState<NavPageId>("ai-analyst");
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [copilotOpen, setCopilotOpen] = useState(false);
  const [devMode, setDevMode] = useState<boolean>(
    () => localStorage.getItem("urbanheat_dev_mode") === "true"
  );

  const [cities, setCities] = useState<CityOut[]>([]);
  const [selectedCityId, setSelectedCityId] = useState<number | null>(null);
  const [focusedWardId, setFocusedWardId] = useState<number | null>(null);
  const [pendingAiQuestion, setPendingAiQuestion] = useState<{
    id: number;
    text: string;
    wardId?: number | null;
  } | null>(null);
  const [dataVersion, setDataVersion] = useState(0);

  const [dashboard, setDashboard] = useState<DashboardResponse | null>(null);
  const [dashboardLoading, setDashboardLoading] = useState(false);
  const [dashboardError, setDashboardError] = useState<string | null>(null);

  const [systemStatus, setSystemStatus] = useState<SystemStatusResponse | null>(null);

  const loadCitiesAndStatus = useCallback(async (focusCityId?: number) => {
    try {
      const [cityList, sys] = await Promise.all([
        apiClient.getCities(),
        apiClient.getSystemStatus(),
      ]);
      setCities(cityList);
      setSystemStatus(sys);
      setSelectedCityId((prev) => {
        if (focusCityId && cityList.some((c) => c.city_id === focusCityId)) return focusCityId;
        if (prev && cityList.some((c) => c.city_id === prev)) return prev;
        return cityList.length > 0 ? cityList[0].city_id : null;
      });
      setDataVersion((v) => v + 1);
    } catch (err) {
      setDashboardError(err instanceof Error ? err.message : "Failed to connect to API");
    }
  }, []);

  useEffect(() => {
    loadCitiesAndStatus();
  }, [loadCitiesAndStatus]);

  useEffect(() => {
    if (!selectedCityId) {
      setDashboard(null);
      return;
    }
    let active = true;
    setDashboardLoading(true);
    setDashboardError(null);
    apiClient
      .getDashboard(selectedCityId)
      .then((res) => {
        if (!active) return;
        setDashboard(res);
      })
      .catch((err) => {
        if (!active) return;
        setDashboardError(err instanceof Error ? err.message : "Failed to load city dashboard");
      })
      .finally(() => {
        if (active) setDashboardLoading(false);
      });
    return () => {
      active = false;
    };
  }, [selectedCityId, dataVersion]);

  const toggleDevMode = () => {
    setDevMode((prev) => {
      const next = !prev;
      localStorage.setItem("urbanheat_dev_mode", String(next));
      if (!next && activePage === "settings") {
        setActivePage("ai-analyst");
      }
      return next;
    });
  };

  const visibleNotifications = (systemStatus?.notifications ?? []).filter(
    (n) => devMode || (n.id !== "llm-missing" && n.id !== "sqlite-mode")
  );

  const handleAskAi = (prompt: string, wardId?: number | null) => {
    if (wardId !== undefined) {
      setFocusedWardId(wardId);
    }
    setPendingAiQuestion({ id: Date.now(), text: prompt, wardId });
    setActivePage("ai-analyst");
  };

  const renderPage = () => {
    switch (activePage) {
      case "overview":
        return (
          <OverviewPage
            dashboard={dashboard}
            loading={dashboardLoading}
            error={dashboardError}
            devMode={devMode}
            onGoToSettings={() => setActivePage("settings")}
            onGoToDataManagement={() => setActivePage("data-management")}
            onInspectWardOnMap={(wardId) => {
              setFocusedWardId(wardId);
              setActivePage("heatmap");
            }}
            onAskAi={handleAskAi}
          />
        );
      case "heatmap":
        return (
          <HeatMapPage
            cityId={selectedCityId}
            initialWardId={focusedWardId}
            onCompareWard={(wardId) => {
              setFocusedWardId(wardId);
              setActivePage("wards");
            }}
            onAskAiAboutWard={(wardId) => {
              setFocusedWardId(wardId);
              setActivePage("ai-analyst");
            }}
            onAskAi={handleAskAi}
          />
        );
      case "data-management":
        return (
          <DataManagementPage
            cities={cities}
            selectedCityId={selectedCityId}
            onDataUpdated={loadCitiesAndStatus}
            onNavigate={setActivePage}
          />
        );
      case "wards":
        return (
          <WardAnalysisPage
            cityId={selectedCityId}
            focusedWardId={focusedWardId}
          />
        );
      case "historical":
        return (
          <HistoricalTrendsPage
            cityId={selectedCityId}
          />
        );
      case "ai-analyst":
        return (
          <AIAnalystPage
            city={cities.find((c) => c.city_id === selectedCityId) ?? null}
            focusedWardId={focusedWardId}
            pendingQuestion={pendingAiQuestion}
            onConsumePendingQuestion={() => setPendingAiQuestion(null)}
            onInspectWardOnMap={(wardId) => {
              setFocusedWardId(wardId);
              setActivePage("heatmap");
            }}
            devMode={devMode}
          />
        );
      case "reports":
        return (
          <ReportsPage
            city={cities.find((c) => c.city_id === selectedCityId) ?? null}
          />
        );
      case "settings":
        return devMode ? (
          <SettingsPage status={systemStatus} />
        ) : (
          <AIAnalystPage
            city={cities.find((c) => c.city_id === selectedCityId) ?? null}
            focusedWardId={focusedWardId}
            pendingQuestion={pendingAiQuestion}
            onConsumePendingQuestion={() => setPendingAiQuestion(null)}
            onInspectWardOnMap={(wardId) => {
              setFocusedWardId(wardId);
              setActivePage("heatmap");
            }}
            devMode={false}
          />
        );
    }
  };

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      <Sidebar
        activePage={activePage}
        onNavigate={setActivePage}
        mobileOpen={mobileNavOpen}
        onCloseMobile={() => setMobileNavOpen(false)}
        devMode={devMode}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar
          cities={cities}
          selectedCityId={selectedCityId}
          onSelectCity={(cid) => {
            setSelectedCityId(cid);
            setFocusedWardId(null);
          }}
          notifications={visibleNotifications}
          onOpenMobileNav={() => setMobileNavOpen(true)}
          onOpenCopilot={() => setCopilotOpen(true)}
          devMode={devMode}
          onToggleDevMode={toggleDevMode}
        />

        <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6 lg:p-8">{renderPage()}</main>
      </div>

      <AICopilotDrawer
        open={copilotOpen}
        onClose={() => setCopilotOpen(false)}
        city={cities.find((c) => c.city_id === selectedCityId) ?? null}
        focusedWardId={focusedWardId}
        devMode={devMode}
        onOpenFullAdvisor={() => setActivePage("ai-analyst")}
        onInspectWard={(wardId) => {
          setFocusedWardId(wardId);
          setActivePage("heatmap");
        }}
      />
    </div>
  );
}

export default App;
