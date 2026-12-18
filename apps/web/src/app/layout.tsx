import type { Metadata } from "next";
import { ClerkProvider } from "@clerk/nextjs";
import type { ReactNode } from "react";
import { isClerkEnabled } from "@/lib/auth-mode";
import { Providers } from "./providers";
import "./globals.css";

export const metadata: Metadata = {
  title: "Second Brain",
  description: "A calm, multi-user knowledge workspace.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  const content = (
    <html lang="en">
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
  if (isClerkEnabled()) {
    return (
      <ClerkProvider publishableKey={process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY}>
        {content}
      </ClerkProvider>
    );
  }
  return content;
}
