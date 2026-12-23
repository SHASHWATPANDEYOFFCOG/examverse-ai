import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "ExamVerse AI",
    short_name: "ExamVerse",
    description: "Previous-year questions, server-timed mocks and honest analytics for Indian competitive exams.",
    start_url: "/",
    display: "standalone",
    background_color: "#F5F3ED",
    theme_color: "#17365D",
    icons: [{ src: "/icon.svg", sizes: "any", type: "image/svg+xml" }],
  };
}
