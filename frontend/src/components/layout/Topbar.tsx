import { useState } from "react";
import { Bell, Bot, Flame, MapPin, Menu, Sparkles, UserCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import type { CityOut, SystemNotification } from "@/types/api";

interface TopbarProps {
  cities: CityOut[];
  selectedCityId: number | null;
  onSelectCity: (cityId: number) => void;
  notifications: SystemNotification[];
  onOpenMobileNav: () => void;
  onOpenCopilot: () => void;
  devMode: boolean;
  onToggleDevMode: () => void;
}

export function Topbar({
  cities,
  selectedCityId,
  onSelectCity,
  notifications,
  onOpenMobileNav,
  onOpenCopilot,
  devMode,
  onToggleDevMode,
}: TopbarProps) {
  const [showNotifications, setShowNotifications] = useState(false);
  const [showProfile, setShowProfile] = useState(false);

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur">
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
        {/* Left: Mobile menu + Brand (mobile) + City Selector */}
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={onOpenMobileNav}
            className="rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-50 lg:hidden"
            aria-label="Open menu"
          >
            <Menu className="h-4 w-4" />
          </button>

          <div className="flex items-center gap-2 lg:hidden">
            <Flame className="h-5 w-5 text-emerald-600" />
            <span className="text-sm font-bold text-slate-900">UrbanHeat</span>
          </div>

          <div className="flex items-center gap-2">
            <MapPin className="h-4 w-4 text-sky-600" />
            <Select
              aria-label="Select City"
              value={selectedCityId ?? ""}
              onChange={(e) => {
                const val = Number(e.target.value);
                if (!Number.isNaN(val) && val > 0) onSelectCity(val);
              }}
              className="min-w-[190px]"
            >
              {cities.length === 0 ? (
                <option value="">No cities loaded</option>
              ) : (
                cities.map((c) => (
                  <option key={c.city_id} value={c.city_id}>
                    {c.city_name} ({c.state})
                  </option>
                ))
              )}
            </Select>
          </div>
        </div>

        {/* Right: AI Copilot + Notifications + Profile */}
        <div className="flex flex-wrap items-center gap-2.5">
          <Button
            type="button"
            size="sm"
            onClick={onOpenCopilot}
            className="h-9 gap-1.5 bg-emerald-600 text-xs font-medium text-white shadow-sm hover:bg-emerald-700"
          >
            <Bot className="h-3.5 w-3.5" />
            <span>Ask Gemini</span>
            <Sparkles className="h-3 w-3 opacity-85" />
          </Button>

          {/* Notifications */}
          <div className="relative">
            <button
              type="button"
              onClick={() => {
                setShowNotifications((prev) => !prev);
                setShowProfile(false);
              }}
              className="relative flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
              aria-label="Notifications"
            >
              <Bell className="h-4 w-4" />
              {notifications.length > 0 && (
                <span className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-orange-500" />
              )}
            </button>
            {showNotifications && (
              <div className="absolute right-0 mt-2 w-80 rounded-xl border border-slate-200 bg-white p-3 shadow-lg z-40">
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-xs font-semibold text-slate-900">
                    System Notifications ({notifications.length})
                  </span>
                  <button
                    type="button"
                    className="text-xs text-slate-400 hover:text-slate-600"
                    onClick={() => setShowNotifications(false)}
                  >
                    Close
                  </button>
                </div>
                {notifications.length === 0 ? (
                  <p className="text-xs text-slate-500">All services and datasets healthy.</p>
                ) : (
                  <div className="space-y-2">
                    {notifications.map((n) => (
                      <div
                        key={n.id}
                        className="rounded-lg border border-slate-100 bg-slate-50 p-2.5 text-xs"
                      >
                        <p className="font-semibold text-slate-800">{n.title}</p>
                        <p className="mt-0.5 text-slate-600">{n.message}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Profile */}
          <div className="relative">
            <button
              type="button"
              onClick={() => {
                setShowProfile((prev) => !prev);
                setShowNotifications(false);
              }}
              className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-left hover:bg-slate-50"
            >
              <div className="flex h-6 w-6 items-center justify-center rounded-full bg-sky-100 text-sky-700">
                <UserCheck className="h-3.5 w-3.5" />
              </div>
              <div className="hidden sm:block">
                <p className="text-xs font-semibold leading-none text-slate-800">Urban Planner</p>
                <p className="text-[10px] text-slate-500">Municipal Desk</p>
              </div>
            </button>
            {showProfile && (
              <div className="absolute right-0 mt-2 w-64 rounded-xl border border-slate-200 bg-white p-3 text-xs shadow-lg z-40">
                <p className="font-semibold text-slate-900">Municipal Environmental Desk</p>
                <p className="mt-1 text-slate-500">Role: Climate &amp; Urban Heat Planner</p>

                <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-2.5">
                  <div>
                    <p className="font-medium text-slate-800">Developer Mode</p>
                    <p className="text-[10px] text-slate-500">Show Settings &amp; diagnostics</p>
                  </div>
                  <button
                    type="button"
                    role="switch"
                    aria-checked={devMode}
                    aria-label="Toggle Developer Mode"
                    onClick={onToggleDevMode}
                    className={`relative inline-flex h-5 w-9 shrink-0 cursor-pointer items-center rounded-full transition-colors ${
                      devMode ? "bg-emerald-600" : "bg-slate-200"
                    }`}
                  >
                    <span
                      className={`inline-block h-3.5 w-3.5 transform rounded-full bg-white shadow transition-transform ${
                        devMode ? "translate-x-4" : "translate-x-1"
                      }`}
                    />
                  </button>
                </div>

                {devMode && (
                  <p className="mt-2 border-t border-slate-100 pt-2 text-[11px] text-slate-500">
                    API Docs available at <code className="text-slate-700">/docs</code> on backend.
                  </p>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </header>
  );
}
