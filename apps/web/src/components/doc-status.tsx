import { Badge } from "./ui";

export function DocStatus({ status }: { status: string }) {
  const map: Record<string, ["neutral" | "primary" | "success" | "error", string]> = {
    QUEUED: ["neutral", "Queued"],
    PROCESSING: ["primary", "Analysing"],
    DONE: ["success", "Analysed"],
    FAILED: ["error", "Could not read"],
  };
  const [tone, label] = map[status] ?? ["neutral", status];
  return <Badge tone={tone}>{label}</Badge>;
}
