"use client";

import { NodeViewWrapper, type NodeViewProps } from "@tiptap/react";
import { useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { attachmentContentUrl } from "@/lib/attachments";
import { useI18n } from "@/lib/i18n";
import type { MessageKey } from "@/lib/messages/en";

const SIZE_PRESETS: Array<{ key: MessageKey; percent: number }> = [
  { key: "editor.imageSizeSmall", percent: 25 },
  { key: "editor.imageSizeMedium", percent: 50 },
  { key: "editor.imageSizeLarge", percent: 75 },
  { key: "editor.imageSizeOriginal", percent: 100 },
];

function clampPercent(value: number): number {
  return Math.min(100, Math.max(10, Math.round(value)));
}

interface ImageAttrs {
  attachmentId?: string | null;
  src?: string | null;
  alt?: string | null;
  title?: string | null;
  widthPercent?: number | null;
  caption?: string | null;
}

interface DragState {
  startX: number;
  startPx: number;
  containerWidth: number;
  percent: number;
}

export function AttachmentImageNodeView({
  node,
  extension,
  updateAttributes,
  selected,
  editor,
  getPos,
}: NodeViewProps) {
  const { t } = useI18n();
  const attrs = node.attrs as ImageAttrs;
  const tenantId =
    (extension.options as { tenantId?: string | null }).tenantId ?? null;
  const attachmentId =
    typeof attrs.attachmentId === "string" && attrs.attachmentId
      ? attrs.attachmentId
      : null;
  const src =
    attachmentId && tenantId
      ? attachmentContentUrl(tenantId, attachmentId)
      : (attrs.src ?? "");
  const widthPercent =
    typeof attrs.widthPercent === "number"
      ? clampPercent(attrs.widthPercent)
      : null;
  const caption = typeof attrs.caption === "string" ? attrs.caption : "";
  const editable = editor.isEditable;

  const imageRef = useRef<HTMLImageElement | null>(null);
  const wrapperRef = useRef<HTMLSpanElement | null>(null);
  const dragRef = useRef<DragState | null>(null);
  const [dragPercent, setDragPercent] = useState<number | null>(null);
  const displayPercent = dragPercent ?? widthPercent;
  const selectedEditable = editable && selected;

  function updateImageAttrs(next: Record<string, unknown>) {
    updateAttributes(next);
    const pos = getPos();
    if (typeof pos === "number") {
      editor.commands.setNodeSelection(pos);
    }
  }

  function selectNode(event: PointerEvent<HTMLElement> | React.MouseEvent<HTMLElement>) {
    if (!editable) return;
    event.preventDefault();
    event.stopPropagation();
    const pos = getPos();
    if (typeof pos === "number") {
      editor.chain().focus().setNodeSelection(pos).run();
    }
  }

  function containerWidth(): number {
    const wrapper = wrapperRef.current;
    const container = wrapper?.parentElement?.parentElement ?? wrapper?.parentElement;
    return container?.clientWidth || wrapper?.clientWidth || 640;
  }

  function startResize(event: PointerEvent<HTMLButtonElement>) {
    if (!editable) return;
    event.preventDefault();
    event.stopPropagation();
    const image = imageRef.current;
    const width = containerWidth();
    const currentPct = widthPercent ?? 100;
    const rectWidth = image?.getBoundingClientRect().width ?? 0;
    const startPx = Math.min(width, rectWidth > 0 ? rectWidth : (width * currentPct) / 100);
    dragRef.current = {
      startX: event.clientX,
      startPx,
      containerWidth: width,
      percent: clampPercent((startPx / width) * 100),
    };
    setDragPercent(dragRef.current.percent);
    try {
      event.currentTarget.setPointerCapture(event.pointerId);
    } catch {
      // Pointer capture is best-effort (unsupported in some test environments).
    }
  }

  function moveResize(event: PointerEvent<HTMLButtonElement>) {
    const drag = dragRef.current;
    if (!drag) return;
    event.preventDefault();
    event.stopPropagation();
    const nextPx = Math.min(
      drag.containerWidth,
      Math.max(80, drag.startPx + (event.clientX - drag.startX)),
    );
    const percent = clampPercent((nextPx / drag.containerWidth) * 100);
    drag.percent = percent;
    setDragPercent(percent);
  }

  function endResize(event: PointerEvent<HTMLButtonElement>) {
    const drag = dragRef.current;
    if (!drag) return;
    event.preventDefault();
    event.stopPropagation();
    dragRef.current = null;
    try {
      event.currentTarget.releasePointerCapture(event.pointerId);
    } catch {
      // ignore
    }
    const percent = drag.percent;
    setDragPercent(null);
    updateImageAttrs({ widthPercent: percent >= 100 ? null : percent });
  }

  function onHandleKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    const base = widthPercent ?? 100;
    const next = clampPercent(base + (event.key === "ArrowRight" ? 5 : -5));
    updateImageAttrs({ widthPercent: next >= 100 ? null : next });
  }

  function applyPreset(percent: number) {
    updateImageAttrs({ widthPercent: percent >= 100 ? null : percent });
  }

  const captioned = caption.trim().length > 0;

  return (
    <NodeViewWrapper
      as="span"
      contentEditable={false}
      data-selected={selected ? "true" : undefined}
      style={displayPercent ? { width: `${displayPercent}%` } : undefined}
      className={`attachment-image-node group relative my-1 inline-block max-w-full align-top${
        selected ? " rounded-md ring-2 ring-[var(--ring)] ring-offset-2" : ""
      }`}
    >
      <span ref={wrapperRef} className="relative block">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          ref={imageRef}
          src={src}
          alt={typeof attrs.alt === "string" ? attrs.alt : ""}
          title={typeof attrs.title === "string" ? attrs.title : undefined}
          data-attachment-id={attachmentId ?? undefined}
          draggable={false}
          onMouseDown={selectNode}
          className="block h-auto max-w-full cursor-pointer rounded-md"
          style={displayPercent ? { width: "100%" } : undefined}
        />
        {selectedEditable ? (
          <button
            type="button"
            aria-label={t("editor.imageResize")}
            title={t("editor.imageResize")}
            onPointerDown={startResize}
            onPointerMove={moveResize}
            onPointerUp={endResize}
            onPointerCancel={endResize}
            onKeyDown={onHandleKeyDown}
            onMouseDown={(event) => event.stopPropagation()}
            className="absolute -bottom-1.5 -right-1.5 flex h-6 w-6 cursor-nwse-resize touch-none items-center justify-center rounded-full border border-border bg-card text-[10px] font-bold text-foreground shadow-sm focus-visible:ring-2 focus-visible:ring-[var(--ring)]"
            style={{ touchAction: "none" }}
          >
            <span aria-hidden="true">⤡</span>
          </button>
        ) : null}
      </span>

      {selectedEditable ? (
        <span
          role="group"
          aria-label={t("editor.imageSizeLabel")}
          className="mt-1 flex flex-wrap items-center justify-center gap-1 rounded-md border border-border bg-popover p-1 text-popover-foreground shadow-sm"
        >
          {SIZE_PRESETS.map((preset) => {
            const active =
              preset.percent === 100
                ? widthPercent === null || widthPercent === 100
                : widthPercent === preset.percent;
            return (
              <button
                key={preset.percent}
                type="button"
                aria-label={`${t(preset.key)} (${preset.percent}%)`}
                aria-pressed={active}
                onMouseDown={(event) => event.stopPropagation()}
                onClick={() => applyPreset(preset.percent)}
                className={`rounded px-2 py-0.5 text-[11px] font-medium focus-visible:ring-2 focus-visible:ring-[var(--ring)] ${
                  active
                    ? "bg-primary text-primary-foreground"
                    : "text-muted-foreground hover:bg-muted hover:text-foreground"
                }`}
              >
                {t(preset.key)}
              </button>
            );
          })}
        </span>
      ) : null}

      {selectedEditable ? (
        <input
          type="text"
          value={caption}
          maxLength={500}
          aria-label={t("editor.imageCaption")}
          placeholder={t("editor.imageCaptionPlaceholder")}
          onChange={(event) =>
            updateImageAttrs({ caption: event.target.value.slice(0, 500) })
          }
          onMouseDown={(event) => event.stopPropagation()}
          onKeyDown={(event) => {
            if (event.key === "Escape") event.currentTarget.blur();
          }}
          className="mt-1 block w-full rounded-sm border border-border bg-card px-2 py-1 text-center text-xs italic text-muted-foreground focus-visible:ring-2 focus-visible:ring-[var(--ring)]"
        />
      ) : captioned ? (
        <span
          data-caption={caption}
          className="attachment-image-caption mt-1 block text-center text-xs italic text-muted-foreground"
        >
          {caption}
        </span>
      ) : null}
    </NodeViewWrapper>
  );
}
