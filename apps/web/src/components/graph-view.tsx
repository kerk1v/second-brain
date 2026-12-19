"use client";

import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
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

export function GraphView({ userId, workspace, initialDocumentId }: GraphViewProps) {
  const { t } = useI18n();
  const router = useRouter();
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [scope, setScope] = useState<"local" | "workspace">(
    initialDocumentId ? "local" : "workspace",
  );
  const [selectedDocument, setSelectedDocument] = useState(initialDocumentId ?? "");
  const [depth, setDepth] = useState(1);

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

  useEffect(() => {
    const container = containerRef.current;
    if (!container || !data) return;
    let cancelled = false;
    let cy: { destroy: () => void } | null = null;
    const reduced =
      typeof window !== "undefined" &&
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    import("cytoscape")
      .then((mod) => {
        if (cancelled) return;
        const cytoscape = mod.default;
        const elements = [
          ...data.nodes.map((node) => ({
            data: {
              id: node.id,
              label: node.title.trim() || t("docs.untitled"),
              kind: node.kind,
              degree: node.degree,
            },
          })),
          ...data.edges.map((edge, index) => ({
            data: {
              id: `edge-${index}`,
              source: edge.source,
              target: edge.target,
              linkType: edge.link_type,
            },
          })),
        ];
        const instance = cytoscape({
          container,
          elements,
          style: [
            {
              selector: "node",
              style: {
                label: "data(label)",
                "font-size": 10,
                "background-color": "#64748b",
                color: "#0f172a",
                "text-valign": "bottom",
                "text-margin-y": 4,
                width: 22,
                height: 22,
              },
            },
            {
              selector: 'node[kind = "ghost"]',
              style: {
                "background-color": "#cbd5e1",
                "border-style": "dashed",
                "border-width": 1,
                "border-color": "#64748b",
              },
            },
            {
              selector: "edge",
              style: {
                width: 1,
                "line-color": "#94a3b8",
                "target-arrow-shape": "triangle",
                "target-arrow-color": "#94a3b8",
                "curve-style": "bezier",
              },
            },
          ],
          layout: {
            name: data.nodes.length > 80 ? "grid" : "cose",
            animate: !reduced,
            fit: true,
          },
          userZoomingEnabled: true,
          userPanningEnabled: true,
          boxSelectionEnabled: false,
        }) as unknown as {
          on: (event: string, selector: string, handler: (event: unknown) => void) => void;
          destroy: () => void;
        };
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
      cy?.destroy();
    };
  }, [data, router, t, workspace.id]);

  return (
    <div className="flex flex-col gap-6">
      <h1 className="text-2xl font-semibold">{t("graph.title")}</h1>
      <Card>
        <CardContent className="flex flex-wrap items-end gap-4 pt-6">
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
              <p className="text-xs text-muted-foreground">
                {t("graph.legendDocument")} · {t("graph.legendGhost")}
              </p>
            </CardHeader>
            <CardContent className="flex flex-col gap-4">
              {data.nodes.length === 0 ? (
                <p className="text-sm text-muted-foreground">{t("graph.empty")}</p>
              ) : (
                <div
                  ref={containerRef}
                  role="img"
                  aria-label={t("graph.canvasLabel")}
                  data-testid="graph-canvas"
                  className="h-80 w-full overflow-hidden rounded-md border border-border bg-card"
                />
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
