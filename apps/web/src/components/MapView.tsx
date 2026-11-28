import React, { useEffect } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import {
  CircleMarker,
  GeoJSON,
  ImageOverlay,
  MapContainer,
  Popup,
  TileLayer,
  useMap,
  useMapEvents,
} from "react-leaflet";
import type { LayerItem } from "../api/client";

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
  panTarget: { lat: number; lon: number; zoom?: number } | null;
}> = ({ bounds, panTarget }) => {
  const map = useMap();

  useEffect(() => {
    if (bounds) {
      map.fitBounds(bounds, { padding: [8, 8] });
    }
  }, [map, bounds]);

  useEffect(() => {
    if (panTarget) {
      map.setView([panTarget.lat, panTarget.lon], panTarget.zoom ?? Math.max(map.getZoom(), 9));
    }
  }, [map, panTarget]);

  return null;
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
  const bounds: L.LatLngBoundsExpression | null = activeLayer
    ? [
        [activeLayer.bounds[0][0], activeLayer.bounds[0][1]],
        [activeLayer.bounds[1][0], activeLayer.bounds[1][1]],
      ]
    : [
        [-21.7, 132.79],
        [-14.18, 141.52],
      ];

  return (
    <MapContainer
      center={[-18.0, 137.15]}
      zoom={6}
      zoomSnap={0.25}
      className="map-container"
      aria-label="IOCG Prospectivity Map"
    >
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> &copy; <a href="https://carto.com/">CARTO</a>'
        url="https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png"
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

      {footprint && (
        <GeoJSON
          data={footprint}
          style={{ color: "#0f172a", weight: 1.5, fillOpacity: 0, dashArray: "4 4" }}
        />
      )}

      {showDeposits &&
        deposits?.features.map((feat, i) => {
          if (feat.geometry.type !== "Point") return null;
          const [lon, lat] = feat.geometry.coordinates;
          const props = (feat.properties ?? {}) as Record<string, unknown>;
          const isTC = props.district === "Tennant Creek";
          const color = isTC ? "#2563eb" : "#0f766e";
          return (
            <CircleMarker
              key={`${String(props.name ?? i)}-${i}`}
              center={[lat, lon]}
              radius={5}
              pathOptions={{ color: "#ffffff", weight: 1.5, fillColor: color, fillOpacity: 0.95 }}
            >
              <Popup>
                <strong>{String(props.name)}</strong>
                <div>{String(props.type)}</div>
                <div>District: {String(props.district)}</div>
                <div>
                  Baseline: {String(props.baseline_score)} ({String(props.baseline_percentile)}%)
                </div>
              </Popup>
            </CircleMarker>
          );
        })}

      {selectedCoord && (
        <CircleMarker
          center={[selectedCoord.lat, selectedCoord.lon]}
          radius={8}
          pathOptions={{ color: "#111827", weight: 2.5, fillColor: "#facc15", fillOpacity: 0.9 }}
        />
      )}

      <MapEvents onMapClick={onMapClick} />
      <PanController bounds={bounds} panTarget={panTarget} />
    </MapContainer>
  );
};
