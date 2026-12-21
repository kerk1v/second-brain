"use client";
import { Help } from "@/components/help";

import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { Maximize2, ZoomIn, ZoomOut } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useTheme } from "@/components/theme-context";
import { ApiError, apiFetch } from "@/lib/api-client";
import { documentsEndpoint, queryKeys, workspaceEndpoint } from "@/lib/documents";
import { useI18n } from "@/lib/i18n";
import type { DocumentListResponse, GraphResponse, Workspace } from "@/lib/types";

interface GraphViewProps {
  userId: string;
  workspace: Workspace;
  initialDocumentId?: string | null;
}

interface CytoscapeNodeData {
  id: string;
  kind: string;
}

interface GraphCollection {
  addClass: (classes: string) => void;
  removeClass: (classes: string) => void;
}

interface GraphNodeHandle {
  data?: () => CytoscapeNodeData;
  addClass?: (classes: string) => void;
  removeClass?: (classes: string) => void;
  closedNeighborhood?: () => GraphCollection;
}

interface GraphInstance {
  on: (event: string, selector: string, handler: (event: unknown) => void) => void;
  destroy: () => void;
  zoom: (level?: number) => number;
  getZoom?: () => number;
  fit: (elements?: unknown, padding?: number) => void;
  elements?: () => GraphCollection;
}

interface GraphPalette {
  primary: string;
  card: string;
  text: string;
  muted: string;
  border: string;
  ring: string;
}

const LABEL_ALL_LIMIT = 14;
const TOP_LABEL_COUNT = 8;
const CONCENTRIC_THRESHOLD = 48;

function readPalette(container: HTMLElement): GraphPalette {
  let styles: CSSStyleDeclaration | null = null;
  try {
    styles = window.getComputedStyle(container);
  } catch {
    styles = null;
  }
  const read = (name: string, fallback: string) =>
    styles?.getPropertyValue(name).trim() || fallback;
  return {
    primary: read("--primary", "#1d4ed8"),
    card: read("--card", "#fffdf9"),
    text: read("--foreground", "#1f2933"),
    muted: read("--muted-foreground", "#52606d"),
    border: read("--border", "#e7e1d6"),
    ring: read("--ring", "#1d4ed8"),
  };
}

function readZoom(instance: GraphInstance): number {
  const value =
    typeof instance.getZoom === "function" ? instance.getZoom() : instance.zoom();
  return typeof value === "number" && Number.isFinite(value) ? value : 1;
}

export function GraphView({ userId, workspace, initialDocumentId }: GraphViewProps) {
  const { t } = useI18n();
  const { theme } = useTheme();
  const router = useRouter();
  const containerRef = useRef<HTMLDivElement | null>(null);
  const cyRef = useRef<GraphInstance | null>(null);
  const [scope, setScope] = useState<"local" | "workspace">(
    initialDocumentId ? "local" : "workspace",
  );
  const [selectedDocument, setSelectedDocument] = useState(initialDocumentId ?? "");
  const [depth, setDepth] = useState(1);
  const [showAllLabels, setShowAllLabels] = useState(false);
  const [showIsolated, setShowIsolated] = useState(false);

  const documentsQuery = useQuery({
    queryKey: queryKeys.documents(userId, workspace.id),
    queryFn: () =>
      apiFetch<DocumentListResponse>(`${documentsEndpoint(workspace.id)}?limit=100`),
  });

  const graphEnabled = scope === "workspace" || selectedDocument.length > 0;
  const graphQuery = useQuery({
    queryKey: queryKeys.graph(userId, workspace.id, scope, selectedDocument, depth),
    queryFn: () => {
      const params = new URLSearchParams();
      params.set("scope", scope);
      if (scope === "local") {
        params.set("document_id", selectedDocument);
        params.set("depth", String(depth));
      }
      return apiFetch<GraphResponse>(
        `${workspaceEndpoint(workspace.id)}/graph?${params.toString()}`,
      );
    },
    enabled: graphEnabled,
  });

  const data = graphQuery.data;

  const titleById = useMemo(() => {
    const map = new Map<string, string>();
    for (const node of data?.nodes ?? []) {
      map.set(node.id, node.title.trim() || t("docs.untitled"));
    }
    return map;
  }, [data, t]);

  const hideIsolated = scope === "workspace" && !showIsolated;
  const hiddenIsolatedCount = data
    ? hideIsolated
      ? data.nodes.filter((node) => node.degree === 0).length
      : 0
    : 0;
  const visibleNodeCount = data ? data.nodes.length - hiddenIsolatedCount : 0;

  useEffect(() => {
    const container = containerRef.current;
    if (!container || !data) return;
    const hide = scope === "workspace" && !showIsolated;
    const visibleNodes = data.nodes.filter(
      (node) => !(hide && node.degree === 0),
    );
    if (visibleNodes.length === 0) return;
    const visibleIds = new Set(visibleNodes.map((node) => node.id));
    const root = scope === "local" ? selectedDocument : "";
    const allLabels = showAllLabels || visibleNodes.length <= LABEL_ALL_LIMIT;
    const topLabelIds = new Set<string>();
    if (!allLabels) {
      if (root) topLabelIds.add(root);
      const hubs = [...visibleNodes]
        .filter((node) => node.degree > 0)
        .sort(
          (a, b) =>
            b.degree - a.degree ||
            a.title.localeCompare(b.title) ||
            a.id.localeCompare(b.id),
        )
        .slice(0, TOP_LABEL_COUNT);
      for (const node of hubs) topLabelIds.add(node.id);
    }
    const palette = readPalette(container);

    let cancelled = false;
    let cy: { destroy: () => void } | null = null;
    import("cytoscape")
      .then((mod) => {
        if (cancelled) return;
        const cytoscape = mod.default;
        const elements = [
          ...visibleNodes.map((node) => {
            const isRoot = root !== "" && node.id === root;
            const showLabel =
              allLabels || isRoot || topLabelIds.has(node.id);
            const classes = [
              isRoot ? "root" : "",
              showLabel ? "always-label" : "",
            ]
              .filter(Boolean)
              .join(" ");
            return {
              data: {
                id: node.id,
                label: node.title.trim() || t("docs.untitled"),
                kind: node.kind,
                degree: node.degree,
              },
              ...(classes ? { classes } : {}),
            };
          }),
          ...data.edges
            .filter((edge) => visibleIds.has(edge.source) && visibleIds.has(edge.target))
            .map((edge, index) => ({
              data: {
                id: `edge-${index}`,
                source: edge.source,
                target: edge.target,
                linkType: edge.link_type,
              },
            })),
        ];
        const dense = visibleNodes.length > CONCENTRIC_THRESHOLD;
        const instance = cytoscape({
          container,
          elements,
          style: [
            {
              selector: "node",
              style: {
                label: "",
                "font-size": 11,
                "font-weight": 500,
                color: palette.text,
                "text-valign": "bottom",
                "text-halign": "center",
                "text-margin-y": 6,
                "text-wrap": "wrap",
                "text-max-width": "120px",
                "text-background-color": palette.card,
                "text-background-opacity": 0.92,
                "text-background-padding": "2px",
                "text-background-shape": "roundrectangle",
                "min-zoomed-font-size": 8,
                "background-color": palette.primary,
                "border-width": 2,
                "border-color": palette.card,
                width: "mapData(degree, 0, 8, 18, 40)",
                height: "mapData(degree, 0, 8, 18, 40)",
                "overlay-opacity": 0,
              },
            },
            {
              selector: "node.always-label",
              style: { label: "data(label)" },
            },
            {
              selector: "node.hover-label",
              style: { label: "data(label)" },
            },
            {
              selector: 'node[kind = "ghost"]',
              style: {
                "background-color": palette.card,
                "border-style": "dashed",
                "border-width": 2,
                "border-color": palette.muted,
                width: 16,
                height: 16,
                color: palette.muted,
                "font-style": "italic",
              },
            },
            {
              selector: "node.root",
              style: {
                "border-width": 4,
                "border-color": palette.ring,
                width: 46,
                height: 46,
                "z-index": 20,
              },
            },
            {
              selector: "node.hovered",
              style: {
                "border-width": 3,
                "border-color": palette.ring,
                "z-index": 30,
              },
            },
            {
              selector: "edge",
              style: {
                width: 1.2,
                "line-color": palette.muted,
                "line-opacity": 0.45,
                "target-arrow-shape": "triangle",
                "target-arrow-color": palette.muted,
                "arrow-scale": 0.7,
                "curve-style": "bezier",
                "control-point-step-size": 36,
              },
            },
            {
              selector: "edge.highlighted",
              style: {
                width: 2.4,
                "line-opacity": 0.95,
                "line-color": palette.primary,
                "target-arrow-color": palette.primary,
                "z-index": 10,
              },
            },
            {
              selector: ".dimmed",
              style: { opacity: 0.15 },
            },
          ],
          layout: dense
            ? {
                name: "concentric",
                animate: false,
                fit: true,
                padding: 32,
                minNodeSpacing: 14,
                concentric: (node: { degree: () => number }) => node.degree(),
              }
            : {
                name: "cose",
                animate: false,
                fit: true,
                padding: 40,
                nodeRepulsion: () => 9000,
                idealEdgeLength: () => 110,
                edgeElasticity: () => 90,
                gravity: 0.35,
                numIter: 800,
                initialTemp: 180,
                coolingFactor: 0.95,
                minTemp: 1.0,
                randomize: true,
                componentSpacing: 80,
                nodeOverlap: 16,
              },
          minZoom: 0.2,
          maxZoom: 2.5,
          wheelSensitivity: 0.25,
          userZoomingEnabled: true,
          userPanningEnabled: true,
          boxSelectionEnabled: false,
        }) as unknown as GraphInstance;
        cyRef.current = instance;
        instance.on("mouseover", "node", (event: unknown) => {
          const target = (event as { target?: GraphNodeHandle }).target;
          if (!target || typeof target.data !== "function") return;
          const all = instance.elements?.();
          if (!all) return;
          all.addClass("dimmed");
          const neighbourhood =
            typeof target.closedNeighborhood === "function"
              ? target.closedNeighborhood()
              : target;
          neighbourhood.removeClass?.("dimmed");
          neighbourhood.addClass?.("highlighted");
          target.addClass?.("hover-label");
          target.addClass?.("hovered");
        });
        instance.on("mouseout", "node", (event: unknown) => {
          const target = (event as { target?: GraphNodeHandle }).target;
          const all = instance.elements?.();
          all?.removeClass("dimmed");
          all?.removeClass("highlighted");
          target?.removeClass?.("hover-label");
          target?.removeClass?.("hovered");
        });
        instance.on("tap", "node", (event: unknown) => {
          const target = (event as { target?: { data?: () => CytoscapeNodeData } }).target;
          const node = typeof target?.data === "function" ? target.data() : null;
          if (node && node.kind === "document") {
            router.push(`/app/${workspace.id}/doc/${node.id}`);
          }
        });
        cy = instance;
      })
      .catch(() => {
        // The accessible list below remains usable when the canvas cannot load.
      });
    return () => {
      cancelled = true;
      if (cyRef.current) cyRef.current = null;
      cy?.destroy();
    };
  }, [
    data,
    router,
    scope,
    selectedDocument,
    showAllLabels,
    showIsolated,
    t,
    theme,
    workspace.id,
  ]);

  function zoomBy(factor: number) {
    const instance = cyRef.current;
    if (!instance || typeof instance.zoom !== "function") return;
    const next = Math.min(2.5, Math.max(0.2, readZoom(instance) * factor));
    instance.zoom(next);
  }

  function fitView() {
    const instance = cyRef.current;
    if (!instance || typeof instance.fit !== "function") return;
    instance.fit(undefined, 36);
  }

  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-2xl font-semibold">{t("graph.title")}</h1>
      <Card>
        <CardContent className="flex flex-wrap items-end gap-4 pt-6">
          <span className="inline-flex items-start gap-1">
            <label className="flex flex-col gap-1 text-sm">
              <span>{t("graph.scope")}</span>
              <select
                aria-label={t("graph.scope")}
                value={scope}
                onChange={(event) => setScope(event.target.value as "local" | "workspace")}
                className="h-9 rounded-md border border-border bg-card px-2 text-sm"
              >
                <option value="local">{t("graph.local")}</option>
                <option value="workspace">{t("graph.workspace")}</option>
              </select>
            </label>
            <Help helpKey="help.graphScope" />
          </span>
          {scope === "local" ? (
            <>
              <label className="flex flex-col gap-1 text-sm">
                <span>{t("graph.document")}</span>
                <select
                  aria-label={t("graph.document")}
                  value={selectedDocument}
                  onChange={(event) => setSelectedDocument(event.target.value)}
                  className="h-9 min-w-[12rem] rounded-md border border-border bg-card px-2 text-sm"
                >
                  <option value="">{t("graph.selectDocument")}</option>
                  {(documentsQuery.data?.items ?? []).map((doc) => (
                    <option key={doc.id} value={doc.id}>
                      {doc.title.trim() || t("docs.untitled")}
                    </option>
                  ))}
                </select>
              </label>
              <span className="inline-flex items-start gap-1">
                <label className="flex flex-col gap-1 text-sm">
                  <span>{t("graph.depth")}</span>
                  <select
                    aria-label={t("graph.depth")}
                    value={depth}
                    onChange={(event) => setDepth(Number(event.target.value))}
                    className="h-9 rounded-md border border-border bg-card px-2 text-sm"
                  >
                    <option value={1}>{t("graph.depth1")}</option>
                    <option value={2}>{t("graph.depth2")}</option>
                  </select>
                </label>
                <Help helpKey="help.graphDepth" />
              </span>
            </>
          ) : null}
        </CardContent>
      </Card>

      {graphQuery.isLoading ? (
        <p role="status" className="text-sm text-muted-foreground">
          {t("graph.loading")}
        </p>
      ) : null}
      {graphQuery.isError ? (
        <p role="alert" className="text-sm text-destructive">
          {graphQuery.error instanceof ApiError
            ? graphQuery.error.problem.detail
            : t("graph.failed")}
        </p>
      ) : null}
      {scope === "local" && !selectedDocument ? (
        <p className="text-sm text-muted-foreground">{t("graph.noDocument")}</p>
      ) : null}

      {data ? (
        <>
          {data.truncated ? (
            <p role="status" className="text-sm text-muted-foreground">
              {t("graph.truncated", { shown: data.nodes.length, total: data.total_nodes })}
            </p>
          ) : null}
          <Card>
            <CardHeader>
              <CardTitle>{t("graph.title")}</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-3">
              {data.nodes.length === 0 ? (
                <p className="text-sm text-muted-foreground">{t("graph.empty")}</p>
              ) : (
                <>
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
                      <span className="inline-flex items-center gap-1.5">
                        <span
                          aria-hidden="true"
                          className="inline-block h-2.5 w-2.5 rounded-full bg-primary"
                        />
                        {t("graph.legendDocument")}
                      </span>
                      <span className="inline-flex items-center gap-1.5">
                        <span
                          aria-hidden="true"
                          className="inline-block h-2.5 w-2.5 rounded-full border border-dashed border-muted-foreground"
                        />
                        {t("graph.legendGhost")}
                      </span>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      {scope === "workspace" ? (
                        <span className="inline-flex items-center gap-1">
                          <Button
                            variant="outline"
                            size="sm"
                            aria-pressed={showIsolated}
                            onClick={() => setShowIsolated((value) => !value)}
                          >
                            {t("graph.showIsolated")}
                          </Button>
                          <Help helpKey="help.graphUnlinked" />
                        </span>
                      ) : null}
                      <span className="inline-flex items-center gap-1">
                        <Button
                          variant="outline"
                          size="sm"
                          aria-pressed={showAllLabels}
                          onClick={() => setShowAllLabels((value) => !value)}
                        >
                          {t("graph.showAllLabels")}
                        </Button>
                        <Help helpKey="help.graphLabels" />
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <Button
                          variant="outline"
                          size="sm"
                          aria-label={t("graph.zoomIn")}
                          title={t("graph.zoomIn")}
                          onClick={() => zoomBy(1.25)}
                        >
                          <ZoomIn aria-hidden="true" className="h-4 w-4" />
                        </Button>
                        <Button
                          variant="outline"
                          size="sm"
                          aria-label={t("graph.zoomOut")}
                          title={t("graph.zoomOut")}
                          onClick={() => zoomBy(0.8)}
                        >
                          <ZoomOut aria-hidden="true" className="h-4 w-4" />
                        </Button>
                        <Button
                          variant="outline"
                          size="sm"
                          aria-label={t("graph.fitView")}
                          title={t("graph.fitView")}
                          onClick={fitView}
                        >
                          <Maximize2 aria-hidden="true" className="h-4 w-4" />
                        </Button>
                      </span>
                    </div>
                  </div>
                  {hiddenIsolatedCount > 0 ? (
                    <p role="status" className="text-xs text-muted-foreground">
                      {hiddenIsolatedCount === 1
                        ? t("graph.isolatedHiddenOne")
                        : t("graph.isolatedHiddenMany", { count: hiddenIsolatedCount })}
                    </p>
                  ) : null}
                  {visibleNodeCount === 0 ? (
                    <p className="text-sm text-muted-foreground">{t("graph.allHidden")}</p>
                  ) : (
                    <div
                      ref={containerRef}
                      role="img"
                      aria-label={t("graph.canvasLabel")}
                      data-testid="graph-canvas"
                      className="h-[32rem] max-h-[75vh] min-h-[320px] w-full overflow-hidden rounded-xl border border-border bg-card"
                    />
                  )}
                </>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>{t("graph.accessibleList")}</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-4">
              <div>
                <h3 className="text-sm font-medium">{t("graph.totalNodes", { count: data.nodes.length })}</h3>
                <ul className="mt-2 flex flex-col divide-y divide-border">
                  {data.nodes.map((node) => (
                    <li key={node.id} className="flex items-center justify-between gap-2 py-2 text-sm">
                      <span>
                        {node.kind === "document" ? (
                          <Link
                            href={`/app/${workspace.id}/doc/${node.id}`}
                            className="underline-offset-4 hover:underline"
                          >
                            {node.title.trim() || t("docs.untitled")}
                          </Link>
                        ) : (
                          <span className="text-muted-foreground">
                            {node.title} ({t("graph.nodeGhost")})
                          </span>
                        )}
                      </span>
                      <span className="text-xs text-muted-foreground">
                        {t("graph.degree", { count: node.degree })}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
              <div>
                <h3 className="text-sm font-medium">{t("graph.connections")}</h3>
                {data.edges.length === 0 ? (
                  <p className="mt-1 text-sm text-muted-foreground">{t("graph.noEdges")}</p>
                ) : (
                  <ul className="mt-2 flex flex-col gap-1 text-sm">
                    {data.edges.map((edge) => (
                      <li key={`${edge.source}-${edge.target}-${edge.link_type}`}>
                        {titleById.get(edge.source) ?? edge.source} →{" "}
                        {titleById.get(edge.target) ?? edge.target}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </CardContent>
          </Card>
        </>
      ) : null}
    </div>
  );
}
