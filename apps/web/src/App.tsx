import React, { useCallback, useEffect, useState } from "react";
import {
  apiClient,
  GeoMineApiError,
  type ExplainResponse,
  type HealthResponse,
  type LayerItem,
  type MetaResponse,
  type PlaceItem,
  type TargetItem,
  type TargetsResponse,
} from "./api/client";
import { AnalystPanel } from "./components/AnalystPanel";
import { CoordinateForm } from "./components/CoordinateForm";
import { ExplainPanel } from "./components/ExplainPanel";
import { Footer } from "./components/Footer";
import { LayerPanel } from "./components/LayerPanel";
import { Legend } from "./components/Legend";
import { MapView } from "./components/MapView";
import { TargetsPanel } from "./components/TargetsPanel";
import { ValidationPanel } from "./components/ValidationPanel";

type RightTab = "explain" | "targets" | "ask";
type MobileTab = "map" | "explain" | "targets" | "validation" | "ask";

export const App: React.FC = () => {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [apiDown, setApiDown] = useState(false);

  const [meta, setMeta] = useState<MetaResponse | null>(null);
  const [metaLoading, setMetaLoading] = useState(true);
  const [metaError, setMetaError] = useState<string | null>(null);

  const [layers, setLayers] = useState<LayerItem[]>([]);
  const [layersLoading, setLayersLoading] = useState(true);
  const [activeLayerName, setActiveLayerName] = useState("baseline");
  const [opacity, setOpacity] = useState(0.75);
  const [showDeposits, setShowDeposits] = useState(true);

  const [places, setPlaces] = useState<PlaceItem[]>([]);
  const [deposits, setDeposits] = useState<GeoJSON.FeatureCollection | null>(null);
  const [footprint, setFootprint] = useState<GeoJSON.FeatureCollection | null>(null);

  const [model, setModel] = useState<"baseline" | "logreg">("baseline");
  const [selectedCoord, setSelectedCoord] = useState<{ lat: number; lon: number } | null>(null);
  const [panTarget, setPanTarget] = useState<{ lat: number; lon: number; zoom?: number } | null>(
    null
  );

  const [explainData, setExplainData] = useState<ExplainResponse | null>(null);
  const [explainLoading, setExplainLoading] = useState(false);
  const [explainError, setExplainError] = useState<{ message: string; hint?: string } | null>(null);

  const [targetsN, setTargetsN] = useState(10);
  const [targetsMinKm, setTargetsMinKm] = useState(10);
  const [targetsData, setTargetsData] = useState<TargetsResponse | null>(null);
  const [targetsLoading, setTargetsLoading] = useState(false);
  const [targetsError, setTargetsError] = useState<string | null>(null);

  const [rightTab, setRightTab] = useState<RightTab>("explain");
  const [mobileTab, setMobileTab] = useState<MobileTab>("map");
  const [validationOpen, setValidationOpen] = useState(false);
  const [liveAnnouncement, setLiveAnnouncement] = useState("");

  const loadBootstrap = useCallback(async () => {
    try {
      const h = await apiClient.getHealth();
      setHealth(h);
      setApiDown(false);
    } catch {
      setApiDown(true);
    }

    setLayersLoading(true);
    setMetaLoading(true);
    try {
      const [m, l, p, d, fp] = await Promise.all([
        apiClient.getMeta(),
        apiClient.getLayers(),
        apiClient.getPlaces(),
        apiClient.getDeposits(),
        apiClient.getFootprint(),
      ]);
      setMeta(m);
      setMetaError(null);
      setLayers(l.layers);
      setPlaces(p.places);
      setDeposits(d);
      setFootprint(fp);
    } catch (err) {
      setMetaError(err instanceof Error ? err.message : "Failed to load API metadata.");
    } finally {
      setLayersLoading(false);
      setMetaLoading(false);
    }
  }, []);

  const loadTargets = useCallback(
    async (nVal: number, minKmVal: number, m: "baseline" | "logreg") => {
      setTargetsLoading(true);
      setTargetsError(null);
      try {
        const res = await apiClient.getTargets({ n: nVal, min_km_from_known: minKmVal, model: m });
        setTargetsData(res);
      } catch (err) {
        setTargetsError(err instanceof Error ? err.message : "Failed to load targets.");
      } finally {
        setTargetsLoading(false);
      }
    },
    []
  );

  useEffect(() => {
    void loadBootstrap();
  }, [loadBootstrap]);

  useEffect(() => {
    void loadTargets(targetsN, targetsMinKm, model);
  }, [loadTargets, targetsN, targetsMinKm, model]);

  const inspectLocation = useCallback(
    async (lat: number, lon: number, activeModel: "baseline" | "logreg" = model) => {
      setSelectedCoord({ lat, lon });
      setExplainLoading(true);
      setExplainError(null);
      setRightTab("explain");
      setMobileTab("explain");
      try {
        const res = await apiClient.getExplain(lat, lon, activeModel);
        setExplainData(res);
        setLiveAnnouncement(
          `Explanation loaded for cell ${res.cell_id}, score ${res.score.toFixed(1)}, data coverage ${res.confidence}.`
        );
      } catch (err) {
        if (err instanceof GeoMineApiError) {
          setExplainError({ message: err.message, hint: err.hint });
          setLiveAnnouncement(`Error: ${err.message}`);
        } else {
          const msg = err instanceof Error ? err.message : "Lookup failed.";
          setExplainError({ message: msg });
          setLiveAnnouncement(`Error: ${msg}`);
        }
        setExplainData(null);
      } finally {
        setExplainLoading(false);
      }
    },
    [model]
  );

  const handleModelSwitch = (nextModel: "baseline" | "logreg") => {
    setModel(nextModel);
    if (selectedCoord) {
      void inspectLocation(selectedCoord.lat, selectedCoord.lon, nextModel);
    }
  };

  const handleSelectTarget = (t: TargetItem) => {
    setPanTarget({ lat: t.lat, lon: t.lon, zoom: 9 });
    void inspectLocation(t.lat, t.lon);
  };

  const activeLayerObj = layers.find((l) => l.name === activeLayerName) ?? layers[0];

  return (
    <div className="app-shell">
      <div className="sr-only" aria-live="polite">
        {liveAnnouncement}
      </div>

      <header className="app-header">
        <div className="app-brand">
          <div className="brand-mark" aria-hidden="true">
            GM
          </div>
          <div>
            <h1>GeoMine</h1>
            <span className="app-subtitle">Tennant Creek – Mount Isa IOCG Prospectivity</span>
          </div>
        </div>
        <div className="header-actions">
          <div className="permanent-banner" role="note">
            Scores are a relative ranking, not a probability of finding a deposit.
          </div>
          <button
            type="button"
            className="btn"
            onClick={() => {
              setValidationOpen(true);
              setMobileTab("validation");
            }}
          >
            Validation & Limitations
          </button>
        </div>
      </header>

      {apiDown && (
        <div className="api-down-banner" role="alert">
          <span>API unreachable (/health failed). Check that the GeoMine backend is running.</span>
          <button type="button" className="btn" onClick={() => void loadBootstrap()}>
            Retry
          </button>
        </div>
      )}

      <div className="workspace">
        <aside
          className={`sidebar-left ${mobileTab === "map" ? "" : "mobile-hidden"}`}
          aria-label="Layers and coordinates"
        >
          <LayerPanel
            layers={layers}
            activeLayer={activeLayerName}
            onSelectLayer={setActiveLayerName}
            opacity={opacity}
            onChangeOpacity={setOpacity}
            showDeposits={showDeposits}
            onToggleDeposits={setShowDeposits}
            loading={layersLoading}
          />
          <CoordinateForm
            places={places}
            onInspect={(lat, lon) => {
              setPanTarget({ lat, lon, zoom: 9 });
              void inspectLocation(lat, lon);
            }}
            errorMessage={explainError?.message}
            errorHint={explainError?.hint}
          />
        </aside>

        <main className={`map-stage ${mobileTab === "map" ? "" : "mobile-hidden"}`}>
          <MapView
            activeLayer={activeLayerObj}
            opacity={opacity}
            footprint={footprint}
            deposits={deposits}
            showDeposits={showDeposits}
            selectedCoord={selectedCoord}
            panTarget={panTarget}
            onMapClick={(lat, lon) => void inspectLocation(lat, lon)}
          />
          <div className="map-legend-overlay">
            <Legend layer={activeLayerObj} />
          </div>
        </main>

        <aside
          className={`sidebar-right ${
            mobileTab === "explain" || mobileTab === "targets" || mobileTab === "ask"
              ? ""
              : "mobile-hidden"
          }`}
          aria-label="Analysis panels"
        >
          <div className="tab-bar" role="tablist" aria-label="Analysis tabs">
            <button
              type="button"
              role="tab"
              className="tab-btn"
              aria-selected={rightTab === "explain"}
              onClick={() => setRightTab("explain")}
            >
              Explain
            </button>
            <button
              type="button"
              role="tab"
              className="tab-btn"
              aria-selected={rightTab === "targets"}
              onClick={() => setRightTab("targets")}
            >
              Targets
            </button>
            <button
              type="button"
              role="tab"
              className="tab-btn"
              aria-selected={rightTab === "ask"}
              onClick={() => setRightTab("ask")}
            >
              Ask
            </button>
          </div>

          {rightTab === "explain" && (
            <ExplainPanel
              data={explainData}
              model={model}
              onChangeModel={handleModelSwitch}
              loading={explainLoading}
              error={explainError}
              onRetry={
                selectedCoord
                  ? () => void inspectLocation(selectedCoord.lat, selectedCoord.lon)
                  : undefined
              }
            />
          )}

          {rightTab === "targets" && (
            <TargetsPanel
              data={targetsData}
              n={targetsN}
              minKm={targetsMinKm}
              onChangeParams={(nVal, kmVal) => {
                setTargetsN(nVal);
                setTargetsMinKm(kmVal);
              }}
              onSelectTarget={handleSelectTarget}
              selectedCellId={explainData?.cell_id ?? null}
              loading={targetsLoading}
              error={targetsError}
              onRetry={() => void loadTargets(targetsN, targetsMinKm, model)}
            />
          )}

          {rightTab === "ask" && <AnalystPanel />}
        </aside>
      </div>

      <nav className="mobile-tabs" aria-label="Mobile navigation">
        {(
          [
            ["map", "Map"],
            ["explain", "Explain"],
            ["targets", "Targets"],
            ["validation", "Validation"],
            ["ask", "Ask"],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            className="tab-btn"
            aria-selected={mobileTab === id}
            onClick={() => {
              setMobileTab(id);
              if (id === "validation") setValidationOpen(true);
              else setValidationOpen(false);
              if (id === "explain" || id === "targets" || id === "ask") setRightTab(id);
            }}
          >
            {label}
          </button>
        ))}
      </nav>

      <ValidationPanel
        open={validationOpen}
        onClose={() => {
          setValidationOpen(false);
          if (mobileTab === "validation") setMobileTab("map");
        }}
        meta={meta}
        loading={metaLoading}
        error={metaError}
        onRetry={() => void loadBootstrap()}
      />

      <Footer health={health} />
    </div>
  );
};
