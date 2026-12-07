import { useEffect, useMemo } from "react";
import L from "leaflet";
import { CircleMarker, GeoJSON, MapContainer, TileLayer, Tooltip as LeafletTooltip, useMap } from "react-leaflet";
import "leaflet/dist/leaflet.css";

import type { WardFeatureProperties, WardGeoJSONFeature } from "@/types/api";

export type MapLayerMode = "lst" | "boundaries" | "vegetation" | "ndvi" | "hotspots";

interface UrbanHeatMapProps {
  features: WardGeoJSONFeature[];
  centerLat: number;
  centerLon: number;
  layerMode: MapLayerMode;
  showThermalCircles: boolean;
  selectedWardId: number | null;
  thresholds: Record<string, number>;
  onSelectWard: (wardId: number) => void;
}

function getLstColor(avgLst: number | null, thresholds: Record<string, number>): string {
  if (avgLst === null) return "#cbd5e1";
  const extreme = thresholds.extremely_hot ?? 42;
  const hot = thresholds.hot ?? 38;
  const moderate = thresholds.moderately_warm ?? 34;
  if (avgLst >= extreme) return "#dc2626"; // Red: Extremely hot
  if (avgLst >= hot) return "#f97316"; // Orange: Hot
  if (avgLst >= moderate) return "#eab308"; // Yellow: Moderately warm
  return "#10b981"; // Green: Cooler areas
}

function getVegetationColor(vegPct: number | null): string {
  if (vegPct === null) return "#cbd5e1";
  if (vegPct >= 40) return "#047857";
  if (vegPct >= 25) return "#10b981";
  if (vegPct >= 15) return "#84cc16";
  return "#f59e0b";
}

function getNdviColor(ndvi: number | null): string {
  if (ndvi === null) return "#cbd5e1";
  if (ndvi >= 0.45) return "#065f46";
  if (ndvi >= 0.30) return "#10b981";
  if (ndvi >= 0.18) return "#facc15";
  return "#ea580c";
}

function computeFeatureCentroid(geometry: GeoJSON.Geometry): [number, number] | null {
  try {
    const layer = L.geoJSON(geometry);
    const bounds = layer.getBounds();
    if (!bounds.isValid()) return null;
    const center = bounds.getCenter();
    return [center.lat, center.lng];
  } catch {
    return null;
  }
}

function FitMapBounds({
  features,
  centerLat,
  centerLon,
}: {
  features: WardGeoJSONFeature[];
  centerLat: number;
  centerLon: number;
}) {
  const map = useMap();

  useEffect(() => {
    if (features.length === 0) {
      map.setView([centerLat, centerLon], 12);
      return;
    }
    try {
      const fc: GeoJSON.FeatureCollection = {
        type: "FeatureCollection",
        features: features as unknown as GeoJSON.Feature[],
      };
      const bounds = L.geoJSON(fc).getBounds();
      if (bounds.isValid()) {
        map.fitBounds(bounds, { padding: [24, 24] });
      }
    } catch {
      map.setView([centerLat, centerLon], 12);
    }
  }, [features, centerLat, centerLon, map]);

  return null;
}

export function UrbanHeatMap({
  features,
  centerLat,
  centerLon,
  layerMode,
  showThermalCircles,
  selectedWardId,
  thresholds,
  onSelectWard,
}: UrbanHeatMapProps) {
  const geojsonKey = useMemo(
    () => `${layerMode}-${selectedWardId ?? "none"}-${features.map((f) => `${f.properties.ward_id}:${f.properties.average_lst}`).join(",")}`,
    [layerMode, selectedWardId, features]
  );

  const centroids = useMemo(
    () =>
      features
        .map((f) => ({
          props: f.properties,
          center: computeFeatureCentroid(f.geometry),
        }))
        .filter((item): item is { props: WardFeatureProperties; center: [number, number] } => item.center !== null),
    [features]
  );

  const styleFeature = (feature?: GeoJSON.Feature): L.PathOptions => {
    const props = feature?.properties as WardFeatureProperties | undefined;
    if (!props) return { color: "#475569", weight: 1.5, fillOpacity: 0.35 };

    const isSelected = props.ward_id === selectedWardId;
    let fillColor = "#cbd5e1";
    let fillOpacity = 0.62;
    let color = isSelected ? "#0f172a" : "#ffffff";
    let weight = isSelected ? 3.5 : 1.75;

    if (layerMode === "lst") {
      fillColor = getLstColor(props.average_lst, thresholds);
    } else if (layerMode === "boundaries") {
      fillColor = isSelected ? "#0284c7" : "#94a3b8";
      fillOpacity = isSelected ? 0.35 : 0.14;
      color = isSelected ? "#0369a1" : "#334155";
      weight = isSelected ? 3 : 2;
    } else if (layerMode === "vegetation") {
      fillColor = getVegetationColor(props.vegetation_percentage);
    } else if (layerMode === "ndvi") {
      fillColor = getNdviColor(props.ndvi);
    } else if (layerMode === "hotspots") {
      if (props.hotspot_status) {
        fillColor = getLstColor(props.average_lst, thresholds);
        fillOpacity = 0.78;
        color = isSelected ? "#0f172a" : "#991b1b";
        weight = isSelected ? 3.5 : 2.5;
      } else {
        fillColor = "#e2e8f0";
        fillOpacity = 0.25;
        color = "#94a3b8";
      }
    }

    return {
      color,
      weight,
      fillColor,
      fillOpacity,
    };
  };

  return (
    <div className="relative h-[380px] w-full overflow-hidden rounded-xl border border-slate-200 bg-slate-100 sm:h-[540px]">
      <MapContainer
        center={[centerLat, centerLon]}
        zoom={12}
        scrollWheelZoom
        className="h-full w-full z-10"
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <FitMapBounds features={features} centerLat={centerLat} centerLon={centerLon} />

        {features.length > 0 && (
          <GeoJSON
            key={geojsonKey}
            data={
              {
                type: "FeatureCollection",
                features,
              } as unknown as GeoJSON.GeoJsonObject
            }
            style={styleFeature}
            onEachFeature={(feature, layer) => {
              const props = feature.properties as WardFeatureProperties;
              const lstTxt = props.average_lst !== null ? `${props.average_lst.toFixed(1)}°C` : "No data";
              const vegTxt =
                props.vegetation_percentage !== null
                  ? `${props.vegetation_percentage.toFixed(1)}%`
                  : "—";
              const ndviTxt = props.ndvi !== null ? props.ndvi.toFixed(3) : "—";

              layer.bindTooltip(
                `<div style="font-family: Inter, sans-serif; font-size: 12px;">
                  <strong>${props.ward_name}</strong><br/>
                  Mean LST: <b>${lstTxt}</b> (${props.heat_category})<br/>
                  Vegetation: ${vegTxt} &middot; NDVI: ${ndviTxt}
                </div>`,
                { sticky: true }
              );

              layer.on({
                click: () => onSelectWard(props.ward_id),
              });
            }}
          />
        )}

        {/* Optional thermal hotspot / intensity overlay circles */}
        {showThermalCircles &&
          centroids.map(({ props, center }) => {
            if (props.average_lst === null) return null;
            if (layerMode === "hotspots" && !props.hotspot_status) return null;
            const color = getLstColor(props.average_lst, thresholds);
            const radius = Math.max(10, Math.min(28, (props.average_lst - 25) * 1.4));
            return (
              <CircleMarker
                key={`circle-${props.ward_id}`}
                center={center}
                radius={radius}
                pathOptions={{
                  color,
                  fillColor: color,
                  fillOpacity: 0.35,
                  weight: props.hotspot_status ? 2 : 1,
                }}
                eventHandlers={{
                  click: () => onSelectWard(props.ward_id),
                }}
              >
                <LeafletTooltip>
                  {props.ward_name}: {props.average_lst.toFixed(1)}°C
                </LeafletTooltip>
              </CircleMarker>
            );
          })}
      </MapContainer>
    </div>
  );
}
