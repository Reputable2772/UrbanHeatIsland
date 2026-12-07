import {
  BarChart3,
  Bot,
  Database,
  FileText,
  Flame,
  LayoutDashboard,
  Map,
  Settings,
  TrendingUp,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils";
import type { NavPageId } from "@/types/api";

interface NavItem {
  id: NavPageId;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  phaseBadge?: string;
}

const NAV_ITEMS: NavItem[] = [
  { id: "ai-analyst", label: "AI Urban Advisor", icon: Bot, phaseBadge: "Core" },
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "heatmap", label: "Heat Map", icon: Map },
  { id: "wards", label: "Ward Analysis", icon: BarChart3 },
  { id: "historical", label: "Historical Trends", icon: TrendingUp },
  { id: "reports", label: "Reports", icon: FileText },
  { id: "data-management", label: "Data Management", icon: Database },
  { id: "settings", label: "Settings", icon: Settings, phaseBadge: "Dev" },
];

interface SidebarProps {
  activePage: NavPageId;
  onNavigate: (page: NavPageId) => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  devMode: boolean;
}

export function Sidebar({
  activePage,
  onNavigate,
  mobileOpen,
  onCloseMobile,
  devMode,
}: SidebarProps) {
  const visibleItems = NAV_ITEMS.filter((item) => item.id !== "settings" || devMode);
  const navList = (
    <div className="flex h-full flex-col bg-white">
      <div className="flex h-16 items-center justify-between border-b border-slate-200 px-5">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-emerald-600 text-white shadow-sm">
            <Flame className="h-5 w-5" />
          </div>
          <div>
            <p className="text-sm font-bold tracking-tight text-slate-900">UrbanHeat</p>
            <p className="text-[11px] font-medium text-slate-500">UHI Intelligence</p>
          </div>
        </div>
        <button
          type="button"
          onClick={onCloseMobile}
          className="rounded-md p-1 text-slate-500 hover:bg-slate-100 lg:hidden"
          aria-label="Close navigation"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
        <p className="px-3 pb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
          Analytics Modules
        </p>
        {visibleItems.map((item) => {
          const Icon = item.icon;
          const isActive = activePage === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                onNavigate(item.id);
                onCloseMobile();
              }}
              className={cn(
                "flex w-full items-center justify-between rounded-lg px-3 py-2.5 text-left text-sm font-medium transition-colors",
                isActive
                  ? "bg-emerald-50 text-emerald-800 ring-1 ring-emerald-200/80"
                  : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
              )}
            >
              <span className="flex items-center gap-3">
                <Icon
                  className={cn("h-4 w-4 shrink-0", isActive ? "text-emerald-600" : "text-slate-400")}
                />
                <span className="truncate">{item.label}</span>
              </span>
              {item.phaseBadge && (
                <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-500">
                  {item.phaseBadge}
                </span>
              )}
            </button>
          );
        })}
      </nav>

      <div className="border-t border-slate-200 p-4">
        <div className="rounded-lg bg-slate-50 p-3 text-xs text-slate-600">
          <p className="font-semibold text-slate-800">Thermal vs. Air Temp</p>
          <p className="mt-1 leading-relaxed text-slate-500">
            Satellite LST measures ground surface skin temperature, distinct from ambient human heat exposure.
          </p>
        </div>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop sidebar */}
      <aside className="hidden w-64 shrink-0 border-r border-slate-200 bg-white lg:block">
        {navList}
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-slate-900/40" onClick={onCloseMobile} />
          <aside className="relative z-10 w-72 max-w-[85vw] border-r border-slate-200 bg-white shadow-xl">
            {navList}
          </aside>
        </div>
      )}
    </>
  );
}
