import React, { useEffect, useMemo, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import {
  CircleMarker,
  GeoJSON,
  ImageOverlay,
  MapContainer,
  Polygon,
  Popup,
  TileLayer,
  useMap,
  useMapEvents,
} from "react-leaflet";
import type { LayerItem } from "../api/client";
import { idbGet, idbSet } from "../utils/storage";

type BasemapMode = "satellite" | "terrain" | "dark";

interface MapViewProps {
  activeLayer: LayerItem | undefined;
  opacity: number;
  footprint: GeoJSON.FeatureCollection | null;
  deposits: GeoJSON.FeatureCollection | null;
  showDeposits: boolean;
  selectedCoord: { lat: number; lon: number } | null;
  panTarget: { lat: number; lon: number; zoom?: number } | null;
  onMapClick: (lat: number, lon: number) => void;
}

/**
 * Build an inverse mask: a world-spanning polygon with the study footprint cut
 * out of it. When rendered as a GeoJSON layer with a dark fill, it hides the
 * rectangular edge of the PNG overlay at zoom-out without clipping the data.
 */
function buildInverseMask(
  footprint: GeoJSON.FeatureCollection
): GeoJSON.Feature<GeoJSON.Polygon | GeoJSON.MultiPolygon> {
  // Large world box in GeoJSON coordinate order [lng, lat]
  const world: GeoJSON.Position[] = [
    [-180, -90],
    [180, -90],
    [180, 90],
    [-180, 90],
    [-180, -90],
  ];

  // Collect all rings from the footprint, reversed so they become holes
  const holes: GeoJSON.Position[][] = [];
  for (const feat of footprint.features) {
    const g = feat.geometry;
    if (g.type === "Polygon") {
      holes.push([...g.coordinates[0]].reverse());
    } else if (g.type === "MultiPolygon") {
      for (const poly of g.coordinates) {
        holes.push([...poly[0]].reverse());
      }
    }
  }

  return {
    type: "Feature",
    properties: {},
    geometry: {
      type: "Polygon",
      coordinates: [world, ...holes],
    },
  };
}

const MapEvents: React.FC<{ onMapClick: (lat: number, lon: number) => void }> = ({
  onMapClick,
}) => {
  useMapEvents({
    click(e) {
      onMapClick(e.latlng.lat, e.latlng.lng);
    },
  });
  return null;
};

const PanController: React.FC<{
  bounds: L.LatLngBoundsExpression | null;
  hasRealBounds: boolean;
  panTarget: { lat: number; lon: number; zoom?: number } | null;
}> = ({ bounds, hasRealBounds, panTarget }) => {
  const map = useMap();
  const fittedRealRef = useRef(false);

  useEffect(() => {
    if (bounds && !fittedRealRef.current) {
      map.fitBounds(bounds, { padding: [10, 10] });
      if (hasRealBounds) fittedRealRef.current = true;
    }
  }, [map, bounds, hasRealBounds]);

  useEffect(() => {
    if (panTarget) {
      map.setView([panTarget.lat, panTarget.lon], panTarget.zoom ?? Math.max(map.getZoom(), 9));
    }
  }, [map, panTarget]);

  useEffect(() => {
    const container = map.getContainer();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(() => {
      map.invalidateSize({ pan: false });
    });
    ro.observe(container);
    return () => ro.disconnect();
  }, [map]);

  return null;
};

const BASEMAPS: Record<BasemapMode, { label: string; url: string; attribution: string }> = {
  satellite: {
    label: "Satellite",
    url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    attribution: "Tiles &copy; Esri &mdash; Source: Esri, Maxar, Earthstar Geographics",
  },
  terrain: {
    label: "Terrain",
    url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}",
    attribution:
      "Tiles &copy; Esri &mdash; Esri, DeLorme, NAVTEQ, TomTom, Intermap, iPC, USGS, FAO, NPS, NRCAN, GeoBase, Kadaster NL, Ordnance Survey, Esri Japan, METI, Esri China (Hong Kong), and the GIS User Community",
  },
  dark: {
    label: "Dark",
    url: "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}",
    attribution: "Tiles &copy; Esri &mdash; Esri, DeLorme, NAVTEQ",
  },
};

export const MapView: React.FC<MapViewProps> = ({
  activeLayer,
  opacity,
  footprint,
  deposits,
  showDeposits,
  selectedCoord,
  panTarget,
  onMapClick,
}) => {
  const [basemap, setBasemap] = useState<BasemapMode>("satellite");
  const [basemapHydrated, setBasemapHydrated] = useState(false);

  useEffect(() => {
    let active = true;
    void idbGet<BasemapMode>("map_basemap").then((saved) => {
      if (!active) return;
      if (saved === "satellite" || saved === "terrain" || saved === "dark") {
        setBasemap(saved);
      }
      setBasemapHydrated(true);
    });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!basemapHydrated) return;
    void idbSet("map_basemap", basemap);
  }, [basemap, basemapHydrated]);

  const { bounds, hasRealBounds } = useMemo(() => {
    if (footprint && footprint.features.length > 0) {
      const fpBounds = L.geoJSON(footprint).getBounds();
      if (fpBounds.isValid()) {
        return {
          bounds: [
            [fpBounds.getSouth(), fpBounds.getWest()],
            [fpBounds.getNorth(), fpBounds.getEast()],
          ] as L.LatLngBoundsExpression,
          hasRealBounds: true,
        };
      }
    }
    if (activeLayer) {
      return {
        bounds: [
          [activeLayer.bounds[0][0], activeLayer.bounds[0][1]],
          [activeLayer.bounds[1][0], activeLayer.bounds[1][1]],
        ] as L.LatLngBoundsExpression,
        hasRealBounds: true,
      };
    }
    return {
      bounds: [
        [-21.7, 132.79],
        [-14.18, 141.52],
      ] as L.LatLngBoundsExpression,
      hasRealBounds: false,
    };
  }, [footprint, activeLayer]);

  const activeBasemap = BASEMAPS[basemap];

  // Build inverse mask once footprint is loaded
  const inverseMask = useMemo(
    () => (footprint ? buildInverseMask(footprint) : null),
    [footprint]
  );

  return (
    <div style={{ position: "relative", width: "100%", height: "100%" }}>
      <div className="map-basemap-bar" role="group" aria-label="Basemap style">
        {(Object.keys(BASEMAPS) as BasemapMode[]).map((mode) => (
          <button
            key={mode}
            type="button"
            className={`basemap-btn ${basemap === mode ? "active" : ""}`}
            onClick={() => setBasemap(mode)}
          >
            {BASEMAPS[mode].label}
          </button>
        ))}
      </div>

      <MapContainer
        center={[-18.0, 137.15]}
        zoom={6}
        minZoom={4}
        maxBounds={[
          [-48, 105],
          [-2, 168],
        ]}
        maxBoundsViscosity={0.85}
        zoomSnap={0.25}
        className="map-container"
        aria-label="IOCG Prospectivity Map"
      >
        <TileLayer
          key={basemap}
          attribution={activeBasemap.attribution}
          url={activeBasemap.url}
          noWrap={true}
        />

        {activeLayer && (
          <ImageOverlay
            key={activeLayer.name}
            url={`/layers/${activeLayer.name}.png`}
            bounds={[
              [activeLayer.bounds[0][0], activeLayer.bounds[0][1]],
              [activeLayer.bounds[1][0], activeLayer.bounds[1][1]],
            ]}
            opacity={opacity}
          />
        )}

        {/* Inverse mask: subtly dims the basemap outside the study footprint */}
        {inverseMask && (
          <GeoJSON
            key={`inverse-mask-${basemap}`}
            data={inverseMask as GeoJSON.GeoJsonObject}
            style={{
              fillColor: basemap === "terrain" ? "#0f172a" : "#05070e",
              fillOpacity: 0.42,
              stroke: false,
              weight: 0,
            }}
            interactive={false}
          />
        )}

        {/* Study-area footprint boundary */}
        {footprint && (
          <GeoJSON
            key="footprint-border"
            data={footprint}
            style={{ color: "#22d3ee", weight: 1.5, fillOpacity: 0, dashArray: "5 4" }}
          />
        )}

        {showDeposits &&
          deposits?.features.map((feat, i) => {
            if (feat.geometry.type !== "Point") return null;
            const [lon, lat] = feat.geometry.coordinates;
            const props = (feat.properties ?? {}) as Record<string, unknown>;
            const isTC = props.district === "Tennant Creek";
            const color = isTC ? "#38bdf8" : "#10b981";
            const popupContent = (
              <Popup>
                <strong>{String(props.name)}</strong>
                <div>{String(props.type)}</div>
                <div>District: {String(props.district)}</div>
                <div>
                  Baseline: {String(props.baseline_score)} · Percentile{" "}
                  {String(props.baseline_percentile)}
                </div>
              </Popup>
            );
            if (isTC) {
              return (
                <CircleMarker
                  key={`${String(props.name ?? i)}-${i}`}
                  center={[lat, lon]}
                  radius={5}
                  pathOptions={{
                    className: "deposit-marker",
                    color: "#07090f",
                    weight: 1.5,
                    fillColor: color,
                    fillOpacity: 0.95,
                  }}
                  eventHandlers={{
                    click: () => onMapClick(lat, lon),
                  }}
                >
                  {popupContent}
                </CircleMarker>
              );
            }
            const dLat = 0.06;
            const dLon = 0.065;
            const diamond: L.LatLngExpression[] = [
              [lat + dLat, lon],
              [lat, lon + dLon],
              [lat - dLat, lon],
              [lat, lon - dLon],
            ];
            return (
              <Polygon
                key={`${String(props.name ?? i)}-${i}`}
                positions={diamond}
                pathOptions={{
                  className: "deposit-marker",
                  color: "#07090f",
                  weight: 1.5,
                  fillColor: color,
                  fillOpacity: 0.95,
                }}
                eventHandlers={{
                  click: () => onMapClick(lat, lon),
                }}
              >
                {popupContent}
              </Polygon>
            );
          })}

        {selectedCoord && (
          <CircleMarker
            center={[selectedCoord.lat, selectedCoord.lon]}
            radius={8}
            pathOptions={{ color: "#ffffff", weight: 2.5, fillColor: "#f59e0b", fillOpacity: 0.95 }}
          />
        )}

        <MapEvents onMapClick={onMapClick} />
        <PanController bounds={bounds} hasRealBounds={hasRealBounds} panTarget={panTarget} />
      </MapContainer>

      <div className="map-coord-pill" aria-label="Selected coordinates">
        {selectedCoord
          ? `${selectedCoord.lat.toFixed(4)}, ${selectedCoord.lon.toFixed(4)}`
          : "-18.0000, 137.1500 (Click map)"}
      </div>
    </div>
  );
};
