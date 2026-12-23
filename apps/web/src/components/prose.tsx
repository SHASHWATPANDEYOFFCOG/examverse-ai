export function Prose({ children }: { children: React.ReactNode }) {
  return (
    <div className="measure space-y-4 text-[15px] leading-7 [&_a]:font-medium [&_a]:text-primary [&_a]:underline [&_h2]:mt-8 [&_h2]:font-serif [&_h2]:text-xl [&_h2]:font-semibold [&_h2]:text-primary-deep [&_li]:ml-5 [&_li]:list-disc [&_li]:pl-1 [&_ul]:space-y-1.5">
      {children}
    </div>
  );
}
