"use client";

import { useState } from "react";
import { DocumentsPanel } from "@/components/documents-panel";
import { SpacesPanel } from "@/components/spaces-panel";
import type { Workspace } from "@/lib/types";

export function NotesView({
  userId,
  workspace,
}: {
  userId: string;
  workspace: Workspace;
}) {
  const [spaceId, setSpaceId] = useState<string | null>(null);
  return (
    <div className="flex flex-col gap-6">
      <SpacesPanel
        userId={userId}
        workspace={workspace}
        selectedSpaceId={spaceId}
        onSelectSpace={setSpaceId}
      />
      <DocumentsPanel userId={userId} workspace={workspace} spaceId={spaceId} />
    </div>
  );
}
