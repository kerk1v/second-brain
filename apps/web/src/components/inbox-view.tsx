"use client";

import { QuickCapture } from "@/components/quick-capture";
import { DocumentsPanel } from "@/components/documents-panel";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useI18n } from "@/lib/i18n";
import type { Workspace } from "@/lib/types";

export function InboxView({
  userId,
  workspace,
}: {
  userId: string;
  workspace: Workspace;
}) {
  const { t } = useI18n();
  return (
    <div className="flex flex-col gap-6">
      {workspace.role !== "viewer" ? (
        <Card>
          <CardHeader>
            <CardTitle>{t("capture.title")}</CardTitle>
          </CardHeader>
          <CardContent>
            <QuickCapture
              workspaceId={workspace.id}
              userId={userId}
              variant="panel"
            />
          </CardContent>
        </Card>
      ) : null}
      <DocumentsPanel
        userId={userId}
        workspace={workspace}
        scope="inbox"
        titleKey="inbox.title"
        subtitleKey="inbox.subtitle"
        emptyKey="inbox.empty"
        showCreate={false}
      />
    </div>
  );
}
