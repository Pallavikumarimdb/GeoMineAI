import React, { useCallback, useEffect, useRef, useState } from "react";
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
import { idbGet, idbSet } from "./utils/storage";

type RightTab = "explain" | "targets" | "ask";
type MobileTab = "map" | "explain" | "targets" | "validation" | "ask";

export const App: React.FC = () => {
  const [theme, setTheme] = useState<"dark" | "light">("dark");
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
  const [mobileToolsOpen, setMobileToolsOpen] = useState(false);
  const [validationOpen, setValidationOpen] = useState(false);
  const [liveAnnouncement, setLiveAnnouncement] = useState("");
  const [leftWidth, setLeftWidth] = useState(300);
  const [rightWidth, setRightWidth] = useState(430);
  const [workspaceHydrated, setWorkspaceHydrated] = useState(false);
  const dragCleanupRef = useRef<(() => void) | null>(null);

  interface SavedWorkspaceState {
    theme?: "dark" | "light";
    activeLayerName?: string;
    opacity?: number;
    showDeposits?: boolean;
    model?: "baseline" | "logreg";
    selectedCoord?: { lat: number; lon: number } | null;
    explainData?: ExplainResponse | null;
    targetsN?: number;
    targetsMinKm?: number;
    rightTab?: RightTab;
    leftWidth?: number;
    rightWidth?: number;
  }

  useEffect(() => {
    let active = true;
    void idbGet<SavedWorkspaceState>("workspace_state").then((saved) => {
      if (!active) return;
      if (saved) {
        if (saved.theme === "dark" || saved.theme === "light") setTheme(saved.theme);
        if (typeof saved.activeLayerName === "string") setActiveLayerName(saved.activeLayerName);
        if (typeof saved.opacity === "number") setOpacity(saved.opacity);
        if (typeof saved.showDeposits === "boolean") setShowDeposits(saved.showDeposits);
        if (saved.model === "baseline" || saved.model === "logreg") setModel(saved.model);
        if (saved.selectedCoord !== undefined) setSelectedCoord(saved.selectedCoord);
        if (saved.explainData !== undefined) setExplainData(saved.explainData);
        if (typeof saved.targetsN === "number") setTargetsN(saved.targetsN);
        if (typeof saved.targetsMinKm === "number") setTargetsMinKm(saved.targetsMinKm);
        if (
          saved.rightTab === "explain" ||
          saved.rightTab === "targets" ||
          saved.rightTab === "ask"
        ) {
          setRightTab(saved.rightTab);
        }
        if (typeof saved.leftWidth === "number") setLeftWidth(saved.leftWidth);
        if (typeof saved.rightWidth === "number") setRightWidth(saved.rightWidth);
      }
      setWorkspaceHydrated(true);
    });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!workspaceHydrated) return;
    void idbSet<SavedWorkspaceState>("workspace_state", {
      theme,
      activeLayerName,
      opacity,
      showDeposits,
      model,
      selectedCoord,
      explainData,
      targetsN,
      targetsMinKm,
      rightTab,
      leftWidth,
      rightWidth,
    });
  }, [
    workspaceHydrated,
    theme,
    activeLayerName,
    opacity,
    showDeposits,
    model,
    selectedCoord,
    explainData,
    targetsN,
    targetsMinKm,
    rightTab,
    leftWidth,
    rightWidth,
  ]);

  const targetsAbortRef = useRef<AbortController | null>(null);
  const explainAbortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    return () => {
      dragCleanupRef.current?.();
      targetsAbortRef.current?.abort();
      explainAbortRef.current?.abort();
    };
  }, []);

  const startResize = (side: "left" | "right", e: React.PointerEvent<HTMLDivElement>) => {
    e.preventDefault();
    dragCleanupRef.current?.();
    const startX = e.clientX;
    const startWidth = side === "left" ? leftWidth : rightWidth;
    document.body.style.cursor = "col-resize";
    document.body.style.userSelect = "none";

    const onMove = (ev: PointerEvent) => {
      const dx = ev.clientX - startX;
      if (side === "left") {
        setLeftWidth(Math.min(520, Math.max(230, startWidth + dx)));
      } else {
        setRightWidth(Math.min(720, Math.max(320, startWidth - dx)));
      }
    };

    const stop = () => {
      document.body.style.cursor = "";
      document.body.style.userSelect = "";
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", stop);
      window.removeEventListener("pointercancel", stop);
      window.removeEventListener("blur", stop);
      dragCleanupRef.current = null;
    };

    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", stop);
    window.addEventListener("pointercancel", stop);
    window.addEventListener("blur", stop);
    dragCleanupRef.current = stop;
  };

  const handleResizeKeyDown = (side: "left" | "right", e: React.KeyboardEvent<HTMLDivElement>) => {
    const step = e.shiftKey ? 40 : 16;
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    const dir = e.key === "ArrowRight" ? 1 : -1;
    if (side === "left") {
      setLeftWidth((w) => Math.min(520, Math.max(230, w + dir * step)));
    } else {
      setRightWidth((w) => Math.min(720, Math.max(320, w - dir * step)));
    }
  };

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
  }, [theme]);

  useEffect(() => {
    setMobileToolsOpen(false);
  }, [mobileTab]);

  useEffect(() => {
    if (!mobileToolsOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMobileToolsOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [mobileToolsOpen]);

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
      targetsAbortRef.current?.abort();
      const ctrl = new AbortController();
      targetsAbortRef.current = ctrl;
      setTargetsLoading(true);
      setTargetsError(null);
      try {
        const res = await apiClient.getTargets({
          n: nVal,
          min_km_from_known: minKmVal,
          model: m,
          signal: ctrl.signal,
        });
        if (!ctrl.signal.aborted) {
          setTargetsData(res);
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setTargetsError(err instanceof Error ? err.message : "Failed to load targets.");
      } finally {
        if (targetsAbortRef.current === ctrl) {
          setTargetsLoading(false);
        }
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
      explainAbortRef.current?.abort();
      const ctrl = new AbortController();
      explainAbortRef.current = ctrl;
      setSelectedCoord({ lat, lon });
      setExplainLoading(true);
      setExplainError(null);
      setRightTab("explain");
      setMobileTab("explain");
      try {
        const res = await apiClient.getExplain(lat, lon, activeModel, ctrl.signal);
        if (ctrl.signal.aborted) return;
        setExplainData(res);
        setLiveAnnouncement(
          `Explanation loaded for cell ${res.cell_id}, score ${res.score.toFixed(1)}, data coverage ${res.confidence}.`
        );
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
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
        if (explainAbortRef.current === ctrl) {
          setExplainLoading(false);
        }
      }
    },
    [model]
  );

  const handleModelSwitch = (nextModel: "baseline" | "logreg") => {
    setModel(nextModel);
    if (activeLayerName === "baseline" || activeLayerName === "logreg") {
      setActiveLayerName(nextModel);
    }
    if (selectedCoord) {
      void inspectLocation(selectedCoord.lat, selectedCoord.lon, nextModel);
    }
  };

  const handleSelectLayer = (name: string) => {
    setActiveLayerName(name);
    if (name === "baseline" || name === "logreg") {
      setModel(name);
      if (selectedCoord) {
        void inspectLocation(selectedCoord.lat, selectedCoord.lon, name);
      }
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
            <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.3">
              <polygon points="12 2 21 8.5 21 15.5 12 22 3 15.5 3 8.5 12 2" />
              <circle cx="12" cy="12" r="3" />
            </svg>
          </div>
          <div>
            <h1>GeoMine</h1>
            <span className="app-subtitle">Tennant Creek – Mount Isa IOCG</span>
          </div>
        </div>

        <nav className="header-nav" aria-label="Primary workspace views">
          <button
            type="button"
            className={`nav-pill ${!validationOpen ? "active" : ""}`}
            onClick={() => setValidationOpen(false)}
          >
            View Map
          </button>
          <button
            type="button"
            className={`nav-pill ${validationOpen ? "active" : ""}`}
            onClick={() => {
              setValidationOpen(true);
              setMobileTab("validation");
            }}
          >
            Validation &amp; Limitations
          </button>
        </nav>

        <div className="header-actions">
          <div className="permanent-banner" role="note">
            Scores are a relative ranking, not a probability of finding a deposit.
          </div>
          <button
            type="button"
            className="btn"
            aria-label="Toggle color theme"
            onClick={() => setTheme((prev) => (prev === "dark" ? "light" : "dark"))}
          >
            {theme === "dark" ? (
              <>
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                  <circle cx="12" cy="12" r="4" />
                  <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
                </svg>
                Light
              </>
            ) : (
              <>
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                  <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />
                </svg>
                Dark
              </>
            )}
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

      <div
        className="workspace"
        style={
          {
            "--sidebar-left-w": `${leftWidth}px`,
            "--sidebar-right-w": `${rightWidth}px`,
          } as React.CSSProperties
        }
      >
        {mobileToolsOpen && (
          <div
            className="mobile-drawer-backdrop"
            aria-hidden="true"
            onClick={() => setMobileToolsOpen(false)}
          />
        )}

        <aside
          className={`sidebar-left ${mobileToolsOpen ? "mobile-open" : "mobile-hidden"}`}
          aria-label="Layers and coordinates"
        >
          <div className="mobile-sidebar-head">
            <span>Map controls</span>
            <button type="button" className="btn" onClick={() => setMobileToolsOpen(false)}>
              Close
            </button>
          </div>
          <CoordinateForm
            places={places}
            onInspect={(lat, lon) => {
              setPanTarget({ lat, lon, zoom: 9 });
              void inspectLocation(lat, lon);
            }}
            errorMessage={explainError?.message}
            errorHint={explainError?.hint}
          />
          <LayerPanel
            layers={layers}
            activeLayer={activeLayerName}
            onSelectLayer={handleSelectLayer}
            opacity={opacity}
            onChangeOpacity={setOpacity}
            showDeposits={showDeposits}
            onToggleDeposits={setShowDeposits}
            loading={layersLoading}
          />
        </aside>

        <main className={`map-stage ${mobileTab === "map" ? "" : "mobile-hidden"}`}>
          <button
            type="button"
            className="mobile-tools-btn"
            onClick={() => setMobileToolsOpen(true)}
          >
            <svg
              width="14"
              height="14"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              aria-hidden="true"
            >
              <path d="M4 6h16M4 12h16M4 18h16" />
              <circle cx="8" cy="6" r="2" fill="currentColor" stroke="none" />
              <circle cx="16" cy="12" r="2" fill="currentColor" stroke="none" />
              <circle cx="10" cy="18" r="2" fill="currentColor" stroke="none" />
            </svg>
            Layers &amp; location
          </button>
          <div
            className="resize-handle resize-handle-left"
            role="separator"
            tabIndex={0}
            aria-orientation="vertical"
            aria-label="Resize left sidebar"
            aria-valuenow={leftWidth}
            aria-valuemin={230}
            aria-valuemax={520}
            title="Drag to resize left sidebar (double-click to reset)"
            onPointerDown={(e) => startResize("left", e)}
            onKeyDown={(e) => handleResizeKeyDown("left", e)}
            onDoubleClick={() => setLeftWidth(300)}
          />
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
          <div
            className="resize-handle resize-handle-right"
            role="separator"
            tabIndex={0}
            aria-orientation="vertical"
            aria-label="Resize right sidebar"
            aria-valuenow={rightWidth}
            aria-valuemin={320}
            aria-valuemax={720}
            title="Drag to resize right sidebar (double-click to reset)"
            onPointerDown={(e) => startResize("right", e)}
            onKeyDown={(e) => handleResizeKeyDown("right", e)}
            onDoubleClick={() => setRightWidth(430)}
          />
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

          <div className="sidebar-right-body">
            {rightTab === "explain" && (
              <ExplainPanel
                data={explainData}
                model={model}
                activeLayerName={activeLayerName}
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

            <div
              style={{
                display: rightTab === "ask" ? "flex" : "none",
                flexDirection: "column",
                flex: 1,
                minHeight: 0,
              }}
              aria-hidden={rightTab !== "ask"}
            >
              <AnalystPanel selectedPoint={selectedCoord} selectedModel={model} />
            </div>
          </div>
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
