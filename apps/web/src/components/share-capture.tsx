"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useMemo } from "react";
import { QuickCapture } from "@/components/quick-capture";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { apiFetch } from "@/lib/api-client";
import { useI18n } from "@/lib/i18n";
import type { MeResponse } from "@/lib/types";

interface ShareCaptureProps {
  initialTitle: string;
  initialText: string;
  initialUrl: string;
}

export function ShareCapture({
  initialTitle,
  initialText,
  initialUrl,
}: ShareCaptureProps) {
  const { t } = useI18n();
  const meQuery = useQuery({
    queryKey: ["me"],
    queryFn: () => apiFetch<MeResponse>("/v1/me"),
  });
  const text = useMemo(() => {
    const parts = [initialTitle.trim(), initialText.trim(), initialUrl.trim()].filter(Boolean);
    return parts.join("\n");
  }, [initialTitle, initialText, initialUrl]);

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-2xl font-semibold">{t("capture.title")}</h1>
      {meQuery.isLoading ? (
        <p role="status" className="text-sm text-muted-foreground">
          {t("common.loading")}
        </p>
      ) : null}
      {meQuery.isError || (meQuery.data && meQuery.data.workspaces.length === 0) ? (
        <Card>
          <CardContent className="flex flex-col gap-2 pt-5">
            <p className="text-sm text-muted-foreground">{t("auth.signInTitle")}</p>
            <Link href="/sign-in" className="text-sm underline">
              {t("auth.signInTitle")}
            </Link>
          </CardContent>
        </Card>
      ) : null}
      {meQuery.data && meQuery.data.workspaces.length > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle>{t("capture.title")}</CardTitle>
          </CardHeader>
          <CardContent>
            <QuickCapture
              workspaceId={meQuery.data.workspaces[0].id}
              userId={meQuery.data.user.id}
              variant="panel"
              initialText={text}
              autoFocus
            />
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
