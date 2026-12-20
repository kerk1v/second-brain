interface VariantPreviewProps {
  id: string;
}

/** Abstract, decorative wireframes for the mockup index cards. */
export function VariantPreview({ id }: VariantPreviewProps) {
  if (id === "quiet-rail") {
    return (
      <div aria-hidden="true" className="flex h-40 gap-1.5 rounded-xl bg-[#faf8f4] p-2">
        <div className="flex w-1/5 flex-col gap-1 rounded-lg bg-[#fffdf9] p-1.5">
          <div className="h-3 w-8 rounded bg-[#1d4ed8]" />
          <div className="mt-2 h-2 w-full rounded bg-[#e8efff]" />
          <div className="h-1.5 w-4/5 rounded bg-[#ece6db]" />
          <div className="h-1.5 w-3/5 rounded bg-[#ece6db]" />
          <div className="mt-auto h-1.5 w-4/5 rounded bg-[#ece6db]" />
        </div>
        <div className="flex flex-1 flex-col gap-1.5">
          <div className="h-4 rounded-lg bg-[#fffdf9]" />
          <div className="flex flex-1 gap-1.5">
            <div className="flex flex-[3] flex-col gap-1.5">
              <div className="flex-1 rounded-lg bg-[#eef4ff] p-1.5">
                <div className="h-1.5 w-1/3 rounded bg-[#1d4ed8]/40" />
                <div className="mt-1 h-2 w-2/3 rounded bg-[#1d4ed8]/30" />
              </div>
              <div className="h-8 rounded-lg bg-white" />
              <div className="h-8 rounded-lg bg-white" />
            </div>
            <div className="flex flex-[1] flex-col gap-1.5">
              <div className="h-12 rounded-lg bg-white" />
              <div className="h-10 rounded-lg bg-white" />
            </div>
          </div>
        </div>
      </div>
    );
  }
  if (id === "spotlight") {
    return (
      <div aria-hidden="true" className="flex h-40 flex-col items-center gap-2 rounded-xl bg-[#f6f4ee] p-3">
        <div className="flex w-full items-center justify-between">
          <div className="h-3 w-10 rounded bg-[#1f2933]" />
          <div className="h-3 w-24 rounded-full bg-white" />
          <div className="h-3 w-4 rounded-full bg-[#dbe6ff]" />
        </div>
        <div className="mt-1 w-4/5 rounded-2xl bg-white p-2.5 shadow-sm">
          <div className="h-1.5 w-1/4 rounded bg-[#1d4ed8]/40" />
          <div className="mt-1.5 h-3 w-3/5 rounded bg-[#1f2933]/70" />
          <div className="mt-1.5 h-1.5 w-full rounded bg-[#e2ddd3]" />
          <div className="mt-1 h-1.5 w-4/5 rounded bg-[#e2ddd3]" />
          <div className="mt-2 h-4 w-16 rounded-full bg-[#1f2933]" />
        </div>
        <div className="h-7 w-4/5 rounded-2xl bg-white" />
        <div className="flex w-4/5 gap-1.5">
          <div className="h-8 flex-1 rounded-xl bg-white" />
          <div className="h-8 flex-1 rounded-xl bg-white" />
          <div className="h-8 flex-1 rounded-xl bg-white" />
        </div>
      </div>
    );
  }
  if (id === "command-deck") {
    return (
      <div aria-hidden="true" className="flex h-40 flex-col gap-1.5 rounded-xl bg-[#f3f5fa] p-2">
        <div className="flex items-center gap-1.5">
          <div className="h-3 w-3 rounded bg-[#172033]" />
          <div className="h-4 flex-1 rounded-lg bg-white" />
          <div className="h-4 w-10 rounded-lg bg-[#e9f7f2]" />
        </div>
        <div className="flex flex-1 gap-1.5">
          <div className="flex w-5 flex-col items-center gap-1.5 rounded-lg bg-white py-1.5">
            <div className="h-2.5 w-2.5 rounded bg-[#1d4ed8]" />
            <div className="h-2 w-2 rounded bg-[#cbd5e1]" />
            <div className="h-2 w-2 rounded bg-[#cbd5e1]" />
          </div>
          <div className="flex flex-[2] flex-col gap-1 rounded-lg bg-white p-1.5">
            <div className="h-4 rounded bg-[#eef3ff]" />
            <div className="h-1.5 w-3/4 rounded bg-[#e2e8f0]" />
            <div className="h-1.5 w-2/3 rounded bg-[#e2e8f0]" />
          </div>
          <div className="flex flex-[3] flex-col gap-1 rounded-lg bg-white p-1.5">
            <div className="h-5 w-1/2 rounded bg-[#172033]/70" />
            <div className="mt-1 h-1.5 w-full rounded bg-[#e2e8f0]" />
            <div className="h-1.5 w-5/6 rounded bg-[#e2e8f0]" />
            <div className="mt-auto flex gap-1">
              <div className="h-3 w-12 rounded bg-[#eef3ff]" />
              <div className="h-3 w-10 rounded bg-[#eef3ff]" />
            </div>
          </div>
          <div className="flex flex-[1.4] flex-col gap-1 rounded-lg bg-white p-1.5">
            <div className="h-1.5 w-2/3 rounded bg-[#cbd5e1]" />
            <div className="h-2.5 rounded bg-[#eef3ff]" />
            <div className="h-1.5 w-1/2 rounded bg-[#e2e8f0]" />
            <div className="h-1.5 w-2/3 rounded bg-[#e2e8f0]" />
          </div>
        </div>
      </div>
    );
  }
  return (
    <div aria-hidden="true" className="flex h-40 flex-col gap-1.5 rounded-xl bg-[#f5f3ec] p-2">
      <div className="flex items-center gap-1.5">
        <div className="h-3 w-3 rounded bg-[#6d5bd0]" />
        <div className="h-2.5 w-10 rounded bg-[#1f2933]/70" />
        <div className="ml-auto h-3 w-12 rounded bg-white" />
      </div>
      <div className="h-5 rounded-lg bg-white" />
      <div className="flex flex-1 gap-1.5">
        <div className="flex flex-1 flex-col gap-1 rounded-lg bg-[#fbf4e8] p-1.5">
          <div className="h-2 w-1/2 rounded bg-[#b45309]/30" />
          <div className="h-5 rounded bg-white" />
          <div className="h-5 rounded bg-white" />
          <div className="h-5 rounded bg-white" />
        </div>
        <div className="flex flex-1 flex-col gap-1 rounded-lg bg-[#eef3ff] p-1.5">
          <div className="h-2 w-1/2 rounded bg-[#1d4ed8]/30" />
          <div className="h-5 rounded bg-white" />
          <div className="h-5 rounded bg-white" />
          <div className="h-5 rounded border border-dashed border-[#9fb4e8] bg-white/60" />
        </div>
        <div className="flex flex-1 flex-col gap-1 rounded-lg bg-[#f3effc] p-1.5">
          <div className="h-2 w-1/2 rounded bg-[#6d5bd0]/30" />
          <div className="h-5 rounded bg-white" />
          <div className="h-5 rounded bg-white" />
          <div className="h-5 rounded bg-white" />
        </div>
      </div>
    </div>
  );
}
