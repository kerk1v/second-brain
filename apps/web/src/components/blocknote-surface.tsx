"use client";

import "@blocknote/shadcn/style.css";
import { useEffect, useRef } from "react";
import { useCreateBlockNote } from "@blocknote/react";
import { BlockNoteView } from "@blocknote/shadcn";

export interface BlockNoteSurfaceProps {
  initialBlocks: Array<Record<string, unknown>>;
  onChange: (blocks: Array<Record<string, unknown>>) => void;
  editable: boolean;
  ariaLabel: string;
}

export default function BlockNoteSurface({
  initialBlocks,
  onChange,
  editable,
  ariaLabel,
}: BlockNoteSurfaceProps) {
  const editor = useCreateBlockNote({
    initialContent: initialBlocks.length
      ? (initialBlocks as never)
      : undefined,
  });
  const onChangeRef = useRef(onChange);
  const initialised = useRef(false);

  useEffect(() => {
    onChangeRef.current = onChange;
  }, [onChange]);

  useEffect(() => {
    initialised.current = true;
  }, []);

  return (
    <div aria-label={ariaLabel} className="blocknote-surface">
      <BlockNoteView
        editor={editor}
        editable={editable}
        theme="light"
        onChange={() => {
          if (!initialised.current) return;
          onChangeRef.current(
            editor.document as unknown as Array<Record<string, unknown>>,
          );
        }}
      />
    </div>
  );
}
