import { CheckCircle2, Database, KeyRound, ShieldAlert } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { SystemStatusResponse } from "@/types/api";

interface SettingsPageProps {
  status: SystemStatusResponse | null;
}

export function SettingsPage({ status }: SettingsPageProps) {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Settings &amp; Integrations</h1>
        <p className="mt-1 text-sm text-slate-500">
          Database backend, heat classification thresholds, and external API credential readiness.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Database className="h-4 w-4 text-sky-600" />
              Database &amp; Spatial Engine
            </CardTitle>
            <CardDescription>Active SQLAlchemy persistence configuration</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <div className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50 p-3">
              <span className="text-slate-600">Backend Engine</span>
              <span className="font-semibold text-slate-900">
                {status?.database_backend ?? "Checking..."}
              </span>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50 p-3">
              <span className="text-slate-600">PostGIS Extension</span>
              <Badge variant={status?.postgis_active ? "default" : "secondary"}>
                {status?.postgis_active ? "Active" : "Fallback Mode (Configure PostgreSQL)"}
              </Badge>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>LST Heat Classification Thresholds</CardTitle>
            <CardDescription>Configured via environment variables (°C surface temperature)</CardDescription>
          </CardHeader>
          <CardContent className="grid grid-cols-3 gap-3 text-center">
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-3">
              <p className="text-[11px] font-medium text-amber-800">Moderately Warm</p>
              <p className="mt-1 text-lg font-bold text-amber-900">
                &ge; {status?.thresholds_celsius?.moderately_warm ?? 34}°C
              </p>
            </div>
            <div className="rounded-lg border border-orange-200 bg-orange-50 p-3">
              <p className="text-[11px] font-medium text-orange-800">Hot (Hotspot)</p>
              <p className="mt-1 text-lg font-bold text-orange-900">
                &ge; {status?.thresholds_celsius?.hot ?? 38}°C
              </p>
            </div>
            <div className="rounded-lg border border-red-200 bg-red-50 p-3">
              <p className="text-[11px] font-medium text-red-800">Extremely Hot</p>
              <p className="mt-1 text-lg font-bold text-red-900">
                &ge; {status?.thresholds_celsius?.extremely_hot ?? 42}°C
              </p>
            </div>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <KeyRound className="h-4 w-4 text-emerald-600" />
            API Keys &amp; Satellite Connector Status
          </CardTitle>
          <CardDescription>
            Credentials are read securely from backend <code className="text-slate-700">.env</code> and never exposed to the browser.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          {(status?.credentials ?? []).map((cred) => (
            <div
              key={cred.service}
              className="flex flex-col justify-between gap-2 rounded-lg border border-slate-200 p-4 sm:flex-row sm:items-center"
            >
              <div>
                <div className="flex items-center gap-2">
                  <p className="text-sm font-semibold text-slate-900">{cred.service}</p>
                  <Badge variant={cred.configured ? "default" : "warning"}>
                    {cred.configured ? "Configured" : "Not Configured"}
                  </Badge>
                </div>
                <p className="mt-1 text-xs text-slate-600">{cred.role}</p>
                <p className="mt-0.5 text-xs text-slate-500">{cred.notes}</p>
              </div>
              {cred.configured ? (
                <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-600" />
              ) : (
                <ShieldAlert className="h-5 w-5 shrink-0 text-amber-500" />
              )}
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
